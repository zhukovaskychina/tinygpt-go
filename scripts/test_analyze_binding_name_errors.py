import json
from pathlib import Path
import tempfile
import unittest

from analyze_binding_name_errors import analyze, analyze_row, metrics, name_evidence, payload, sha


class NameErrors(unittest.TestCase):
    def row(self, text, correct=False, reason="newline"):
        return {"id":"subject-1","slot":"subject","hops":2,"style":"proper-prefix","answer":"青石山",
                "question":"【抽取】青石山比云河大。青石比山河大。哪一个名字直接比云河大？",
                "raw":text,"correct":correct,"finish_reason":reason,"output_ids":[3,4,5,6] if correct else [9],
                "gold_ids":[3,4,5,6,7,1],"gold_token_ce":[5.,2.,3.,4.,1.,0.],
                "answer_token_start":1,"answer_token_ce":[2.,3.,4.]}

    def test_competing_entity_can_also_be_a_truncated_prefix(self):
        row=self.row("答案：青石。")
        gold,names=name_evidence(row)
        r=analyze_row(row,gold,names)
        self.assertTrue(r["other_entity"] and r["other_entity_shared_prefix"] and r["proper_prefix_of_gold"])
        self.assertEqual(r["category"],"other_evidence_entity")
        self.assertEqual(metrics([r])["by_gold_character_position"]["3"],dict(n=1,mean_gold_ce=4.,entire_prefix_correct=0))
        for text,expected in (("答案：青。","truncated_gold_name"),("青石子","other_shared_prefix"),
                              ("推导：某事；答案：是。","relation_label"),("答案：是。答案：否。","unparsed_or_empty"),
                              ("答案：青石山","right_name_bad_format_or_stop"),("答案：蓝河。","unrelated_payload")):
            x=analyze_row(self.row(text),gold,names)
            self.assertEqual(x["category"],expected)
        self.assertEqual(payload("答案：是。答案：否。")[0],"")
        x=self.row("答案：青石山。",True);self.assertTrue(analyze_row(x,gold,names)["strict"])
        x["finish_reason"]="length"; x["correct"]=False
        self.assertFalse(analyze_row(x,gold,names)["strict"])
        x["answer_token_ce"]=[42,3,4]
        with self.assertRaises(ValueError):
            analyze_row(x,gold,names)

    def test_frozen_hash_and_duplicate_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"raw.jsonl"; s=p.with_name("summary.json")
            p.write_text(json.dumps(self.row("答案：无关。"))+"\n",encoding="utf-8")
            s.write_text(json.dumps({"raw_sha256":"0"*64}))
            with self.assertRaises(ValueError): analyze(p,s)
            s.write_text(json.dumps({"raw_sha256":sha(p)}))
            result = analyze(p,s)
            self.assertEqual(result["buckets"]["all"]["rows"],1)
            self.assertEqual(result["mean_gold_ce_by_character"]["石"],{"n":1,"mean_ce":3.})
            p.write_text(p.read_text()*2)
            s.write_text(json.dumps({"raw_sha256":sha(p)}))
            with self.assertRaises(ValueError): analyze(p,s)


if __name__=="__main__":
    unittest.main()

