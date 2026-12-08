import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from split_unit_sources import split_rows


class TestSplitUnitSources(unittest.TestCase):
    def test_kind_split_preserves_all_rows(self):
        rows = [{"kind": "apply", "id": "a"}, {"kind": "mixed", "id": "m"},
                {"kind": "apply", "id": "b"}]
        simple, mixed = split_rows(rows)
        self.assertEqual([r["id"] for r in simple], ["a", "b"])
        self.assertEqual([r["id"] for r in mixed], ["m"])
        self.assertEqual(len(simple) + len(mixed), len(rows))

    def test_unknown_kind_rejected(self):
        with self.assertRaises(ValueError):
            split_rows([{"kind": "fact"}])


if __name__ == "__main__":
    unittest.main()
