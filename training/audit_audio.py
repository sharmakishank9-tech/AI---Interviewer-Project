"""Measure original recordings without guessing their speakers or contents."""
import json
from pathlib import Path
import av
import numpy as np


def audit(path):
    peak = 0.0
    squares = 0.0
    samples = 0
    frames = 0
    with av.open(str(path)) as container:
        streams = list(container.streams.audio)
        if len(streams) != 1:
            return {"recording_id": path.stem, "audio_streams": len(streams), "requires_track_selection": True}
        rate = streams[0].rate
        channels = len(streams[0].layout.channels)
        resampler = av.AudioResampler(format="fltp", layout=streams[0].layout, rate=rate)
        for frame in container.decode(audio=0):
            for decoded in resampler.resample(frame):
                values = decoded.to_ndarray().astype(np.float64)
                peak = max(peak, float(np.max(np.abs(values))))
                squares += float(np.sum(values * values))
                samples += values.size
                frames += decoded.samples
    return {"recording_id": path.stem, "audio_streams": 1, "channels": channels,
            "duration_seconds": frames / rate, "peak_amplitude": peak,
            "rms_amplitude": (squares / samples) ** 0.5 if samples else 0,
            "silent": peak == 0, "speaker_labels_verified": False}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    results = [audit(path) for path in sorted((root / "uploads").glob("*.mp4"))]
    output = root / "training/data/audio_audit.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
