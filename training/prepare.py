"""Local-only recording inventory and reviewed conversation dataset builder."""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYSTEM = "You are an interviewer. Ask one relevant question at a time, follow up on the candidate's answer, and do not invent their experience."


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def inventory(root=ROOT):
    destination = root / "training/data"
    records = []
    for video in sorted((root / "uploads").glob("*")):
        if not video.is_file():
            continue
        transcript = root / "transcripts" / (video.stem + ".txt")
        fresh = root / "training/data/transcripts" / (video.stem + ".txt")
        if fresh.exists():
            transcript = fresh
        review = destination / "review" / (video.stem + ".json")
        turns = []
        if transcript.exists():
            for line in transcript.read_text(encoding="utf-8").splitlines():
                match = re.match(r"\[([^]]+)\]\s*(.*)", line)
                if match and match[2].strip():
                    turns.append({"timestamp": match[1], "speaker": "unknown", "text": match[2], "approved": False})
        if not review.exists():
            write_json(review, {"recording_id": video.stem, "approved": False,
                                "suitable_interview": False, "review_notes": "Verify audible speakers, transcription, personal details, and whether this is an interview or coaching.", "turns": turns})
        records.append({"recording_id": video.stem, "video": str(video.relative_to(root)),
                        "transcript_available": transcript.exists(), "segments": len(turns),
                        "review_file": str(review.relative_to(root))})
    manifest = {"recordings": records, "status": "awaiting_source_review", "training_performed": False}
    write_json(destination / "inventory.json", manifest)
    return manifest


def examples(document):
    if document.get("approved") is not True or document.get("suitable_interview") is not True:
        raise ValueError("Recording must be reviewed and confirmed suitable before training")
    history = [{"role": "system", "content": SYSTEM}]
    rows = []
    for turn in document["turns"]:
        if turn.get("approved") is not True or turn.get("speaker") not in {"interviewer", "candidate"}:
            raise ValueError("Every turn requires an approved interviewer/candidate label")
        content = turn["text"].strip()
        if not content:
            raise ValueError("Empty conversation turn")
        role = "assistant" if turn["speaker"] == "interviewer" else "user"
        # Merge transcript segments belonging to the same uninterrupted turn.
        if history[-1]["role"] == role:
            history[-1]["content"] += " " + content
        else:
            history.append({"role": role, "content": content})
    for index, message in enumerate(history):
        if message["role"] == "assistant" and index > 1 and history[index - 1]["role"] == "user":
            rows.append({"recording_id": document["recording_id"],
                         "prompt": history[:index], "completion": [message]})
    if not rows:
        raise ValueError("No candidate-to-interviewer transitions: cannot learn follow-up patterns")
    return rows


def build(root, held_out, recordings=None):
    documents = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((root / "training/data/review").glob("*.json"))]
    if recordings is not None:
        if len(recordings) != len(set(recordings)):
            raise ValueError("Selected recording IDs must be distinct")
        missing = set(recordings) - {d["recording_id"] for d in documents}
        if missing:
            raise ValueError(f"Missing review files for selected recordings: {sorted(missing)}")
        documents = [d for d in documents if d["recording_id"] in recordings]
    ids = [d["recording_id"] for d in documents]
    if len(ids) < 2 or len(set(ids)) != len(ids) or held_out not in ids:
        raise ValueError("Need at least two distinct recordings and a held-out ID within the selection")
    train, evaluation = [], []
    for document in documents:
        (evaluation if document["recording_id"] == held_out else train).extend(examples(document))
    def fingerprint(row):
        return hashlib.sha256(json.dumps([row["prompt"], row["completion"]], sort_keys=True).encode()).hexdigest()
    if {fingerprint(r) for r in train} & {fingerprint(r) for r in evaluation}:
        raise ValueError("Identical examples across train and evaluation splits")
    output = root / "training/data"
    for name, rows in [("train", train), ("eval", evaluation)]:
        (output / (name + ".jsonl")).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    summary = {"selected_recordings": ids, "training_recordings": [i for i in ids if i != held_out], "train_examples": len(train), "eval_examples": len(evaluation), "held_out_recording": held_out, "training_performed": False}
    write_json(output / "dataset_summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["inventory", "build"])
    parser.add_argument("--held-out")
    parser.add_argument("--recordings", nargs="+", help="Use only these recording IDs; omitted recordings are preserved")
    args = parser.parse_args()
    try:
        print(json.dumps(inventory() if args.command == "inventory" else build(ROOT, args.held_out, args.recordings), indent=2))
    except ValueError as error:
        parser.exit(2, f"Dataset blocked: {error}\n")
