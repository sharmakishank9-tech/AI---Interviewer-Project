"""Transcribe source recordings locally, preserving existing transcripts."""
import argparse
import json
from pathlib import Path
from faster_whisper import WhisperModel
import av
import numpy as np


def decode_recording(path):
    chunks = []
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    with av.open(str(path)) as container:
        for frame in container.decode(audio=0):
            for converted in resampler.resample(frame):
                chunks.append(converted.to_ndarray().reshape(-1))
        for converted in resampler.resample(None):
            chunks.append(converted.to_ndarray().reshape(-1))
    if not chunks:
        raise ValueError("No decoded audio")
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="base.en")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    model = WhisperModel(args.model, device="cpu", compute_type="int8",
                         download_root=str(root / "training/data/model-cache"))
    for video in sorted((root / "uploads").glob("*.mp4")):
        output = root / "training/data/transcripts" / (video.stem + ".txt")
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists():
            continue
        segments, info = model.transcribe(decode_recording(video), beam_size=5, vad_filter=True)
        result = []
        for segment in segments:
            seconds = int(segment.start)
            timestamp = f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
            result.append({"timestamp": timestamp, "start": segment.start, "end": segment.end,
                           "text": segment.text.strip(), "speaker": "unknown", "approved": False})
            print(f"Transcribed through {timestamp}", flush=True)
        output.write_text("\n".join(f'[{s["timestamp"]}] {s["text"]}' for s in result), encoding="utf-8")
        review = root / "training/data/review" / (video.stem + ".json")
        old = json.loads(review.read_text(encoding="utf-8")) if review.exists() else {}
        if not old.get("approved") and not any(t.get("approved") for t in old.get("turns", [])):
            review.parent.mkdir(parents=True, exist_ok=True)
            review.write_text(json.dumps({"recording_id": video.stem, "approved": False,
                "suitable_interview": False, "language": info.language,
                "review_notes": "Automatically transcribed; verify text and speakers against recording.",
                "turns": result}, indent=2), encoding="utf-8")
        print(f"Saved {len(result)} segments for {video.stem}", flush=True)


if __name__ == "__main__":
    main()
