
from faster_whisper import WhisperModel
from pathlib import Path
from functools import lru_cache
import numpy as np
import wave


# Define project directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Define transcript directory
TRANSCRIPT_DIR = BASE_DIR / "transcripts"

TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)


# Load and cache Whisper model
@lru_cache(maxsize=1)
def load_model(model_size="small"):

    print(f"Loading Whisper model: {model_size}")

    model = WhisperModel(
        model_size,
        device="cpu",
        compute_type="int8"
    )

    return model


# Load WAV audio without using PyAV
def load_audio(audio_path):

    print("Loading WAV audio using NumPy...")

    with wave.open(str(audio_path), "rb") as wav_file:

        sample_rate = wav_file.getframerate()

        channels = wav_file.getnchannels()

        sample_width = wav_file.getsampwidth()

        print(f"Sample rate: {sample_rate}")
        print(f"Channels: {channels}")

        # Validate audio format
        if sample_rate != 16000:
            raise ValueError("Audio must be 16000 Hz.")

        if channels != 1:
            raise ValueError("Audio must be mono.")

        if sample_width != 2:
            raise ValueError("Audio must be 16-bit PCM.")

        # Read audio frames
        frames = wav_file.readframes(
            wav_file.getnframes()
        )

    # Convert audio into normalized NumPy array
    audio = np.frombuffer(
        frames,
        dtype="<i2"
    ).astype(np.float32)

    audio = audio / 32768.0

    print("Audio loaded successfully.")

    return audio


# Convert seconds into readable timestamps
def format_timestamp(seconds):

    seconds = int(seconds)

    hours = seconds // 3600

    minutes = (seconds % 3600) // 60

    remaining_seconds = seconds % 60

    return (
        f"{hours:02d}:"
        f"{minutes:02d}:"
        f"{remaining_seconds:02d}"
    )


# Convert audio into text
def transcribe_audio(
    audio_path,
    file_id,
    model_size="small"
):

    # Load Whisper model
    model = load_model(model_size)

    # Load audio directly into NumPy
    audio = load_audio(audio_path)

    print("Starting interview transcription...")

    # Pass NumPy array instead of file path
    segments, info = model.transcribe(
        audio,
        beam_size=5,
        vad_filter=True
    )

    transcript_lines = []

    segment_data = []

    # Process each speech segment
    for segment in segments:

        timestamp = format_timestamp(segment.start)

        text = segment.text.strip()

        if not text:
            continue

        line = f"[{timestamp}] {text}"

        transcript_lines.append(line)

        segment_data.append({
            "start": segment.start,
            "end": segment.end,
            "timestamp": timestamp,
            "text": text
        })

        print(line)

    # Combine transcript lines
    transcript = "\n".join(transcript_lines)

    # Define transcript file path
    transcript_path = (
        TRANSCRIPT_DIR / f"{file_id}.txt"
    )

    # Save transcript locally
    transcript_path.write_text(
        transcript,
        encoding="utf-8"
    )

    print("Transcription completed successfully.")

    return {
        "transcript": transcript,
        "segments": segment_data,
        "language": info.language,
        "duration": info.duration,
        "transcript_path": str(transcript_path)
    }
