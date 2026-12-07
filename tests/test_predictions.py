import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import predictions  # noqa: E402

ITEMS = [
    {"target": "2330", "direction": "up", "horizon": "1d", "reason": "ADR 上漲"},
    {"target": "NVDA", "direction": "down", "horizon": "1w", "reason": "估值偏高"},
]


class PredictionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "predictions.jsonl"
        self.path.write_text("", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_then_pending(self):
        predictions.add(self.path, "2026-12-08-am", ITEMS)
        pend = predictions.pending(self.path)
        self.assertEqual([p["target"] for p in pend], ["2330", "NVDA"])
        self.assertTrue(all(p["status"] == "pending" and p["report_id"] == "2026-12-08-am" for p in pend))

    def test_resolve_updates_status(self):
        predictions.add(self.path, "2026-12-08-am", ITEMS)
        predictions.resolve(self.path, "2026-12-08-am", "2330", "correct", "收漲 1.5%")
        pend = predictions.pending(self.path)
        self.assertEqual([p["target"] for p in pend], ["NVDA"])
        done = [p for p in predictions.load(self.path) if p["target"] == "2330"][0]
        self.assertEqual((done["status"], done["note"]), ("correct", "收漲 1.5%"))
        self.assertIn("收漲", self.path.read_text(encoding="utf-8"))

    def test_resolve_unknown_raises(self):
        predictions.add(self.path, "2026-12-08-am", ITEMS)
        with self.assertRaises(KeyError):
            predictions.resolve(self.path, "2026-12-08-am", "2317", "wrong", "x")

    def test_resolve_rejects_bad_result(self):
        predictions.add(self.path, "2026-12-08-am", ITEMS)
        with self.assertRaises(ValueError):
            predictions.resolve(self.path, "2026-12-08-am", "2330", "maybe", "x")

    def test_load_missing_file_is_empty(self):
        self.assertEqual(predictions.load(Path(self.tmp.name) / "nope.jsonl"), [])

    def test_add_is_idempotent(self):
        predictions.add(self.path, "2026-12-08-am", ITEMS)
        predictions.add(self.path, "2026-12-08-am", ITEMS)
        self.assertEqual(len(predictions.load(self.path)), 2)


if __name__ == "__main__":
    unittest.main()
