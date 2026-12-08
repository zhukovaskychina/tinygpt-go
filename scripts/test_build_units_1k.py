import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_1k import (
    build_rows, normalized_quantity, semantic_key, unit_scale, verify,
)


class TestUniqueness(unittest.TestCase):
    def test_duplicate_question_with_new_id_is_rejected(self):
        rows = [{"id": "a", "messages": [{"role": "user", "content": "3千米等于多少米？"}]},
                {"id": "b", "messages": [{"role": "user", "content": "3千米等于多少米？"}]}]
        with self.assertRaises(SystemExit):
            verify(rows)

    def test_scale_and_quantity_are_separate(self):
        self.assertEqual(unit_scale("3千米等于多少米？"), Fraction(1000))
        self.assertEqual(unit_scale("7000克等于多少千克？"), Fraction(1, 1000))
        self.assertEqual(normalized_quantity("3千米等于多少米？"), 3)
        self.assertEqual(normalized_quantity("7000克等于多少千克？"), 7)

    def test_mixed_quantity_is_exact_fraction(self):
        self.assertEqual(normalized_quantity("2米30厘米等于多少米？"), Fraction(23, 10))
        self.assertEqual(normalized_quantity("5米99厘米等于多少米？"), Fraction(599, 100))
        self.assertEqual(normalized_quantity("5米100厘米等于多少米？"), Fraction(6))

    def test_train_and_transfer_quantity_bands(self):
        self.assertLess(normalized_quantity("5米99厘米等于多少米？"), 6)
        self.assertGreaterEqual(normalized_quantity("5米100厘米等于多少米？"), 6)
        self.assertTrue(6 <= normalized_quantity("7000克等于多少千克？") <= 15)

    def test_equivalent_forms_share_key(self):
        self.assertEqual(semantic_key("2米30厘米等于多少米？"),
                         semantic_key("230厘米等于多少米？"))
        self.assertEqual(semantic_key("6千克有多少克？"),
                         semantic_key("6千克等于多少克？"))

    def test_inverse_directions_are_distinct(self):
        self.assertNotEqual(semantic_key("3千米等于多少米？"),
                            semantic_key("3000米等于多少千米？"))

    def test_build_rows_unique_and_in_train_band(self):
        rows = build_rows(60)
        self.assertEqual(len(rows), 60)
        verify(rows)
        for row in rows:
            q = normalized_quantity(row["messages"][0]["content"])
            self.assertGreaterEqual(q, 2)
            self.assertLess(q, 6)

    def test_exclude_keys_are_not_built(self):
        key = semantic_key("3千米等于多少米？")
        rows = build_rows(200, exclude_keys={key})
        self.assertNotIn(key, {semantic_key(r["messages"][0]["content"]) for r in rows})

    def test_train_variants_appear_without_holdout_variants(self):
        text = "".join(r["messages"][0]["content"] for r in build_rows(300))
        self.assertTrue("是多少" in text or "公里" in text or "公斤" in text)
        for holdout in ("合多少", "公分", "块"):
            self.assertNotIn(holdout, text)


if __name__ == "__main__":
    unittest.main()
