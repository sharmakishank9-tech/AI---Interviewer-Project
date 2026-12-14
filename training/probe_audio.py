"""Probe quiet audio intervals; outputs are diagnostics, never approved training labels."""
import json
import wave
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel


def main():
    root = Path(__file__).resolve().parents[1]
    recording = "6893fc4a-1285-40b8-8284-bc5815e59447"
    with wave.open(str(root / "audio" / (recording + ".wav"))) as source:
        if (source.getframerate(), source.getnchannels(), source.getsampwidth()) != (16000, 1, 2):
            raise ValueError("Expected 16kHz mono PCM16 WAV")
        audio = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    model = WhisperModel("small.en", device="cpu", compute_type="int8", local_files_only=True,
                         download_root=str(root / "training/data/model-cache"))
    results = []
    for start in (165, 255, 260):
        clip = audio[start * 16000:(start + 5) * 16000].copy()
        clip -= clip.mean()
        rms = float(np.sqrt(np.mean(clip * clip)))
        gain = min(1000.0, 0.05 / max(rms, 1e-10))
        enhanced = np.clip(clip * gain, -1, 1)
        segments, _ = model.transcribe(enhanced, language="en", vad_filter=False,
                                      condition_on_previous_text=False, beam_size=5)
        text = " ".join(segment.text.strip() for segment in segments)
        result = {"start_seconds": start, "end_seconds": start + 5,
                  "centered_rms": rms, "gain": gain, "diagnostic_asr": text,
                  "approved": False,
                  "warning": "Amplified near-silence can produce hallucinated text. Not speaker verification or training data."}
        results.append(result)
        print(json.dumps(result), flush=True)
    output = root / "training/data/quiet_audio_probe.json"
    output.write_text(json.dumps({"recording_id": recording, "intervals": results}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
