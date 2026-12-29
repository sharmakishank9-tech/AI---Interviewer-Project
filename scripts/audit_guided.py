"""Reproduce the guided interviewer audit. Use synthetic fixtures and a temporary DB only."""
import argparse
import csv
import random
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from backend import experience
from backend.live_interviewer import Store
from scripts.benchmark_intelligence import cases, route
from scripts.benchmark_qwen import examples

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tests/fixtures/guided_before.json"
REPORT = ROOT / "reports/guided_audit.md"


def inputs():
    for key, case in cases().items():
        yield "Full-Stack v1", key, case, case["proposed"]
    for group in ("development", "transfer", "balanced"):
        for key, q, a, label in examples(group):
            case = dict(case_id=key, question=q, answer=a, level="senior",
                        resume="I maintained a web application.",
                        job_description="Build React interfaces and APIs. Optimize PostgreSQL queries.")
            yield group, key, case, label


def compare(rows, snapshot):
    digest = sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    if digest != snapshot["inputs_sha256"]:
        raise ValueError("Input questions, answers or labels changed since the recorded baseline.")
    return snapshot["actions"]


def paraphrases(store):
    fixture = ROOT / "tests/fixtures/guided_paraphrases.json"
    out = REPORT.parent / "guided_paraphrases"
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for topic, question, sound, incomplete in json.loads(fixture.read_text(encoding="utf-8")):
        for answer, expected in ((sound, "next"), (incomplete, "follow_up")):
            key = sha256((question + answer).encode()).hexdigest()[:12]
            case = dict(case_id=key, question=question, answer=answer, level="senior",
                        resume="I build web applications.", job_description="Develop full-stack applications.")
            result = route(store, case)
            code, note = experience.assess(dict(category="technical", content=question), answer)
            records.append(dict(case_id=key, topic=topic, question=question, answer=answer, expected=expected,
                                actual=result["actual"], signal=code, note=note, next_question=result["question_asked"]))
    if len({r["case_id"] for r in records}) != 32:
        raise ValueError("Expected 32 unique synthetic cases")
    for seed, reviewer in enumerate(("A", "B")):
        path = out / f"review_{reviewer}.csv"
        if path.exists():
            continue
        with path.open("x", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=["case_id", "topic", "question", "answer", "decision", "reason"],
                                    extrasaction="ignore")
            writer.writeheader()
            writer.writerows(random.Random(seed).sample(records, len(records)))
    (out / "results.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    misses = [r for r in records if r["expected"] != r["actual"]]
    lines = ["## Separate paraphrase check", "",
             f"{len(records)-len(misses)}/{len(records)} provisional matches. The two reviewer forms omit labels and outputs.", ""]
    for r in sorted(records, key=lambda item: item["expected"] == item["actual"]):
        lines.append(f"### {r['topic']} · {r['case_id']}\n\n**Question** — {r['question']}\n\n**Answer** — {r['answer']}\n\n"
                     f"**Expected** {r['expected']} · **Actual** {r['actual']} · **Cue** {r['signal']}\n\n"
                     f"{r['note']}\n\n**Next question** — {r['next_question']}\n")
    print(lines[2], [(r["topic"], r["actual"]) for r in misses])
    return lines


def run(capture=False):
    rows = list(inputs())
    before = None if capture else compare(rows, json.loads(BASELINE.read_text(encoding="utf-8")))
    actions = {}
    details = []
    summary = []
    with TemporaryDirectory() as folder:
        store = Store(Path(folder) / "test.db")
        for group, key, case, label in rows:
            identifier = f"{group}/{key}"
            result = route(store, case)
            action = actions[identifier] = result["actual"]
            prior = before[identifier] if before is not None else action
            summary.append((group, prior, action, label))
            signal, note = experience.assess(dict(category="technical", content=case["question"]), case["answer"])
            if result["probe"] == "clarification":
                signal, note = "clarification", "An earlier statement needs clarification."
            details.append(f"### {identifier}\n\n**Question** — {case['question']}\n\n**Answer** — {case['answer']}\n\n"
                           f"**Expected** {label} · **Before** {prior} · **After** {action} · **Cue** {signal}\n\n"
                           f"{note}\n\n**Next question** — {result['question_asked']}\n")
        if not capture:
            separate = paraphrases(store)
    if capture:
        with BASELINE.open("x", encoding="utf-8") as out:
            json.dump(dict(inputs_sha256=sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                           actions=actions), out, indent=2)
    lines = ["# Cadence guided decision audit", "", "Synthetic cases with provisional actions. "
             "Each case runs through the guided answer handler with one available follow-up slot. "
             "A matching action does not establish question quality or candidate proficiency.", "",
             "| Set | Before | After | Fixed | Regressions | Still missed |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for group in dict.fromkeys(r[0] for r in summary):
        subset = [(old == expected, new == expected) for g, old, new, expected in summary if g == group]
        old, new = (sum(col) for col in zip(*subset))
        n = len(subset)
        lines.append(f"| {group} | {old}/{n} | {new}/{n} | {subset.count((False, True))} | "
                     f"{subset.count((True, False))} | {subset.count((False, False))} |")
    print("\n".join(lines[4:]))
    if not capture:
        REPORT.parent.mkdir(exist_ok=True, parents=True)
        REPORT.write_text("\n".join(lines + [""] + separate + ["", "## Original case details", ""] + details), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture-baseline", action="store_true", help="One-time snapshot, refuses to replace it")
    run(parser.parse_args().capture_baseline)
