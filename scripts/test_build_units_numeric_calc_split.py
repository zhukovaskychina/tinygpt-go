import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_numeric_calc_split import build


class TestNumericCalcSplit(unittest.TestCase):
    def test_counts_and_disjoint_pairs(self):
        train, holdout = build()
        self.assertEqual(len(train), 240)
        self.assertEqual(len(holdout), 240)
        train_pairs = {r["family"] for r in train}
        holdout_pairs = {r["family"] for r in holdout}
        self.assertFalse(train_pairs & holdout_pairs)
        self.assertTrue(all(r["kind"] == "apply-trace" for r in train))
        self.assertTrue(all(r["kind"] == "apply-direct" for r in holdout))


if __name__ == "__main__":
    unittest.main()
