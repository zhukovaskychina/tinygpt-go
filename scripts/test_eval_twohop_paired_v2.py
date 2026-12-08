"""Check complete directed/rewire cohort accounting without scoring experimental model weights."""
from collections import Counter
import json
from pathlib import Path
import unittest
from eval_twohop_paired_structures_v2 import select,summarize


class Scores(unittest.TestCase):
    def test_exact_crossing_and_single_wrong_answer(self):
        src=Path(__file__).resolve().parents[1]/"data/reasoning-diagnostics/twohop-paired-structure-k-v1/open.jsonl"
        with src.open("rb") as f:original=[json.loads(l) for l in f]
        tags={};counts=Counter();rows=[]
        for r in original:
            kind=r["kind"];sc=r["scene"]
            if sc not in tags:
                j=counts[kind];tags[sc]="fork" if j<16 else "collider" if j<32 else "none"
                counts[kind]+=1
            block=tags[sc]
            rows.append({**r,"direction_control":block!="none","blocker":block,"correct":True,"finish_reason":"newline",
                         "format_ok":True,"three_class_ce":.2,"answer_token_ce":[.25]*len(r["answer"]),
                         "gold_newline_ce":.1,"gold_eos_after_newline_ce":.3})
        self.assertEqual(len(select(rows,0)),1536)
        subset=select(rows,1)
        self.assertEqual(len(subset),72)
        before=summarize(subset)
        self.assertEqual(before["strict_groups"]["all/all12"]["correct"],6)
        failed=next(r for r in subset if r["blocker"]=="collider")
        failed["correct"]=False
        after=summarize(subset)
        self.assertEqual(after["strict_groups"]["direction/all12"]["correct"],3)
        self.assertEqual(after["strict_groups"]["blocker/collider/all12"]["correct"],1)
        self.assertEqual(after["strict_groups"]["blocker/fork/all12"]["correct"],2)
        self.assertEqual(after["strict_groups"]["rewire/all12"]["correct"],2)
        self.assertAlmostEqual(after["by_stratum_and_answer"]["direction"]["无法确定"]["mean_conditional_answer_CE"],.2)
        failed["direction_control"]=False
        with self.assertRaises(ValueError):summarize(subset)


if __name__=="__main__":unittest.main()
