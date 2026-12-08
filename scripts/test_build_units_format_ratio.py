import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_format_ratio import build


class TestFormatRatio(unittest.TestCase):
    def test_ratio_and_no_duplicate_questions(self):
        rows, trace_count = build()
        self.assertEqual(len(rows), 384)
        self.assertEqual(trace_count, 192)
        self.assertEqual(sum(r["kind"] == "apply-direct" for r in rows), 192)
        questions = [r["messages"][0]["content"] for r in rows]
        self.assertEqual(len(questions), len(set(questions)))


if __name__ == "__main__":
    unittest.main()
