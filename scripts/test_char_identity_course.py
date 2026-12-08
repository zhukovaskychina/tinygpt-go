import unittest

from audit_char_identity_course import decode, family_kind, near_collision
from eval_char_identity_course import report


class CharacterFoundation(unittest.TestCase):
    def test_equality_edits_and_leakage(self):
        for a,b,kind in (("青河","清河","edit"),("青河","青河山","prefix"),("青河","山青河","suffix")):
            self.assertEqual(family_kind(a,b),kind)
            for x,y,want in ((a,a,"是"),(b,b,"是"),(a,b,"否"),(b,a,"否")):
                self.assertEqual(decode(f"【推理】名字：{x}、{y}。两个名字完全相同吗？")[3],want)
            with self.assertRaises(ValueError):
                near_collision({a},{b})
            with self.assertRaises(ValueError):
                near_collision({b},{a})
        with self.assertRaises(ValueError):
            near_collision({"老青河站"},{"青河"})
        near_collision({"青石雨"},{"海山茶"})
        self.assertEqual(decode("名字：山青河。请写出第二个字。")[3],"青")
        self.assertEqual(decode("【抽取】名单：青河、山青河。请写出第二个名字。")[3],"山青河")
        self.assertEqual(decode("字表：青、清。请写出第一个字。")[3],"青")

    def test_binary_quartet_requires_gold_flip_and_complete_views(self):
        rows=[]
        for variant,label in (("aa","是"),("ab","否"),("bb","是"),("ba","否")):
            for tagged in (True,False):
                rows.append(dict(group="dev/f/identity",scene="dev/f",stage="identity",family_kind="edit",
                                 variant=variant,tagged=tagged,answer=label,answer_token_ce=[2.],
                                 correct=not (variant=="ab" and tagged),format_ok=True,finish_reason="newline",
                                 binary_conditional_ce=0.2,binary_pred=label))
        s=report(rows,{})
        self.assertEqual(s["counts"]["all"]["strict"]["correct"],7)
        self.assertEqual(s["whole_groups"]["identity-same-to-different/tagged"]["correct"],1)
        self.assertEqual(s["whole_groups"]["stage-all/identity"]["correct"],0)
        self.assertEqual(s["counts"]["all"]["binary_conditional_argmax"]["correct"],8)
        with self.assertRaises(ValueError):
            report(rows[:-2],{})


if __name__=="__main__":
    unittest.main()

