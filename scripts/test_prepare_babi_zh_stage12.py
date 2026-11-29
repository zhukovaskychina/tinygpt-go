import collections
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prepare_babi_zh_stage12 as b


class BabiChineseTests(unittest.TestCase):
    def test_size_fit_direction_and_shortest_path(self):
        small = b.OBJECTS["chocolate"]
        middle = b.OBJECTS["box"]
        large = b.OBJECTS["chest"]
        f = b.parse_fact(18, "The chocolate fits inside the box.", 1)
        self.assertEqual((f.a, f.b), (middle, small))
        self.assertEqual(b.parse_question(18, "Does the chocolate fit in the box?"), (middle, small))
        facts = [f, b.Fact("edge", large, middle)]
        self.assertEqual(len(b.shortest_path(facts, large, small)), 2)
        self.assertIsNone(b.shortest_path(facts, small, large))
        facts.append(b.Fact("edge", large, small))
        self.assertEqual(len(b.shortest_path(facts, large, small)), 1)
        with self.assertRaisesRegex(ValueError, "cyclic"):
            b.size_world(facts + [b.Fact("edge", small, large)])

    def test_latest_location_not_contradictory_conjunction(self):
        raw = ("1 Mary is in the kitchen.\n2 Mary moved to the bedroom.\n"
               "3 Is Mary in the kitchen?\tno\t2\n").encode()
        rows, bad = b.parse_source(raw, 9, "official-train")
        self.assertFalse(bad)
        self.assertEqual(rows[0][0]["answer"], "否")
        self.assertEqual(len(rows[0][1]), 1)
        self.assertEqual(len(rows[0][0]["source_history_zh"]), 2)
        self.assertIn(b.PLACES["bedroom"], rows[0][0]["question"])

    def test_duplicate_candidate_label_is_quarantined(self):
        raw = ("1 Mary is either in the kitchen or the kitchen.\n"
               "2 Is Mary in the kitchen?\tmaybe\t1\n"
               "3 Is Mary in the bedroom?\tno\t1\n").encode()
        rows, bad = b.parse_source(raw, 10, "official-train")
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0]["recomputed_answer"], "是")

    def test_two_constraint_elimination_and_open_unknown(self):
        person = b.PEOPLE["Mary"]
        a, c, d = b.DOMAIN[:3]
        pair = [b.Fact("or", person, places=(a, c)), b.Fact("not", person, places=(a,))]
        self.assertEqual(b.judge_info(pair, person, c), "是")
        self.assertEqual(b.judge_info(pair, person, c, True), "否")
        self.assertEqual(len(b.min_info_support(pair, person, c, False, "是")), 2)
        self.assertEqual(b.judge_info([pair[1]], person, c), "无法确定")
        three = [b.Fact("or", person, places=(a, c, d)), pair[1]]
        self.assertEqual(b.judge_info(three, person, c), "无法确定")
        self.assertIsNone(b.min_info_support(three, person, c, False, "无法确定"))
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            b.judge_info([b.Fact("in", person, places=(a,)), pair[1]], person, a)

    def test_derived_rows_keep_parent_and_do_not_fake_unknown_depth(self):
        raw = ("1 Mary is either in the kitchen or the bedroom.\n"
               "2 Is Mary in the kitchen?\tmaybe\t1\n").encode()
        rows, _ = b.parse_source(raw, 10, "official-train")
        derived = b.derive_information(rows)
        self.assertTrue(derived)
        self.assertEqual({r["answer"] for r in derived}, {"是", "否", "无法确定"})
        for row in derived:
            self.assertEqual(row["split"], rows[0][0]["split"])
            self.assertEqual(row["root_source_world"], rows[0][0]["fact_scene"])
            self.assertNotIn("proof_depth", row)
            if row["answer"] != "无法确定":
                self.assertEqual(row["support_fact_count"], 2)
            else:
                self.assertIsNone(row["support_fact_count"])
        self.assertEqual({r["augmentation"]["fact_order"] for r in derived}, {0, 1})

    def test_world_and_root_world_cannot_cross_splits(self):
        rows = [{"fact_scene": "world", "root_source_world": "root-a", "split": "train"},
                {"fact_scene": "world", "root_source_world": "root-b", "split": "dev"},
                {"fact_scene": "other", "root_source_world": "root-a", "split": "holdout"}]
        kept, dropped = b.filter_world_ownership(rows)
        self.assertEqual(dropped, 1)
        self.assertEqual({r["split"] for r in kept}, {"dev", "holdout"})

    def test_selection_balances_labels_and_visits_worlds(self):
        rows = []
        for label in ("是", "否", "无法确定"):
            for world in range(5):
                for copy in range(3):
                    rows.append({"task": "information", "answer": label, "scene_group": str(world), "id": f"{label}-{world}-{copy}"})
        chosen = b.balanced_select(rows, 4)
        self.assertEqual(collections.Counter(r["answer"] for r in chosen), {"是": 4, "否": 4, "无法确定": 4})
        for label in ("是", "否", "无法确定"):
            self.assertEqual(len({r["scene_group"] for r in chosen if r["answer"] == label}), 4)


if __name__ == "__main__":
    unittest.main()
