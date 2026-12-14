"""Prepare a preview of question-style examples from verified on-screen text.

This is separate from the spoken-conversation training dataset. It does not
invent speaker labels or claim that the document was spoken in the recording.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOPICS = ["professional introduction", "technical problem-solving", "learning a new technology",
          "application performance", "cross-functional teamwork", "tight deadlines", "proactive problem-solving"]


def prepare(root=ROOT):
    reference = json.loads((root / "training/data/visual_question_reference.json").read_text(encoding="utf-8"))
    questions = reference["questions"]
    if len(questions) != len(TOPICS) or reference["source_type"] != "on_screen_document":
        raise ValueError("Question reference changed: review topic-to-question alignment")
    rows = []
    for number, (topic, item) in enumerate(zip(TOPICS, questions), start=1):
        if item["number"] != number or not (root / "training/data" / item["frame"]).is_file():
            raise ValueError("Missing source frame or changed question order")
        rows.append({
            "recording_id": reference["recording_id"], "source_type": "on_screen_document",
            "timestamp": item["timestamp"], "frame": item["frame"],
            "prompt_origin": "authored topic instruction, not recorded dialogue",
            "completion_origin": "question wording visually verified in recording",
            "prompt": [{"role": "system", "content": "You are an interviewer. Ask one concise interview question about the requested topic. Do not answer the question or invent candidate experience."},
                       {"role": "user", "content": f"Ask an interview question about {topic}."}],
            "completion": [{"role": "assistant", "content": item["question"]}]
        })
    result = {
        "status": "prepared_question_style_examples",
        "model_trained": False,
        "task": "question_style_generation",
        "not_demonstrated": ["adaptive follow-ups", "speaker identification", "candidate assessment"],
        "proposed_training_recording": reference["recording_id"],
        "proposed_evaluation_recording": "6893fc4a-1285-40b8-8284-bc5815e59447",
        "split_note": "This reverses the earlier spoken-dialogue split for a separate, user-authorized experiment. Do not mix results across experiments.",
        "evaluation_note": "The other video has no verified interviewer targets. Use its transcript excerpts only for explicitly unscored behavioral probes, not gold-label loss or accuracy.",
        "examples": rows
    }
    target = root / "training/data/question_style/preview.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    result = prepare()
    print(f"Prepared {len(result['examples'])} source-linked question-style preview examples. No training performed.")
