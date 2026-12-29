"""Exercise the saved conversation and the two live question paths."""
import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend.interview_memory import conflicts
from backend.live_interviewer import Store, answer_events, create_session, grounded_question, report, voice_question
from backend.quick_questions import quick_question
from scripts.audit_memory import CASES, CONFIG, LATENCY, SQL, review_forms, run_case


def flags(*answers):
    session = dict(CONFIG, experience_plan=True, messages=[
        dict(role="user", content=a) for a in answers])
    return conflicts(session, [{"term": "SQL"}])


class MultiTurnTests(unittest.TestCase):
    def test_review_is_blind_and_preserves_partial_work(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            rows = [{"actual": "none"} for _ in CASES]
            self.assertIn("pending", review_forms(rows, path))
            for person in ("A", "B"):
                file = path / f"review_{person}.csv"
                with file.open(encoding="utf-8", newline="") as src:
                    header, *records = csv.reader(src)
                self.assertEqual(header, ["case_id", "question_limit", "answer_2", "answer_7", "decision", "reason"])
                self.assertTrue(all(r[-2:] == ["", ""] for r in records))
                with file.open("w", encoding="utf-8", newline="") as dst:
                    writer = csv.writer(dst)
                    writer.writerow(header)
                    writer.writerows(r[:-2] + ["none", "test only"] for r in records)
                if person == "A":
                    self.assertIn("pending", review_forms(rows, path))
            self.assertIn("agreed on 16/16", review_forms(rows, path))

    def test_all_scripted_interviews(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "cases.db")
            for case in CASES:
                with self.subTest(case=case[0]):
                    row = run_case(store, case)
                    self.assertEqual(row["actual"], case[3])
                    if case[3] != "none":
                        flag, = row["flags"]
                        self.assertEqual((flag["source"], flag["answer_number"]), ("Q2", 7))
                        self.assertEqual((flag["quote"], flag["answer_quote"]), case[1:3])

    def test_live_retry_and_reload(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "live.db"
            store = Store(path)
            session = create_session(dict(CONFIG, question_limit=12))
            store.put(session)

            def send(snapshot, answer, provider):
                n = snapshot["question_count"]
                return list(answer_events(store, snapshot["id"], answer, grounded_provider=provider,
                                          expected_turn=n, expected_version=snapshot.get("version", 0),
                                          request_id=str(n), voice_mode="quick"))[-1]["session"]

            for i in range(1, 7):
                session = send(session, LATENCY if i == 2 else "I prefer to explain with a concrete example.", quick_question)
            revised = "I reduced checkout latency by 15%."
            with patch("urllib.request.urlopen", side_effect=AssertionError("unexpected model call")):
                for provider in (quick_question, voice_question, grounded_question):
                    question = provider(session, revised)
                    self.assertIn("question 2", question["content"])
                    self.assertNotIn("%", question["content"])
                    self.assertEqual([s["text"] for s in question["sources"][-2:]], [LATENCY, revised])
                first = send(session, revised, voice_question)
                store = Store(path)
                retry = send(session, revised, voice_question)
                self.assertEqual(first["messages"], retry["messages"])
                self.assertEqual(retry["question_count"], 8)
                self.assertEqual(report(retry)["review"]["clarifications"][0]["status"], "asked")
                done = send(retry, "The figures are for different workloads.", quick_question)
                late_retry = send(session, revised, voice_question)
                self.assertEqual(late_retry["messages"], done["messages"])
                self.assertEqual(sum(m.get("probe") == "clarification" for m in done["messages"]), 1)
                flag, = report(done)["review"]["clarifications"]
                self.assertEqual((flag["asked"], flag["status"], flag["response"]),
                                 (8, "answered", "The figures are for different workloads."))
                fresh = create_session(dict(CONFIG, question_limit=12))
                self.assertFalse(conflicts(fresh, [], revised))

    def test_uncertain_or_noncomparable(self):
        for later in ("I reduced checkout latency to 15%.", "I reduced checkout latency by 15 ms.",
                      "I reduced checkout latency by roughly 15%.", "I reduced checkout latency by 10-15%.",
                      "I reduced checkout latency by 40 percent.", "I reduced checkout latency by 15% in staging.",
                      "I reduced checkout p95 latency by 15%.", "I reduced checkout latency by 15% or 20%."):
            with self.subTest(later=later):
                self.assertFalse(flags(LATENCY, later))
        self.assertFalse(flags(SQL, "On the billing dashboard I did not use SQL."))
        self.assertFalse(flags("I led the Atlas migration.", "My teammate only observed the Atlas migration."))
        self.assertFalse(flags("I led the Atlas migration.", "I did not design the Atlas migration."))
        self.assertFalse(flags("I led the Atlas data migration.", "I only observed the Beacon data migration."))
        self.assertFalse(flags(SQL, "My colleague never used SQL but I did."))
        self.assertFalse(flags("I never used SQL on the billing dashboard.", SQL))

    def test_denied_work_can_use_a_synonym_or_a_list(self):
        for first, later in [
                ("I wrote all the catalog code.", "I did not implement the catalog."),
                ("I built the catalog.", "I didn't design or build the catalog.")]:
            with self.subTest(first=first):
                flag, = flags(first, later)
                self.assertEqual(flag["key"], "ownership")

    def test_corrections_and_scoped_repeats(self):
        revised = "I reduced checkout latency by 15%."
        flag, = flags(LATENCY, "I misspoke. " + revised)
        self.assertEqual(flag["status"], "corrected")
        self.assertEqual(flag["answer_quote"], "I misspoke. " + revised)
        self.assertEqual(len(flags(LATENCY, revised, LATENCY)), 1)
        a, b = flags(LATENCY + " Search latency was 200 ms.", revised + " Search latency was 100 ms.")
        self.assertNotEqual(a["key"], b["key"])
        self.assertEqual((a["quote"], b["quote"]), (LATENCY, "Search latency was 200 ms."))
