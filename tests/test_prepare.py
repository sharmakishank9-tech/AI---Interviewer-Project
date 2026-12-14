import unittest
import tempfile
import json
from pathlib import Path
from training.prepare import examples, build, inventory, write_json


class DatasetSafetyTests(unittest.TestCase):
    def document(self):
        return {"recording_id": "test", "approved": True, "suitable_interview": True,
                "turns": [{"speaker": speaker, "text": text, "approved": True} for speaker, text in
                          [("interviewer", "Tell me about a project."), ("candidate", "I built a service."),
                           ("candidate", "It uses Python."), ("interviewer", "How did you test it?")]]}

    def test_target_is_interviewer_and_candidate_segments_merge(self):
        rows = examples(self.document())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["prompt"][-1], {"role": "user", "content": "I built a service. It uses Python."})
        self.assertEqual(rows[0]["completion"], [{"role": "assistant", "content": "How did you test it?"}])

    def test_unknown_speaker_blocks_training(self):
        document = self.document()
        document["turns"][1]["speaker"] = "unknown"
        with self.assertRaises(ValueError):
            examples(document)

    def test_unreviewed_source_blocks_training(self):
        document = self.document()
        document["approved"] = False
        with self.assertRaises(ValueError):
            examples(document)

    def test_one_sided_recording_blocks_training(self):
        document = self.document()
        document["turns"] = [t for t in document["turns"] if t["speaker"] == "candidate"]
        with self.assertRaises(ValueError):
            examples(document)

    def test_recordings_are_disjoint(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for identifier in ("a", "b", "c"):
                document = self.document()
                document["recording_id"] = identifier
                document["turns"][1]["text"] += identifier
                write_json(root / "training/data/review" / (identifier + ".json"), document)
            summary = build(root, "c")
            self.assertEqual(summary["train_examples"], 2)
            self.assertEqual(summary["eval_examples"], 1)
            train = [json.loads(line) for line in (root / "training/data/train.jsonl").read_text().splitlines()]
            self.assertEqual({row["recording_id"] for row in train}, {"a", "b"})

    def test_duplicates_across_splits_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for identifier in ("a", "b", "c"):
                document = self.document()
                document["recording_id"] = identifier
                write_json(root / "training/data/review" / (identifier + ".json"), document)
            with self.assertRaisesRegex(ValueError, "Identical examples"):
                build(root, "c")

    def test_inventory_preserves_review_work(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "uploads").mkdir()
            (root / "uploads/a.mp4").touch()
            review = root / "training/data/review/a.json"
            write_json(review, self.document())
            before = review.read_bytes()
            inventory(root)
            self.assertEqual(review.read_bytes(), before)

    def test_two_recordings_exclude_silent_unreviewed_third(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for identifier in ("a", "b"):
                document = self.document()
                document["recording_id"] = identifier
                document["turns"][1]["text"] += identifier
                write_json(root / "training/data/review" / (identifier + ".json"), document)
            silent = root / "training/data/review/silent.json"
            write_json(silent, {"recording_id": "silent", "approved": False, "turns": []})
            before = silent.read_bytes()
            summary = build(root, "b", ["a", "b"])
            self.assertEqual(summary["training_recordings"], ["a"])
            self.assertEqual(summary["train_examples"], 1)
            self.assertEqual(summary["eval_examples"], 1)
            self.assertEqual(silent.read_bytes(), before)
            with self.assertRaisesRegex(ValueError, "held-out ID"):
                build(root, "silent", ["a", "b"])
            with self.assertRaisesRegex(ValueError, "at least two"):
                build(root, "a", ["a"])
            with self.assertRaisesRegex(ValueError, "Missing review"):
                build(root, "b", ["missing", "b"])
            with self.assertRaisesRegex(ValueError, "distinct"):
                build(root, "b", ["a", "b", "a"])

    def test_two_recordings_still_require_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for identifier in ("a", "b"):
                document = self.document()
                document["recording_id"] = identifier
                document["approved"] = False
                write_json(root / "training/data/review" / (identifier + ".json"), document)
            with self.assertRaisesRegex(ValueError, "reviewed"):
                build(root, "b", ["a", "b"])


if __name__ == "__main__":
    unittest.main()
