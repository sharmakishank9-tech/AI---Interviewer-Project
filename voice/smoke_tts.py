"""Synthesize a local question and report CPU timing, not perceptual quality."""
import json
import time
from pathlib import Path
import soundfile as sf
from voice.tts_engine import load_engine

ROOT = Path(__file__).resolve().parent

if __name__ == "__main__":
    start = time.monotonic()
    engine = load_engine(ROOT / "models")
    loaded = time.monotonic()
    text = "Hello. I am your AI interviewer. Could you describe a project that demonstrates your skills for this role?"
    samples, sample_rate = engine.create(text, voice="af_sarah", speed=1.0, lang="en-us")
    end = time.monotonic()
    target = ROOT / "output"
    target.mkdir(exist_ok=True)
    sf.write(target / "interviewer_intro.wav", samples, sample_rate)
    result = dict(text=text, load_seconds=round(loaded-start, 3), synthesis_seconds=round(end-loaded, 3),
                  audio_seconds=round(len(samples)/sample_rate, 3), sample_rate=sample_rate,
                  note="Offline synthesis only; microphone, interruption and browser voice not yet tested.")
    (target / "tts_smoke.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)
