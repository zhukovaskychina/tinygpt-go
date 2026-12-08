import unittest

from probe_degree_label_order import LABELS, can_shift_classes, summarize


class DegreeOrderTest(unittest.TestCase):
    def test_shared_bias_can_hide_real_switch(self):
        rows = []
        for view in ("base","counter","sham"):
            for facet, connected in zip(("probe_forward","probe_reverse"),LABELS[:2]):
                gold = LABELS[2] if view == "counter" else connected
                scores = {label:float(label == gold) - 5*(label == LABELS[2]) for label in LABELS}
                rows.append(dict(scene="one",view=view,facet=facet,answer=gold,scores=scores,
                                 correct=max(scores,key=scores.get) == gold))
        got = summarize(rows)["counts"]
        self.assertEqual(got["both_directions_beat_both_connected"],1)
        self.assertEqual(got["actual_free_all_six"],0)
        self.assertEqual(got["per_scene_class_bias_upper_bound"],1)
        for row in rows:
            row["scores"] = {label:0. for label in LABELS}
        self.assertFalse(can_shift_classes(rows))

    def test_three_way_cycle_prevents_joint_solution(self):
        # Every pair alone is feasible, but 0>1>2>0 demands incompatible biases.
        rows = []
        for i,gold in enumerate(LABELS):
            rows.append({"answer":gold, "scores":{gold:0., LABELS[(i+1)%3]:1., LABELS[(i+2)%3]:-2.}})
        self.assertFalse(can_shift_classes(rows))


if __name__ == "__main__":
    unittest.main()
