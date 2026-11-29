from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("prepare_v4_matched_minimal_flip.py")
spec = importlib.util.spec_from_file_location("matched_flip", SCRIPT)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class MatchedFlipTests(unittest.TestCase):
    def test_triplet_keeps_query_and_background_and_flips_one_fact(self):
        rows = module.make_size_triplet("小甲球", "小乙球", "小丙球", ["小丁球比小戊球大。", "小己球比小庚球大。"], "g1")
        self.assertEqual([r["answer"] for r in rows], ["是", "否", "无法确定"])
        self.assertEqual(len({r["messages"][0]["content"].rsplit("。", 1)[-1] for r in rows}), 1)
        fact_sets = [r["facts"] for r in rows]
        self.assertTrue(all(fact_sets[i][:-1] == fact_sets[0][:-1] for i in range(3)))
        self.assertEqual(len({facts[-1] for facts in fact_sets}), 3)
        self.assertTrue(all(len(fact_sets[i]) == len(fact_sets[0]) for i in range(3)))

    def test_information_triplet_keeps_query_and_rule(self):
        rows = module.make_information_triplet("小甲兔", "树下", "窗边", "小乙兔", ["小丙兔在门口。"], "g2")
        self.assertEqual([r["answer"] for r in rows], ["是", "否", "无法确定"])
        self.assertEqual(len({r["messages"][0]["content"].rsplit("。", 1)[-1] for r in rows}), 1)
        self.assertEqual(len({tuple(r["rules"]) for r in rows}), 1)
        self.assertEqual([len(r["facts"]) for r in rows], [2, 2, 2])

    def test_split_has_disjoint_names_and_reproducible_hashes(self):
        a = module.build_dataset()
        b = module.build_dataset()
        self.assertEqual(a, b)
        self.assertFalse(a["train_names"] & a["dev_names"])
        self.assertFalse(a["train_names"] & a["holdout_names"])
        self.assertFalse(a["dev_names"] & a["holdout_names"])
        self.assertEqual(len(a["train_size"]), 192)
        self.assertEqual(len(a["train_information"]), 192)
        self.assertEqual(len(a["dev_size"]), 48)
        self.assertEqual(len(a["holdout_size"]), 48)
        vocab = set(module.VOCAB.read_text(encoding="utf-8-sig"))
        rows = [row for key, value in a.items() if key.endswith(("size", "information")) and isinstance(value, list) for row in value]
        for row in rows:
            text = row["messages"][0]["content"] + row["messages"][1]["content"]
            self.assertLessEqual(set(text), vocab, f"unsupported chars: {set(text) - vocab}")


if __name__ == "__main__":
    unittest.main()
