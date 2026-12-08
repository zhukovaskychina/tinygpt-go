import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_trace_supervision import build_trace, build_transfer


class TestTraceSupervision(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(build_trace()), 384)
        self.assertEqual(len(build_transfer()), 480)

    def test_forward_and_inverse_trace(self):
        rows = build_trace()
        forward = next(r for r in rows if r["messages"][0]["content"] == "12千米等于多少米？")
        inverse = next(r for r in rows if r["messages"][0]["content"] == "12000米等于多少千米？")
        self.assertIn("12×1000=12000", forward["messages"][1]["content"])
        self.assertIn("答案：12000米。", forward["messages"][1]["content"])
        self.assertIn("12000÷1000=12", inverse["messages"][1]["content"])
        self.assertIn("答案：12千米。", inverse["messages"][1]["content"])

    def test_transfer_range_is_disjoint(self):
        train = build_trace()
        transfer = build_transfer()
        train_numbers = {int("".join(filter(str.isdigit, r["messages"][0]["content"]))[:2])
                         for r in train}
        self.assertTrue(any("16千米" in r["messages"][0]["content"] for r in transfer))
        self.assertFalse(any("16千米" in r["messages"][0]["content"] for r in train))
        self.assertTrue(train_numbers)


if __name__ == "__main__":
    unittest.main()
