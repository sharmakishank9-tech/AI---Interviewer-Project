"""The Qwen experiment is offline and cannot change a real candidate's session."""
from collections import Counter
from io import BytesIO
import json
import unittest
from unittest.mock import patch

from scripts import benchmark_qwen as trial


class QwenTrialTests(unittest.TestCase):
    def test_balanced_examples_are_new(self):
        rows = list(trial.examples("balanced"))
        self.assertEqual(len({key for key, *_ in rows}), 24)
        self.assertEqual(Counter(action for _, _, _, action in rows), {"next":12, "follow_up":12})
        older = {a for label in ("transfer", "development") for _, _, a, _ in trial.examples(label)}
        self.assertFalse(older.intersection(a for _, _, a, _ in rows))

    def test_unmatched_answers_are_excluded_from_paired_comparison(self):
        examples = [("unmatched", "How do you iron a shirt?", "Press the collar.", "next")]
        with patch.object(trial, "route", return_value={"actual":"next"}), \
             patch.object(trial, "decide", return_value="next") as model:
            rows = trial.evaluate(None, examples)
            self.assertEqual(model.call_count, 1)
            self.assertEqual(trial.summarize(rows, "plain")["matches"], 1)
            self.assertEqual(trial.summarize(rows, "reference")["total"], 0)
            self.assertIsNone(rows[0]["concept"])

    def test_errors_and_wrong_actions_cannot_be_scored_as_matches(self):
        rows = [dict(expected=e, plain=p, seconds={}) for e, p in (
            ("next", "follow_up"), ("next", "TimeoutError"), ("follow_up", "next"), ("next", "next"))]
        self.assertEqual(trial.summarize(rows, "plain"), dict(
            total=4, matches=1, unnecessary=1, missed=1, errors=1, median_s=None))

    def test_boolean_judge_receives_only_evidence_and_rejects_invalid_types(self):
        _, q, a, _ = next(trial.examples("balanced"))
        item = trial.find_reference(q, a)
        def check(value):
            content = json.dumps(dict(sufficient=value))
            body = BytesIO(json.dumps(dict(message=dict(content=content))).encode())
            with patch("urllib.request.urlopen", return_value=body) as call:
                decision = trial.predict("evidence", q, a, item)
                payload = json.loads(call.call_args.args[0].data)
                self.assertEqual(json.loads(payload["messages"][-1]["content"]),
                                 dict(reference=item.rationale, question=q, answer=a))
                self.assertFalse(payload["think"])
                return decision
        self.assertEqual(check(True), "next")
        self.assertEqual(check(False), "follow_up")
        with self.assertRaises(ValueError):
            check("true")
