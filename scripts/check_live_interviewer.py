"""Check the running document-grounded interviewer with synthetic candidates."""
from uuid import uuid4
import json
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8001"
def request(path, data=None):
    body = json.dumps(data).encode() if data is not None else None
    return urllib.request.urlopen(urllib.request.Request(BASE + path, data=body, headers={"Content-Type": "application/json"}), timeout=240)

def main():
    cases = [
        ("Python developer", "Build Python APIs, automated tests, and collaborate on code reviews.", "I built an inventory API and wrote integration tests. I worked with two developers."),
        ("Accountant", "Reconcile bank statements, maintain internal controls, and communicate discrepancies.", "I reconciled bank statements and documented unmatched transactions for supervisor review.")
    ]
    results = []
    for role, jd, resume in cases:
        with request("/api/sessions", dict(role=role, experience='3', target_level='senior', resume=resume, job_description=jd, question_limit=4)) as response:
            session = json.load(response)
        turns = []
        for answer in [resume, "I discussed the issue with my colleague and documented our decision.", "I would check the available evidence before deciding.", "I am motivated by this role and can discuss availability."]:
            start = time.monotonic()
            with request(f"/api/sessions/{session['id']}/answer", {"answer": answer,"request_id":str(uuid4()),"turn_id":session["question_count"],"version":session.get("version",0)}) as response:
                events = [json.loads(line) for line in response]
            assert events[-1]["type"] == "done", events
            session = events[-1]["session"]
            row = dict(response=session["messages"][-1], seconds=round(time.monotonic()-start, 2))
            turns.append(row)
            print(json.dumps(dict(role=role, **row)), flush=True)
        assert session["status"] == "completed"
        with request(f"/api/sessions/{session['id']}/report") as response:
            report = json.load(response)
        assert report["answered_questions"] == 4
        assert {item["category"] for item in report["evidence"]} == {"technical", "behavioral", "scenario", "hr"}
        assert all(item["sources"] for item in report["evidence"])
        assert report["evidence"][2]["kind"] == "hypothetical"
        results.append(dict(role=role, turns=turns, report=report))
    target = Path(__file__).resolve().parents[1]/"reports/grounded_live_smoke.json"
    target.write_text(json.dumps(dict(cases=results, note="Synthetic functional checks, not a hallucination-free guarantee."), indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
