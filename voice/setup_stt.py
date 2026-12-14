"""Download the English recognition model once; interview audio stays local."""
from pathlib import Path
from faster_whisper.utils import download_model

if __name__ == "__main__":
    destination = Path(__file__).resolve().parent / "models/whisper-base.en"
    download_model("base.en", output_dir=str(destination))
    print(f"Speech recognition model ready: {destination}", flush=True)
