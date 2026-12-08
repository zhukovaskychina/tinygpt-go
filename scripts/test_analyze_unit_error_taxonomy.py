import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_unit_error_taxonomy import analyze, classify


class TestUnitErrorTaxonomy(unittest.TestCase):
    def test_final_only_and_error_classes(self):
        self.assertEqual(classify("1米=100厘米；答案：100厘米。",
                                  "1米=100厘米；答案：100厘米。"), "strict_exact")
        self.assertEqual(classify("答案：100厘米。",
                                  "1米=100厘米；答案：100厘米。"), "final_correct_non_exact")
        self.assertEqual(classify("答案：100毫米。", "答案：100厘米。"), "unit_error")
        self.assertEqual(classify("答案：10厘米。", "答案：100厘米。"),
                         "value_calculation_error")
        self.assertEqual(classify("答案：10毫米。", "答案：100厘米。"),
                         "value_and_unit_error")
        self.assertEqual(classify("不知道。", "答案：100厘米。"),
                         "no_or_ambiguous_answer")
        self.assertEqual(classify("答案：1000米。", "1千米=1000米。"), "final_correct_non_exact")
        self.assertEqual(classify("3千克500克重。", "3千克500克和2千克800克谁重？",
                                  "3千克500克和2千克800克谁重？"),
                         "target_not_quantity")

    def test_analysis_buckets(self):
        rows = [{"kind": "apply", "messages": [{"role": "user", "content": "x"},
                                                {"role": "assistant", "content": "答案：100厘米。"}]}]
        out = analyze(rows, ["答案：100毫米。"], "dev")
        self.assertEqual(out["dev:apply"]["unit_error"], 1)
        self.assertEqual(out["dev:all"]["unit_error"], 1)


if __name__ == "__main__":
    unittest.main()
