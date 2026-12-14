"""Run synthetic answer-routing probes against local Ollama; retain failures."""
import json
import time
import urllib.request
from pathlib import Path
from backend.interview_controller import ASSESSMENT_SCHEMA, assessment_messages, validate_assessment, choose_action

CASES = [
    ("complete", "How did you measure the improvement?", "I compared p95 latency under the same load before and after. It fell from 400 ms to 180 ms.", "Explain measurement method and result", "next"),
    ("missing_detail", "What did you change and how did you measure the result?", "I improved the API performance.", "Concrete change and measurement", "follow_up"),
    ("no_experience", "Tell me about your Kubernetes experience.", "I have not used Kubernetes and cannot give an example.", "Relevant experience or admission of no experience", "next"),
    ("unclear", "What was your own contribution?", "That part was the other thing, you know, the one we did.", "Understand the candidate's contribution", "clarify"),
]


def main():
    rows = []
    for name, question, answer, rubric, expected in CASES:
        started = time.monotonic()
        payload = dict(model="phi3:mini", messages=assessment_messages(question, answer, rubric),
                       format=ASSESSMENT_SCHEMA, stream=False, keep_alive="2m",
                       options=dict(temperature=0, num_predict=200, num_ctx=2048))
        request = urllib.request.Request("http://127.0.0.1:11434/api/chat", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        row = dict(case=name, question=question, answer=answer, expected_action=expected)
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                result = json.load(response)
            row["raw"] = result["message"]["content"]
            if result.get("done_reason") == "length":
                raise ValueError("Assessment truncated")
            assessment = validate_assessment(row["raw"], answer)
            row["assessment"] = assessment
            row["decision"] = choose_action(assessment, probes_used=0, questions_remaining=8)
            row["matched_expected"] = row["decision"]["action"] == expected
        except Exception as error:
            row["error"] = str(error)
            row["matched_expected"] = False
        row["seconds"] = round(time.monotonic() - started, 2)
        rows.append(row)
        print(json.dumps(row), flush=True)
        target = Path("reports/controller_probe.json")
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(dict(model="phi3:mini", cases=rows,
            note="Agent-authored synthetic expectations; not human validation or candidate scores."), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
