"""Experience changes the interview scope, never the candidate's rating."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backend import experience
from backend.live_interviewer import Store, create_session, quick_question, voice_question
from backend.grounding import grounded_messages
from scripts.benchmark_generalization import interview
from scripts.benchmark_intelligence import cases

CFG = dict(role="Full-Stack Developer", experience="3", target_level="senior", question_limit=8,
           resume="I wrote Java for a clinic.",
           job_description="Build Java APIs for appointment booking. Test React and PostgreSQL.")
EXAMPLE = "I added a unique slot constraint and tested two concurrent requests. Only one booking succeeded."


class ExperienceTests(unittest.TestCase):
    def session(self, **changes):
        return create_session({**CFG, **changes}, require_profile=True)

    def test_input_boundaries_and_cap(self):
        for years in ("", " ", "-1", "nan", "3 years", "100", "99.5", "0.001", True, None):
            with self.subTest(years=years), self.assertRaises(ValueError):
                self.session(experience=years)
        for level in ("", "unknown", None):
            with self.assertRaises(ValueError):
                self.session(target_level=level)
        self.assertEqual(self.session(experience="11", target_level="junior")["experience_plan"]["start"], "junior")

    def test_different_openings_for_same_documents(self):
        openings = []
        for years, depth in zip(("0", "1.5", "3", "6", "9"), experience.LEVELS):
            first = self.session(experience=years, target_level="lead")["messages"][0]
            self.assertEqual(first["depth"], depth)
            self.assertIn("Java", first["content"])
            openings.append(first["content"])
        self.assertEqual(len(set(openings)), 5)

    def test_same_prompt_different_actions_and_only_one_probe(self):
        for handler in (quick_question, voice_question):
            session = self.session()
            with patch("urllib.request.urlopen", side_effect=AssertionError("unnecessary inference")):
                for answer, signal in [
                    ("I built it but never tested it.", "untested"),
                    ("I checked the same slot was free before writing it.", "race"),
                    ("Two concurrent requests arrived and both bookings succeeded.", "conflict"),
                    ("The tests passed so this can never break.", "assumption"),
                ]:
                    with self.subTest(answer=answer, handler=handler):
                        self.assertEqual(handler(session, answer).get("probe"), signal)
        self.assertEqual(quick_question(session, EXAMPLE)["depth"], "senior")
        self.assertEqual(quick_question(session, "I don't know.")["depth"], "junior")
        self.assertEqual(experience.assess(session["messages"][0], EXAMPLE)[0], "example")

    def test_qualified_claim_measurement_and_ownership(self):
        previous = self.session()["messages"][0]
        for answer, expected in (
            ("Our team configured the dashboard.", "ownership"),
            ("I implemented cache invalidation. It was faster.", "measurement"),
            ("I introduced automatic retries for failed writes.", "verification"),
            ("I measured a 20% drop in latency. That does not guarantee future performance.", "example"),
            ("I checked the preview but haven't reviewed the final page.", "untested"),
        ):
            with self.subTest(answer=answer):
                self.assertEqual(experience.assess(previous, answer)[0], expected)

    def test_diagnostics_are_not_an_availability_check(self):
        question = dict(category="scenario", content="Two people reserved the same slot at once.")
        self.assertEqual(experience.assess(question, "I would check server logs.")[0], "detail")
        self.assertEqual(experience.assess(question, "I checked availability before writing.")[0], "race")

    def test_model_instructions_include_adjusted_scope(self):
        messages, _, _ = grounded_messages(self.session(), EXAMPLE)
        self.assertIn(experience.SCOPE["senior"], messages[0]["content"])

    def test_senior_practice_combines_scenario_and_follow_up(self):
        session = self.session()
        example = dict(category="scenario", depth="senior", question="Imagine a release goes wrong.",
                       answer="I would check the error rate and compare it to the last release.")
        review = experience.growth_review(session, [example])
        self.assertIn("roll back", review["practice"])
        follow = dict(example, probe="detail", answer="I would roll back if errors doubled.")
        updated = experience.growth_review(session, [example, follow])
        self.assertIn("Q1–2", updated["practice"])
        self.assertNotIn("when you would roll back", updated["practice"])

    def test_full_stack_descriptions_at_three_starting_levels(self):
        descriptions = {row["scenario"]: row for row in cases().values()}
        self.assertEqual(len(descriptions), 30)
        for row in descriptions.values():
            openings = set()
            for years, start in ((0, "entry"), (3, "mid"), (6, "senior")):
                session = self.session(experience=years, resume=row["resume"], job_description=row["job_description"])
                first = session["messages"][0]
                self.assertEqual(first["depth"], start)
                openings.add(first["content"])
                session["question_count"] = session["question_plan"].index("scenario")
                result = quick_question(session, "I'm not sure.")
                self.assertEqual(result["depth"], "senior")
                self.assertEqual(result["kind"], "hypothetical")
                self.assertTrue(any(s["id"].startswith("JD-") and s["text"] in row["job_description"]
                                    for s in result["sources"]))
            self.assertEqual(len(openings), 3)

    def test_saved_depth_and_review_across_lengths(self):
        with TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "sessions.db")
            for count in (4, 8, 20):
                with self.subTest(count=count):
                    answers = ["I added the handler but never tested it.", EXAMPLE] + ["I don't know."]*(count-2)
                    session, result = interview(store, CFG, answers)
                    self.assertEqual(session["status"], "completed")
                    rows = result["evidence"]
                    self.assertEqual(len(set(r["question"] for r in rows)), count)
                    self.assertTrue(all(r["depth"] in experience.LEVELS for r in rows))
                    if count >= 8:
                        self.assertEqual(rows[1]["probe"], "untested")
                        self.assertFalse(rows[2]["probe"])
                    scenario = next(r for r in rows if r["category"] == "scenario")
                    self.assertIn("same slot", scenario["question"])
                    self.assertEqual(scenario["depth"], "senior")
                    growth = result["review"]["growth"]
                    self.assertEqual((growth["start"], growth["target"]), ("mid", "senior"))
                    self.assertIn("Q", growth["practice"])
                    self.assertEqual(growth["turns"][0]["quote"], answers[0])
                    self.assertEqual(growth["turns"][0]["signal"], "untested")
                    self.assertNotIn("score", growth)
