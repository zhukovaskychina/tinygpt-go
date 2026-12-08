import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_jsonl_exact import exact_match, norm, trajectory_match, unit_norm


class TestExactMatch(unittest.TestCase):
    def test_counts(self):
        rows = [{"messages": [{"role": "user", "content": "1米=？厘米"},
                              {"role": "assistant", "content": "100厘米。"}]}]
        self.assertEqual(exact_match(rows, ["100厘米。"])["correct"], 1)
        self.assertEqual(exact_match(rows, [" 100 厘米。 "])["correct"], 1)
        self.assertEqual(exact_match(rows, ["101厘米。"])["correct"], 0)

    def test_length_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            exact_match([], ["x"])

    def test_trajectory_requires_all_turns(self):
        rows = [{"messages": [
            {"role": "user", "content": "一"},
            {"role": "assistant", "content": "答1"},
            {"role": "user", "content": "二"},
            {"role": "assistant", "content": "答2"},
        ]}]
        self.assertEqual(trajectory_match(rows, [["答1", "答2"]])["full_correct"], 1)
        self.assertEqual(trajectory_match(rows, [["答1", "错"]])["full_correct"], 0)

    def test_norm_removes_whitespace(self):
        self.assertEqual(norm(" 答 案： 是。 "), "答案：是。")

    def test_unit_normalization_accepts_synonyms(self):
        rows = [{"messages": [{"role": "user", "content": "3000米是多少公里？"},
                              {"role": "assistant", "content": "答案：3公里。"}]}]
        self.assertEqual(exact_match(rows, ["答案：3千米。"])["correct"], 0)
        self.assertEqual(exact_match(rows, ["答案：3千米。"], unit_norm)["correct"], 1)


if __name__ == "__main__":
    unittest.main()
