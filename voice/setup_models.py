"""Download official kokoro-onnx release assets locally; no candidate data is sent."""
import hashlib
import json
import urllib.request
from pathlib import Path

DESTINATION = Path(__file__).resolve().parent / "models"
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"

if __name__ == "__main__":
    DESTINATION.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
        target = DESTINATION / name
        if not target.exists():
            print("Downloading " + name, flush=True)
            partial = target.with_suffix(target.suffix + ".partial")
            urllib.request.urlretrieve(BASE + name, partial)
            partial.replace(target)
        manifest.append(dict(file=name, url=BASE + name, bytes=target.stat().st_size,
                             sha256=hashlib.file_digest(target.open("rb"), "sha256").hexdigest()))
        print("Ready " + name, flush=True)
    (DESTINATION / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
