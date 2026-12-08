import unittest
from probe_one_fact_name_choice import group_scores


class OneFactChoiceTests(unittest.TestCase):
    def test_entity_bias_and_free_generation_are_counted_separately(self):
        rows = []
        names = ("柳青","柳红")
        for view in ("ab","ba"):
            for cmp in ("大","小"):
                for i, slot in enumerate(("larger","smaller")):
                    target = names[i ^ (view=="ba") ^ (cmp=="小")]
                    scores = {n:(4.0 if n==names[0] else 0.0)+float(n==target) for n in names}
                    rows.append(dict(group="scene",view=view,comparator=cmp,slot=slot,answer=target,
                                     scores=scores,top_correct=max(scores,key=scores.get)==target,
                                     free_correct=False,selected_other=False))
        result = group_scores(rows)
        self.assertEqual(result["positive_switch"],4)
        self.assertEqual(result["counts"]["both_roles_choice"],0)
        self.assertEqual(result["free_error_types"],{"outside_both":8})
        with self.assertRaises(ValueError):
            group_scores(rows[:-1])


if __name__ == "__main__":
    unittest.main()
