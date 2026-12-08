from collections import Counter,defaultdict
from copy import deepcopy
import json
from pathlib import Path
import unittest

from eval_open_rewire import report
from prepare_open_rewire import COHORTS,COUNTS,parse,verify


DATA=Path(__file__).resolve().parents[1]/"data/reasoning-diagnostics/open-degree-rewire-v1"


class OpenRewireTests(unittest.TestCase):
    def test_saved_cases_and_oracle_groups(self):
        scenes=defaultdict(list);aliases={v:set() for v in COHORTS}
        with (DATA/"cases.jsonl").open("rb") as f:
            for r in map(json.loads,f):scenes[r["group"]].append(r)
        self.assertEqual(Counter(rows[0]["hops"] for rows in scenes.values()),COUNTS)
        for rows in scenes.values():
            verify(rows)
            for v in COHORTS:
                example=next(r for r in rows if r["view"]==v)
                ns={n for e in parse(example["question"])[0] for n in e}
                self.assertFalse(aliases[v]&ns);aliases[v].update(ns)
            for pred in (None,"是"):
                fake=[dict(r,pred=pred or r["answer"],correct=pred is None or pred==r["answer"],
                    finish_reason="eos",format_ok=True,three_class_ce=0,answer_token_ce=[0],
                    gold_eos_after_newline_ce=0,three_class_pred=pred or r["answer"]) for r in rows]
                score=report(fake)
                self.assertEqual(score["rows"]["all"]["strict"]["correct"],24 if pred is None else 8)
                self.assertEqual(score["strict_groups"][f"h{rows[0]['hops']}/all24-both-cohorts"]["correct"],int(pred is None))
        self.assertFalse(aliases[COHORTS[0]]&aliases[COHORTS[1]])

    def test_duplicate_world_and_wrong_gold_rejected(self):
        with (DATA/"cases.jsonl").open("rb") as f:rows=[json.loads(next(f)) for _ in range(24)]
        altered=deepcopy(rows);altered[6]["question"]=altered[0]["question"]
        with self.assertRaises(ValueError):verify(altered)
        altered=deepcopy(rows);altered[0]["answer"]="无法确定"
        with self.assertRaises(ValueError):verify(altered)


if __name__=="__main__":unittest.main()
