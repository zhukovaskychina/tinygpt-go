"""Exercise the sealed evaluator on throwaway cases only; never opens the actual final archive."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_sealed_multihop_acceptance as scoring


class AcceptanceContract(unittest.TestCase):
    def test_nested_overlapping_and_mixed_escapes(self):
        names={"甲甲乙","甲乙甲","甲甲乙甲","丙丁戊","辛壬癸","乙戊己"}
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"corpus.jsonl"
            f.write_bytes((r'{"k":"甲甲乙甲，丙\u4e01戊，辛壬\u7678"}'+"\n").encode())
            self.assertEqual(scoring.recheck_reserved(names,[f]), names-{"乙戊己"})
            with patch("shutil.which",return_value=None):
                self.assertEqual(scoring.recheck_reserved(names,[f]), names-{"乙戊己"})

    def test_one_bad_name_breaks_its_role_and_whole_scene(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"raw.jsonl"
            cases={}
            with p.open("w",encoding="utf-8") as fh:
                for view in ("base","rename"):
                    for slot in ("yes","no","unknown","flip","copy","subject","object"):
                        k=f"{view}/{slot}"
                        cases[k]=dict(id=k,slot=slot,group="fixture",style="shared-prefix",view=view,hops=2,
                                      question="测试",answer="甲")
                        ok=k!="rename/subject"
                        row=dict(cases[k],correct=ok,format_ok=True,finish_reason="newline",
                                 answer_token_ce=[0.5],three_class_ce=0.4 if slot in ("yes","no","unknown","flip") else None)
                        fh.write(json.dumps(row,ensure_ascii=False)+"\n")
            result=scoring.grade(p,cases)["depth/2"]
            self.assertEqual(result["group_metrics"]["all14"]["rate"],0)
            self.assertEqual(result["group_metrics"]["all_name_roles_both_views"]["rate"],0)
            self.assertEqual(result["group_metrics"]["subject"]["rate"],0)
            self.assertEqual(result["group_metrics"]["all3_both_views"]["rate"],1)
            self.assertEqual(result["strict_format_and_stop"],1)
            self.assertAlmostEqual(result["conditional_three_label_ce"],0.4)
            with self.assertRaisesRegex(ValueError,"missing"):
                scoring.grade(p,{**cases,"missing":{}})


if __name__=="__main__":
    unittest.main()
