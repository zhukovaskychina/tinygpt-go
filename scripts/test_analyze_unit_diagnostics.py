import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_unit_diagnostics import (
    answer_marker_period, derivation_prefix_exact, direction, final_answer,
    question_form, split, unit_pair,
)


def row(user, answer, kind="apply", family="length:米-厘米",
        from_unit="米", to_unit="厘米"):
    return {"kind": kind, "family": family, "from_unit": from_unit, "to_unit": to_unit,
            "messages": [{"role": "user", "content": user},
                         {"role": "assistant", "content": answer}]}


class TestUnitDiagnostics(unittest.TestCase):
    def test_final_answer_requires_one_explicit_field(self):
        self.assertEqual(final_answer("答案：3公里。"), (Fraction(3), "千米"))
        self.assertIsNone(final_answer("答案：999千米。草稿里有3千米。"))
        self.assertIsNone(final_answer("答案：3千米。这个答案不正确。"))
        self.assertIsNone(final_answer("答案：3千米。答案：4千米。"))
        self.assertIsNone(final_answer("答案：3光年。"))
        self.assertIsNone(final_answer("答案：不是数字。"))

    def test_proxy_names_match_behavior(self):
        self.assertTrue(answer_marker_period("答案：3千米。"))
        self.assertFalse(answer_marker_period("答案：3千米。草稿里有3千米。"))
        self.assertTrue(derivation_prefix_exact(
            "1米=100厘米；答案：100厘米。", "1米=100厘米；答案：100厘米。"))
        self.assertFalse(derivation_prefix_exact(
            "答案：100厘米。", "1米=100厘米；答案：100厘米。"))

    def test_question_form_direction_and_pair(self):
        self.assertEqual(question_form("2公里是多少米？"), "paraphrase")
        self.assertEqual(question_form("2千米等于多少米？"), "canonical")
        self.assertEqual(direction(row("x", "答案：100厘米。")), "to_smaller")
        self.assertEqual(direction(row("x", "答案：100厘米。", from_unit="厘米", to_unit="米")),
                         "to_larger")
        self.assertEqual(unit_pair(row("x", "答案：100厘米。")), "米->厘米")

    def test_split_separates_metrics_and_exposure(self):
        rows = [row("2米等于多少厘米？", "答案：200厘米。"),
                row("1米10厘米等于多少厘米？",
                    "1米=100厘米，100+10=110厘米；答案：110厘米。", "mixed"),
                row("3米等于多少厘米？", "答案：300厘米。")]
        preds = ["答案：200厘米。", "答案：110厘米。", "答案：300厘米。"]
        out = split(rows, preds, {"1:0": 3, "1:1": 2}, source_index=1)
        apply_bucket = out["kind:apply"]
        mixed_bucket = out["kind:mixed"]
        self.assertEqual((apply_bucket["strict_full"], apply_bucket["numeric_unit_match"],
                          apply_bucket["answer_marker_period"]), (2, 2, 2))
        self.assertEqual((mixed_bucket["strict_full"], mixed_bucket["numeric_unit_match"],
                          mixed_bucket["answer_marker_period"],
                          mixed_bucket["derivation_prefix_scored"],
                          mixed_bucket["derivation_prefix_exact"]), (0, 1, 1, 1, 0))
        self.assertEqual(out["exposure:seen"]["total"], 2)
        self.assertEqual(out["exposure:unseen"]["total"], 1)
        self.assertEqual(out["exposure:seen"]["exposure"], 5)
        self.assertEqual(out["direction:to_smaller"]["total"], 3)


if __name__ == "__main__":
    unittest.main()
