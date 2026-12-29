import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend import model_questions, practice_cases, second_read, technical_review
from backend.live_interviewer import (Store, answer_events, check_model_question, create_session,
                                      quick_question, report, voice_question)


PROFILE = dict(role="Full-Stack Developer", resume="I built a dashboard.",
               job_description="Build React search interfaces.", experience="3",
               target_level="senior", question_limit=8, model="qwen3:0.6b")
FIRST = "I compared the results against the database records and checked empty responses."
GAP = "I would keep a request ID for debugging."
FIX = "I discard stale responses before displaying any results."


class LiveIntelligenceTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "demo.sqlite")

    def start(self, **config):
        session = create_session({**PROFILE, **config})
        self.store.put(session)
        return session

    def submit(self, session, answer, mode="quick"):
        return list(answer_events(
            self.store, session["id"], answer, grounded_provider=quick_question if mode == "quick" else voice_question,
            voice_mode=mode, expected_turn=session["question_count"], expected_version=session.get("version", 0),
            request_id=str(session["question_count"])))[-1]["session"]

    def test_follow_up_at_boundary_keeps_all_sections_and_recognizes_correction(self):
        for mode in ("quick", "model"):
            with self.subTest(mode=mode), patch("urllib.request.urlopen", side_effect=AssertionError("unexpected inference")):
                second = self.submit(self.start(), FIRST)
                self.assertIn("older search", second["messages"][-1]["content"])
                third = self.submit(second, GAP, mode)
                self.assertEqual(third["messages"][-1]["probe"], "missing_mechanism")
                self.assertEqual(third["messages"][-2]["assessment"]["policy_reason"], "extended_section")
                self.assertEqual(third["question_plan"].count("technical"), 3)
                self.assertEqual(self.submit(second, GAP, mode), third)
                self.store = Store(self.store.path)
                fourth = self.submit(self.store.get(third["id"]), FIX, mode)
                assessed = fourth["messages"][-2]["assessment"]
                self.assertEqual((assessed["signal"], assessed["responds_to"], assessed["quote"]), ("mechanism", 2, FIX))
                self.assertEqual(fourth["messages"][-1]["category"], "behavioral")
                self.assertEqual(fourth["messages"][-1]["depth"], "senior")
                while fourth["status"] == "active":
                    fourth = self.submit(fourth, "I don't know.")
                result = report(fourth)
                self.assertEqual(len(result["evidence"]), 8)
                self.assertEqual([x["category"] for x in result["evidence"]], fourth["question_plan"])
                self.assertEqual(set(fourth["question_plan"]), {"technical", "behavioral", "scenario", "hr"})
                scenario = next(x for x in result["evidence"] if x["category"] == "scenario")
                self.assertNotIn("slow response", scenario["question"])
                self.assertEqual(result["evidence"][-1]["assessment"]["action"], "finish")
                with patch("backend.second_read.compare") as compare:
                    second_read.evaluate(result, 3, "local")
                self.assertEqual(compare.call_args.args[1:3], (result["evidence"][1]["question"], FIX))

    def test_no_more_than_one_probe_and_no_advance_for_a_missing_mechanism(self):
        s = self.submit(self.start(), FIRST)
        s = self.submit(s, "I render every result regardless of arrival order.")
        self.assertEqual(s["messages"][-1]["probe"], "check_claim")
        s = self.submit(s, GAP)
        self.assertNotIn("probe", s["messages"][-1])
        self.assertEqual(s["messages"][-2]["assessment"]["policy_reason"], "one_probe_per_example")
        self.assertEqual(s["messages"][-1]["depth"], "junior")

    def test_strong_answer_does_not_spend_an_extra_slot(self):
        s = self.submit(self.start(), FIRST)
        result = self.submit(s, "I keep a log. " + FIX)
        self.assertEqual(result["question_plan"], s["question_plan"])
        self.assertEqual(result["messages"][-2]["assessment"]["quote"], FIX)
        self.assertEqual(result["messages"][-1]["category"], "behavioral")

    def test_short_interview_reserves_categories_and_freezes_reason(self):
        s = self.submit(self.start(question_limit=4), "I wrote the feature but never tested it.")
        self.assertEqual(s["messages"][-2]["assessment"]["policy_reason"], "reserve_remaining_competencies")
        self.assertEqual(s["messages"][-1]["category"], "behavioral")
        with patch("backend.experience.assess", side_effect=AssertionError("rewrote saved cue")):
            self.assertEqual(report(s)["review"]["growth"]["turns"][0]["signal"], "untested")

    def test_cases_require_the_job_duty_and_an_evaluable_question(self):
        for case, job in zip(practice_cases.CASES, (
            "Build React search interfaces.", "Manage PostgreSQL bookings.", "Build checkout APIs.",
            "Develop SQL counts.", "Style responsive CSS images.", "Use JavaScript fetch clients.")):
            with self.subTest(job=job):
                s = self.start(job_description=job)
                focus = next(f for f in s["role_plan"] if f["term"].casefold() == case.skill)
                self.assertEqual(practice_cases.select(s, focus), case)
                self.assertEqual(len({case.question(level) for level in ("entry","junior","mid","senior","lead")}), 5)
                q = dict(role="assistant", category="technical", content=case.question("mid"))
                self.assertEqual(technical_review.inspect(q, GAP)[0].key, case.concept)
                s["messages"].append(q)
                self.assertIsNone(practice_cases.select(s, focus))
        s = self.start(job_description="Build React interfaces. Maintain a separate search engine.")
        self.assertIsNone(practice_cases.select(s, s["role_plan"][0]))

    def test_model_cannot_replace_the_case_with_an_unrelated_skill_question(self):
        s = self.start()
        focus = s["role_plan"][0]
        messages, sources = model_questions.prompt(s, "", focus, "technical")
        self.assertIn("older search", json.loads(messages[-1]["content"])["exact_topic_for_next_question"])
        raw = json.dumps(dict(kind="grounded", source_ids=["JD-1"], question="How would you learn React?"))
        with self.assertRaisesRegex(ValueError, "practice case"):
            check_model_question(s, "", focus, "technical", sources, raw)
