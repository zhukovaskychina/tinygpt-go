import random
import unittest

from eval_mixed_train_fit import check_scene, normalize, summary
from prepare_binding_curriculum import binding_scene, relation_scene


class SmallPool:
    def sample(self,rng,n,profile,avoid=()):
        candidates=[f"人{chr(0x4e00+i)}" for i in range(100)]
        return rng.sample([c for c in candidates if c not in avoid],n)


def scored(stage,rows):
    for r in rows:
        r.update(normalize(stage,r))
        r.update(correct=True,format_ok=True,finish_reason="eos",answer_token_ce=[.1],
                 three_class_ce=None if stage=="binding" else .2,three_class_pred=None if stage=="binding" else r["answer"])
    return rows


class MixedFitMetrics(unittest.TestCase):
    def test_full_binding_scene_credit_is_sensitive_to_one_role(self):
        rows=list(binding_scene(0,random.Random(1),SmallPool()))
        check_scene("binding",rows[0]["scene"],rows)
        scored("binding",rows)
        next(r for r in rows if r["kind"]=="right").update(correct=False,finish_reason="length")
        out=summary("binding",rows)
        self.assertEqual(out["groups"]["all/left_and_right"]["correct"],0)
        self.assertEqual(out["groups"]["all/larger_and_smaller"]["correct"],1)
        self.assertEqual(out["groups"]["all/all_scene_rows"]["correct"],0)
        self.assertEqual(out["by_condition"]["kind=right"]["actual_stop"],{"length":1})
        with self.assertRaisesRegex(ValueError,"incomplete"):
            check_scene("binding",rows[0]["scene"],rows[:-1])

    def test_triad_renaming_flipped_query_and_variable_short_support(self):
        r0=list(relation_scene(0,2,random.Random(2),SmallPool()))
        r1=list(relation_scene(1,2,random.Random(2),SmallPool()))
        for members in (r0,r1):
            check_scene("hops2",members[0]["scene"],members)
        with self.assertRaisesRegex(ValueError,"incomplete"):
            check_scene("hops2",r0[0]["scene"],[r for r in r0 if r["variant"]!="rename"])
        rows=scored("hops2",r0+r1)
        next(r for r in rows if r["scene"]==r0[0]["scene"] and r["variant"]=="flip" and r["kind"]=="unknown")["correct"]=False
        out=summary("hops2",rows)
        self.assertEqual(out["groups"]["all/all3_both_base_rename"],{"correct":1,"n":1,"rate":1.0})
        self.assertEqual(out["groups"]["all/all3_short"]["n"],1)
        self.assertEqual(out["groups"]["all/all_changed_same_query_pairs"]["correct"],1)
        self.assertEqual(out["groups"]["all/all_scene_rows"]["correct"],1)
        self.assertAlmostEqual(out["by_condition"]["view/kind=flip/unknown"]["three_class_conditional_ce"],.2)


if __name__=="__main__":
    unittest.main()
