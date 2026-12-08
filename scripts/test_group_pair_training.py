import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from group_pair_training import group_rows


class TestGroupRows(unittest.TestCase):
    def test_pair_id_becomes_counterfactual_group(self):
        rows = [{"pair_id": "p1"}, {"pair_id": "p1"}, {}]
        out = group_rows(rows)
        self.assertEqual([r.get("counterfactual_group") for r in out], ["p1", "p1", None])

    def test_does_not_mutate_input(self):
        rows = [{"pair_id": "p1"}]
        out = group_rows(rows)
        self.assertNotIn("counterfactual_group", rows[0])
        self.assertEqual(out[0]["counterfactual_group"], "p1")


if __name__ == "__main__":
    unittest.main()
