import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_basic_source import merge


class TestBuildBasicSource(unittest.TestCase):
    def test_merges_apply_and_fact(self):
        out = merge([{"kind": "apply", "id": "a"}], [{"kind": "fact", "id": "f"}])
        self.assertEqual([row["id"] for row in out], ["a", "f"])

    def test_rejects_mixed(self):
        with self.assertRaises(ValueError):
            merge([{"kind": "mixed"}], [])

    def test_normalizes_fact_output_format(self):
        facts = [{"kind": "fact", "format": "fact",
                  "messages": [{"role": "user", "content": "1千米等于多少米？"},
                               {"role": "assistant", "content": "1千米=1000米。"}]}]
        out = merge([], facts, normalize_facts=True)
        self.assertEqual(out[0]["format"], "direct")
        self.assertEqual(out[0]["messages"][1]["content"], "答案：1000米。")


if __name__ == "__main__":
    unittest.main()
