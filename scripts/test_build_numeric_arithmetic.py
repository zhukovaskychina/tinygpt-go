import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_numeric_arithmetic import build


class TestNumericArithmetic(unittest.TestCase):
    def test_counts_and_answers(self):
        rows = build()
        self.assertEqual(len(rows), 3 * 24 * 2)
        forward = next(r for r in rows if r["messages"][0]["content"] == "12×1000等于多少？")
        inverse = next(r for r in rows if r["messages"][0]["content"] == "12000÷1000等于多少？")
        self.assertEqual(forward["messages"][1]["content"], "答案：12000。")
        self.assertEqual(inverse["messages"][1]["content"], "答案：12。")


if __name__ == "__main__":
    unittest.main()
