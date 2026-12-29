"""Local CPU speech engines. Audio is processed in memory, never retained."""
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
import math
import threading
import time
from collections import OrderedDict

MODELS = Path(__file__).resolve().parents[1] / "voice/models"
MAX_AUDIO_BYTES = 20 * 1024 * 1024
MAX_AUDIO_SECONDS = 120


def decode_recording(data):
    """Decode browser WebM/Ogg/MP4 or WAV, stopping at the duration bound.

    Use PyAV directly: its current API removed metadata_errors, which the
    pinned faster-whisper decoder still passes. Resample before inference.
    """
    import av
    import numpy as np
    chunks, count = [], 0
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
    with av.open(BytesIO(data), mode="r") as container:
        def append(frames):
            nonlocal count
            for frame in frames:
                samples = frame.to_ndarray().reshape(-1)
                count += len(samples)
                if count > (MAX_AUDIO_SECONDS + 1) * 16000:
                    raise ValueError("Audio exceeds the 120-second answer limit")
                chunks.append(samples)
        for frame in container.decode(audio=0):
            frame.pts = None
            append(resampler.resample(frame))
        append(resampler.resample(None))
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)


def transcript_result(segments):
    segments = list(segments)
    text = " ".join(s.text.strip() for s in segments).strip()
    uncertain = (not text or any(not math.isfinite(s.avg_logprob) or not math.isfinite(s.no_speech_prob)
                                or s.avg_logprob < -1.0 or s.no_speech_prob > 0.6 for s in segments))
    if len(text) > 3000:
        return {"text": text, "retry": True, "message": "Please give a shorter answer; the transcript exceeds 3,000 characters."}
    return {"text": text, "retry": uncertain,
            "message": "I could not hear that clearly. Please repeat your answer." if uncertain else ""}


class VoiceRuntime:
    def __init__(self):
        self.synthesis_lock = threading.Lock()
        self.recognition_lock = threading.Lock()
        self.tts = None
        self.stt = None
        self.cached_speech = OrderedDict()
        self.cache_bytes = 0
        self.preparing = threading.Lock()

    def status(self):
        missing = [name for name in ("kokoro_onnx", "soundfile", "faster_whisper") if find_spec(name) is None]
        files = ("kokoro-v1.0.onnx", "voices-v1.0.bin", "whisper-base.en/model.bin", "whisper-base.en/config.json", "whisper-base.en/tokenizer.json")
        missing.extend(name for name in files if not (MODELS / name).is_file())
        return {"ready": not missing, "missing": missing, "language": "English",
                "max_answer_seconds": MAX_AUDIO_SECONDS,
                "message": "Local voice models available" if not missing else "Voice setup is incomplete. See README voice setup."}

    def require_ready(self):
        if not self.status()["ready"]:
            raise RuntimeError("Local voice setup is incomplete. Follow the README voice setup steps")

    def prepare(self):
        """Load local models once while the user completes voice setup."""
        self.require_ready()
        if self.tts is not None and self.stt is not None:
            return
        if not self.preparing.acquire(blocking=False):
            return

        def load():
            try:
                with self.synthesis_lock:
                    self._load_synthesizer()
                self.warm_recognition()
            except Exception:
                # Optional warmup. The foreground path retries and reports errors.
                import logging
                logging.getLogger(__name__).warning("Voice preparation failed, will retry on demand")
            finally:
                self.preparing.release()

        threading.Thread(target=load, daemon=True, name="voice-prepare").start()

    def _load_synthesizer(self):
        if self.tts is None:
            from voice.tts_engine import load_engine
            self.tts = load_engine(MODELS)

    def prefetch(self, text):
        return self.speak(text, background=True)

    def speak(self, text, *, background=False):
        if not isinstance(text, str) or not text.strip() or len(text) > 1500:
            raise ValueError("Speech text must contain 1 to 1,500 characters")
        self.require_ready()
        if not self.synthesis_lock.acquire(blocking=not background):
            return None
        try:
            if text in self.cached_speech:
                self.cached_speech.move_to_end(text)
                return self.cached_speech[text]
            import soundfile as sf
            self._load_synthesizer()
            samples, rate = self.tts.create(text, voice="af_sarah", speed=1.0, lang="en-us")
            output = BytesIO()
            sf.write(output, samples, rate, format="WAV", subtype="PCM_16")
            result = output.getvalue()
            self.cached_speech[text] = result
            self.cache_bytes += len(result)
            while self.cache_bytes > 8 * 1024 * 1024:
                self.cache_bytes -= len(self.cached_speech.popitem(last=False)[1])
            return result
        finally:
            self.synthesis_lock.release()

    def warm_recognition(self):
        with self.recognition_lock:
            self._load_recognizer()

    def _load_recognizer(self):
        if self.stt is None:
            from faster_whisper import WhisperModel
            self.stt = WhisperModel(str(MODELS / "whisper-base.en"), device="cpu",
                                    compute_type="int8", cpu_threads=4, local_files_only=True)

    def transcribe(self, data, *, preview=False):
        if not data or len(data) > MAX_AUDIO_BYTES:
            raise ValueError("Audio must contain 1 byte to 20 MB")
        self.require_ready()
        started = time.monotonic()
        try:
            samples = decode_recording(data)
        except Exception as error:
            raise ValueError("Unreadable audio. Please record your answer again") from error
        duration = len(samples) / 16000
        if duration < 0.25 or duration > MAX_AUDIO_SECONDS + 1:
            raise ValueError("Please record an answer between 0.25 and 120 seconds")
        # Boost quiet audio without clipping. VAD still rejects silence.
        peak = float(abs(samples).max())
        if not math.isfinite(peak) or peak <= 0.0001:
            return dict(transcript_result([]), audio_seconds=round(duration, 2),
                        stt_seconds=round(time.monotonic()-started, 2))
        if peak < 0.1:
            samples *= min(16, 0.1 / peak)
        # Drafts are disposable. Never queue them behind an answer, and
        # bound inference even when a recording starts with a long silence.
        if not self.recognition_lock.acquire(blocking=not preview):
            return {"text": "", "retry": True}
        try:
            self._load_recognizer()
            options = {"beam_size": 3}
            if preview:
                samples = samples[-6 * 16000:]
                # An incomplete phrase can otherwise trigger several costly
                # decoding retries while the final answer waits for the CPU.
                options = {"beam_size": 1, "temperature": 0.0, "no_repeat_ngram_size": 3,
                           "max_new_tokens": max(12, math.ceil(len(samples) / 2000))}
            segments, _ = self.stt.transcribe(samples, language="en", vad_filter=True,
                                              condition_on_previous_text=False, **options)
            result = transcript_result(segments)
        finally:
            self.recognition_lock.release()
        result.update(audio_seconds=round(duration, 2), stt_seconds=round(time.monotonic() - started, 2))
        return result
