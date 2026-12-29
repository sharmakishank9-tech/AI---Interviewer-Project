"""Run each Q2/Q7 pair through a fresh, complete, synthetic Cadence interview."""
import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.live_interviewer import Store
from scripts.benchmark_generalization import interview

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "tests/fixtures/memory_before.json"
OUT = ROOT / "reports/memory_audit.md"
REVIEW = OUT.parent / "memory"
CONFIG = dict(role="Full-Stack Developer", experience="3", target_level="senior",
              resume="I maintain web applications.", job_description="Build React interfaces and SQL reports. Monitor checkout latency.")
LATENCY = "I reduced checkout latency by 40%."
SQL = "I used SQL for the checkout dashboard."
LEAD = "I led the Atlas migration."
# Desired handling is provisional. Review means preserve the pair without replacing an HR slot.
CASES = [
    ("Skill denial", SQL, "I have never used SQL.", "clarify", 12),
    ("Reverse skill claim", "I have never used SQL.", SQL, "clarify", 12),
    ("Ownership", LEAD, "I only observed the Atlas migration.", "clarify", 12),
    ("Changed result", LATENCY, "I reduced checkout latency by 15%.", "clarify", 12),
    ("Changed duration", "Checkout latency was 250 ms.", "Checkout latency was 0.4 seconds.", "clarify", 12),
    ("Same duration", "Checkout latency was 250 ms.", "Checkout latency was 0.25 seconds.", "none", 12),
    ("Different project", LEAD, "I only observed the Beacon migration.", "none", 12),
    ("Different project with same tool", SQL, "I did not use SQL on the billing dashboard.", "none", 12),
    ("Learning later", "I had never used SQL before joining.", "I used SQL after joining.", "none", 12),
    ("Team experience", "My colleague used SQL on the dashboard.", "I have never used SQL.", "none", 12),
    ("Different workload", LATENCY, "I reduced search latency by 15%.", "none", 12),
    ("Different periods", "Checkout latency was 400 ms in January.", "Checkout latency was 240 ms in March.", "none", 12),
    ("Hypothetical", LATENCY, "I would reduce checkout latency by 15%.", "none", 12),
    ("Explicit correction", LATENCY, "Correction, I reduced checkout latency by 15%.", "corrected", 12),
    ("Correction to skill", SQL, "To correct my earlier answer, I have never used SQL.", "corrected", 12),
    ("No spare slot", SQL, "I have never used SQL.", "review", 8),
]


def run_case(store, case):
    title, first, later, expected, count = case
    answers = ["I prefer to explain with a concrete example."] * count
    answers[1], answers[6] = first, later
    if count > 8:
        answers[7] = "The earlier statement referred to a separate exercise."
    session, result = interview(store, CONFIG, answers)
    assert session["status"] == "completed" and result["answered_questions"] == count
    flags = result["review"]["clarifications"]
    asked = [i for i, row in enumerate(result["evidence"], 1) if row["probe"] == "clarification"]
    actual = ("clarify" if asked == [8] else "unexpected" if asked else
              "corrected" if any(f.get("status") == "corrected" for f in flags) else
              "review" if flags else "none")
    return dict(title=title, first=first, later=later, expected=expected, actual=actual,
                next=result["evidence"][7]["question"], flags=flags, asked=asked)


def review_forms(rows, folder=REVIEW):
    """Preserve working copies, and only compare fully completed independent ballots."""
    folder.mkdir(exist_ok=True, parents=True)
    cases = {}
    for case, row in zip(CASES, rows, strict=True):
        _, first, later, _, limit = case
        key = sha256(json.dumps([first, later, limit]).encode()).hexdigest()[:10]
        cases[key] = (limit, first, later, row["actual"])
    fields = ["case_id", "question_limit", "answer_2", "answer_7", "decision", "reason"]
    ballots = []
    for reviewer in ("A", "B"):
        path = folder / f"review_{reviewer}.csv"
        if not path.exists():
            with path.open("x", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(fields)
                for key in sorted(cases, key=lambda k: sha256((reviewer + k).encode()).digest()):
                    writer.writerow([key, *cases[key][:3], "", ""])
        with path.open(encoding="utf-8-sig", newline="") as file:
            records = list(csv.DictReader(file))
        votes = {}
        for record in records:
            key = record["case_id"]
            if key not in cases or key in votes or tuple(record[f] for f in fields[1:4]) != tuple(map(str, cases[key][:3])):
                raise ValueError(f"Changed or duplicate case in {path}")
            vote = (record["decision"] or "").strip().lower()
            if vote and vote not in {"none", "clarify", "review", "corrected"}:
                raise ValueError(f"Unknown decision for {key} in {path}")
            votes[key] = vote if (record["reason"] or "").strip() else ""
        if votes.keys() != cases.keys():
            raise ValueError(f"Missing cases in {path}")
        ballots.append(votes)
    a, b = ballots
    if not all(a.values()) or not all(b.values()):
        return "Independent review pending. No human agreement score yet."
    agreed = [k for k in cases if a[k] == b[k]]
    matched = sum(cases[k][3] == a[k] for k in agreed)
    return (f"Reviewers agreed on {len(agreed)}/{len(cases)} decisions. "
            f"Cadence matched {matched} of those {len(agreed)}. "
            f"Cases for discussion — {', '.join(k for k in cases if a[k] != b[k]) or 'none'}.")


def run(capture=False):
    digest = sha256(json.dumps([CONFIG, CASES], sort_keys=True).encode()).hexdigest()
    with TemporaryDirectory() as folder:
        store = Store(Path(folder)/"memory.db")
        rows = [run_case(store, case) for case in CASES]
    if capture:
        with BASE.open("x", encoding="utf-8") as file:
            json.dump(dict(digest=digest, rows=rows), file, indent=2)
    baseline = json.loads(BASE.read_text(encoding="utf-8"))
    if baseline["digest"] != digest:
        raise ValueError("The synthetic inputs or provisional labels changed.")
    lines = ["# Multi-turn interview audit", "", "Synthetic cases. Provisional actions. Each run has 12 questions except the eight-question slot check. "
             "‘none’ means no discrepancy was flagged. Normal follow-ups can still happen.", "",
             "| Case | Expected | Before | Current |", "| --- | --- | --- | --- |"]
    details = []
    for previous, row in zip(baseline["rows"], rows, strict=True):
        lines.append(f"| {row['title']} | {row['expected']} | {previous['actual']} | {row['actual']} |")
        details.extend(["", "## " + row["title"], "", "Q2 — " + row["first"], "",
                        "Q7 — " + row["later"], "", "Previous Q8 — " + previous["next"], "",
                        "Current Q8 — " + row["next"]])
        for flag in row["flags"]:
            details.extend(["", f"Evidence from {flag['source']} and Q{flag['answer_number']} · {flag.get('status', 'review')}"])
            if flag.get("response"):
                details.extend(["", f"Q{flag['asked']} response — {flag['response']}"])
    for name, subset in (("Before", baseline["rows"]), ("Current", rows)):
        lines.append(f"\n{name} · {sum(r['expected']==r['actual'] for r in subset)}/{len(subset)}")
    if not capture:
        OUT.parent.mkdir(exist_ok=True)
        lines.extend(["", review_forms(rows)])
        OUT.write_text("\n".join(lines + details) + "\n", encoding="utf-8")
    print("\n".join(lines[4:]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture-baseline", action="store_true")
    run(parser.parse_args().capture_baseline)
