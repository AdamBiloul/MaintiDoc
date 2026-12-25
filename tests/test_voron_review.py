from collections import Counter
import json
from pathlib import Path
import unittest

from maintidoc.voron_review import read_review, reviewed_pairs

DATA = Path(__file__).resolve().parents[1] / "data/adaptation"


class VoronReviewTests(unittest.TestCase):
    def setUp(self):
        self.dataset = json.loads((DATA / "voron_a_relire.json").read_text(encoding="utf-8"))
        self.path = DATA / "voron_revue_ia.csv"

    def test_consistency(self):
        decisions = read_review(self.dataset, self.path)
        self.assertEqual(len(decisions), 120)
        pairs = list(reviewed_pairs(self.dataset, decisions))
        self.assertEqual(len(pairs), 800)
        self.assertEqual(len(set(p["question"] for p in pairs)), 100)
        self.assertEqual(set(p["split"] for p in pairs), {"train", "dev", "test"})
        self.assertEqual(set(Counter(p["question"] for p in pairs).values()), {8})
        self.assertTrue(all(p["review_type"] == "IA" for p in pairs))
        for key in ("document_id", "text"):
            splits = {}
            for pair in pairs:
                value = pair.get(key) or pair["source"][key]
                self.assertEqual(splits.setdefault(value, pair["split"]), pair["split"])

    def test_rejects_stale_review(self):
        self.dataset["queries"][0]["candidates"].reverse()
        with self.assertRaises(ValueError):
            read_review(self.dataset, self.path)
