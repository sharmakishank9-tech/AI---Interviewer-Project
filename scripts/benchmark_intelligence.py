"""Offline guided-routing benchmark with separate, blind engineer review forms."""
import argparse
import csv
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.live_interviewer import Store, answer_events, create_session
from backend.quick_questions import quick_question

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/full_stack_v1.json"
OUT = ROOT / "reports/full_stack_v1"
DIGEST = "3d4cde2d1a0491699ea958474026c7d3259f2ecfd4c398f772637525964258ef"
ACTIONS = ("next", "follow_up", "clarify")
KINDS = {"correct", "incomplete", "misleading", "contradictory"}
INPUTS = ("case_id", "level", "domain", "job_description", "resume", "question", "answer")
FIELDS = INPUTS + ("decision", "reason")


def cases():
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    if digest != DIGEST:
        raise ValueError("Frozen v1 data changed. Use a new version for new cases.")
    if Counter(r["level"] for r in rows) != dict(beginner=10, intermediate=10, senior=10):
        raise ValueError("Expected ten cases per level")
    records = {}
    for r in rows:
        if len(r["answers"]) != 4 or {a["type"] for a in r["answers"]} != KINDS:
            raise ValueError(r["id"])
        for a in r["answers"]:
            # Random-looking stable identifiers avoid signalling the answer category.
            key = "FS-" + hashlib.sha256(a["text"].encode()).hexdigest()[:10]
            records[key] = dict(case_id=key, level=r["level"], domain=r["domain"],
                                job_description=r["job_description"], resume=r["resume"],
                                question=r["question"], answer=a["text"], scenario=r["id"],
                                kind=a["type"], proposed=a["proposed"], rationale=a["rationale"])
    if len(records) != 120 or len({r["job_description"] for r in rows}) != 30:
        raise ValueError("Expected 30 distinct descriptions and 120 unique answers")
    return records


def write_form(path, rows, fields=FIELDS):
    # Never overwrite an engineer's work.
    with path.open("x", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def templates(records, out):
    for seed, name in enumerate(("A", "B"), 1):
        rows = list(records.values())
        random.Random(seed).shuffle(rows)
        path = out / f"review_{name}.csv"
        if not path.exists():
            write_form(path, rows)


def read_labels(path, records, pair=None):
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not set(FIELDS).issubset(reader.fieldnames):
            raise ValueError(f"{path.name}: missing review columns")
        for line, row in enumerate(reader, 2):
            key = row["case_id"]
            if key not in records or key in result or any(row[k] != records[key][k] for k in INPUTS):
                raise ValueError(f"{path.name} line {line}: unknown, duplicated or edited case")
            if pair and (row.get("decision_A"), row.get("decision_B")) != (
                    pair[0][key][0], pair[1][key][0]):
                raise ValueError(f"{path.name} line {line}: stale reviewer decisions")
            action = (row["decision"] or "").strip().lower()
            reason = (row["reason"] or "").strip()
            if action not in ACTIONS or not reason:
                raise ValueError(f"{path.name} line {line}: enter next, follow_up or clarify and a reason")
            result[key] = (action, reason)
    if result.keys() != records.keys():
        raise ValueError(f"{path.name}: review is incomplete")
    return result


def resolve(records, reviews, resolution, out):
    if reviews[0].samefile(reviews[1]):
        raise ValueError("Two separate reviews are required")
    left, right = (read_labels(p, records) for p in reviews)
    disputed = {k: records[k] for k in records if left[k][0] != right[k][0]}
    if disputed and not resolution:
        path = out / "disagreements.csv"
        rows = [dict(r, decision_A=left[k][0], decision_B=right[k][0]) for k, r in disputed.items()]
        write_form(path, rows, FIELDS + ("decision_A", "decision_B"))
        raise ValueError(f"Resolve {len(rows)} disagreements in {path}, then pass --resolution")
    if resolution:
        if not disputed:
            raise ValueError("No disagreements to resolve")
        left.update(read_labels(resolution, disputed, (left, right)))
    return left, len(disputed)


def route(store, case):
    years, target = {"beginner": ("0", "entry"), "intermediate": ("3", "mid"),
                     "senior": ("6", "senior")}[case["level"]]
    session = create_session(dict(role="Full-Stack Developer", experience=years, target_level=target,
                                  question_limit=8, job_description=case["job_description"],
                                  resume=case["resume"]))
    # Same technical lead-in for all four alternatives. Only the next turn is evaluated.
    session["messages"][0].update(content=case["question"], sources=[
        dict(id="JD-1", text=case["job_description"]), dict(id="RESUME-1", text=case["resume"])])
    store.put(session)
    events = list(answer_events(store, session["id"], case["answer"], grounded_provider=quick_question,
                                expected_turn=1, expected_version=0, request_id=case["case_id"],
                                voice_mode="quick"))
    if events[-1]["type"] != "done" or events[-1]["session"]["question_count"] != 2:
        raise RuntimeError(f"Could not advance {case['case_id']}")
    message = events[-1]["session"]["messages"][-1]
    probe = message.get("probe")
    action = "clarify" if probe == "clarification" else "follow_up" if probe else "next"
    return dict(actual=action, probe=probe, question_asked=message["content"],
                method=message.get("generation_method"))


def metrics(rows):
    matrix = {a: dict.fromkeys(ACTIONS, 0) for a in ACTIONS}
    for row in rows:
        matrix[row["expected"]][row["actual"]] += 1
    hits = sum(matrix[a][a] for a in ACTIONS)
    missed = sum(matrix[a]["next"] for a in ACTIONS if a != "next")
    extra = sum(matrix["next"][a] for a in ACTIONS if a != "next")
    return dict(total=len(rows), exact=hits, exact_pct=round(100*hits/len(rows), 2),
                probe_or_move_on=len(rows)-missed-extra, missed_probes=missed,
                unnecessary_probes=extra, confusion=matrix)


def compare(rows):
    """Re-score the frozen predictions under the SAME labels as this run."""
    baseline = json.loads(FIXTURE.with_name("full_stack_v1_baseline.json").read_text(encoding="utf-8"))
    previous = baseline["actions"]
    if baseline["sha256"] != DIGEST or set(previous) != {r["case_id"] for r in rows}:
        raise ValueError("Baseline does not match the frozen fixture")
    old = [dict(r, actual=previous[r["case_id"]]) for r in rows]
    fixed, regressed = [], []
    for before, after in zip(old, rows):
        if before["actual"] != after["actual"]:
            if before["actual"] == after["expected"]:
                regressed.append(after["case_id"])
            elif after["actual"] == after["expected"]:
                fixed.append(after["case_id"])
    return dict(version=baseline["version"], original=metrics(old), fixed=fixed, regressed=regressed)


def evaluate(records, labels, source, disagreements=None):
    rows = []
    with TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "synthetic.sqlite3")
        for key, case in records.items():
            expected, reason = labels[key]
            rows.append(dict(case_id=key, scenario=case["scenario"], level=case["level"],
                             kind=case["kind"], expected=expected, reason=reason, **route(store, case)))
    summary = dict(dataset="full_stack_v1", sha256=DIGEST, label_source=source,
                   disagreements=disagreements, overall=metrics(rows), baseline=compare(rows))
    for attr in ("kind", "level"):
        summary[attr] = {v: metrics([r for r in rows if r[attr] == v])
                         for v in sorted({r[attr] for r in rows})}
    return dict(summary=summary, cases=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--forms", action="store_true", help="Create two blind reviewer CSVs only")
    parser.add_argument("--reviews", nargs=2, type=Path, metavar=("A", "B"))
    parser.add_argument("--resolution", type=Path)
    args = parser.parse_args()
    if args.resolution and not args.reviews or args.forms and args.reviews:
        parser.error("Use --resolution with --reviews only, and --forms by itself")
    records = cases()
    args.out.mkdir(exist_ok=True, parents=True)
    if args.forms:
        templates(records, args.out)
        print("Review forms:", args.out)
        return
    source, disagreements = "provisional", None
    if args.reviews:
        source = "reviewer_inputs"
        labels, disagreements = resolve(records, args.reviews, args.resolution, args.out)
        print(f"Reviewer agreement: {len(records)-disagreements}/{len(records)}")
    else:
        labels = {k: (r["proposed"], r["rationale"]) for k, r in records.items()}
    result = evaluate(records, labels, source, disagreements)
    path = args.out / f"{source}.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(source, path)
    print(json.dumps(result["summary"]["overall"], indent=2))
    baseline = result["summary"]["baseline"]
    print("Against the frozen baseline:", len(baseline["fixed"]), "fixed,",
          len(baseline["regressed"]), "regressed")


if __name__ == "__main__":
    main()
