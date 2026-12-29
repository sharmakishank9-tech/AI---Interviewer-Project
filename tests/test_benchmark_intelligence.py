import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import benchmark_intelligence as bench
from scripts.benchmark_full_stack import CASES


class IntelligenceBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.records = bench.cases()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def test_coverage_and_separation_from_existing_cases(self):
        self.assertEqual(len(self.records), 120)
        with bench.FIXTURE.with_name("interview_roles.psv").open(encoding="utf8") as f:
            prior = {row["job_description"] for row in csv.DictReader(f, delimiter="|")}
        prior.update(row[1] for row in CASES)
        self.assertTrue(prior.isdisjoint(r["job_description"] for r in self.records.values()))
        self.assertEqual(len({r["question"] for r in self.records.values()}), 30)
        self.assertTrue(all(r["proposed"] in bench.ACTIONS and r["rationale"] for r in self.records.values()))

    def test_blind_forms_shuffled_preserved_and_validated(self):
        bench.templates(self.records, self.out)
        forms = []
        for name in ("A", "B"):
            with (self.out / f"review_{name}.csv").open(encoding="utf-8-sig", newline="") as f:
                forms.append(list(csv.DictReader(f)))
        self.assertNotEqual(forms[0], forms[1])
        for form in forms:
            self.assertEqual(set(r["case_id"] for r in form), set(self.records))
            for row in form:
                self.assertEqual(set(row), set(bench.FIELDS))
                self.assertFalse(row["decision"] or row["reason"])
        path = self.out / "review_A.csv"
        with self.assertRaisesRegex(ValueError, "enter next"):
            bench.read_labels(path, self.records)
        path.write_text("work in progress", encoding="utf8")
        bench.templates(self.records, self.out)
        self.assertEqual(path.read_text(encoding="utf8"), "work in progress")

    def test_duplicate_changed_missing_and_invalid_rows_fail(self):
        rows = [dict(r, decision="next", reason="test") for r in self.records.values()]
        for i, altered in enumerate([rows[:-1], rows + [rows[0]], [dict(rows[0], resume="changed")],
                                     [dict(rows[0], decision="skip")], [dict(rows[0], reason=" ")]]):
            with self.subTest(i=i):
                path = self.out / f"bad{i}.csv"
                bench.write_form(path, altered)
                with self.assertRaises(ValueError):
                    bench.read_labels(path, self.records)

    def test_disagreements_require_explicit_resolution(self):
        paths = [self.out / f"{i}.csv" for i in (1, 2)]
        rows = [dict(r, decision="next", reason="test") for r in self.records.values()]
        bench.write_form(paths[0], rows)
        rows[0]["decision"] = "clarify"
        bench.write_form(paths[1], rows)
        with self.assertRaisesRegex(ValueError, "separate"):
            bench.resolve(self.records, [paths[0]]*2, None, self.out)
        with self.assertRaisesRegex(ValueError, "Resolve 1"):
            bench.resolve(self.records, paths, None, self.out)
        with (self.out / "disagreements.csv").open(encoding="utf-8-sig") as f:
            conflicts = list(csv.DictReader(f))
        self.assertEqual(len(conflicts), 1)
        conflicts[0].update(decision="follow_up", reason="test resolution")
        resolution = self.out / "final.csv"
        bench.write_form(resolution, conflicts, bench.FIELDS + ("decision_A", "decision_B"))
        labels, n = bench.resolve(self.records, paths, resolution, self.out)
        self.assertEqual(n, 1)
        self.assertEqual(labels[rows[0]["case_id"]][0], "follow_up")
        with self.assertRaisesRegex(ValueError, "stale"):
            bench.resolve(self.records, paths[::-1], resolution, self.out)

    def test_exact_and_binary_metrics_differ(self):
        pairs = [("next", "follow_up"), ("follow_up", "next"), ("clarify", "follow_up"), ("next", "next")]
        result = bench.metrics([dict(expected=a, actual=b) for a, b in pairs])
        self.assertEqual((result["exact"], result["probe_or_move_on"]), (1, 2))
        self.assertEqual((result["missed_probes"], result["unnecessary_probes"]), (1, 1))

    def test_blind_replay_and_baseline_comparison(self):
        labels = {key: (r["proposed"], r["rationale"]) for key, r in self.records.items()}
        # Perturbing the answer key must not change which questions are generated.
        with patch("urllib.request.urlopen", side_effect=AssertionError("offline only")):
            result = bench.evaluate(self.records, labels, "test")
            changed = {k: ("next", "test") for k in self.records}
            second = bench.evaluate(self.records, changed, "test")
        self.assertEqual(len(result["cases"]), 120)
        self.assertEqual([r["question_asked"] for r in result["cases"]],
                         [r["question_asked"] for r in second["cases"]])
        rows = result["cases"]
        self.assertEqual(result["summary"]["baseline"]["original"]["exact"], 70)
        self.assertEqual(second["summary"]["baseline"]["original"]["exact"], 77)
        self.assertTrue(all(r["question_asked"] and r["actual"] in bench.ACTIONS for r in rows))
        original = result["summary"]["baseline"]
        self.assertEqual(len(original["fixed"]) - len(original["regressed"]),
                         result["summary"]["overall"]["exact"] - 70)
