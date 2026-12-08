from collections import Counter
from pathlib import Path
import sys
import unittest

import twohop_tool_slot_plan as policy


ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data/multihop-six-replay/tool-supplement-v1/supplement.jsonl"
sys.path.insert(0,str(ROOT/"out/twohop-whole-scene-h-20261202-v2/engine/g-role-v2"))
from g_role_trainer import SupplementSampler


class ToolRepairTest(unittest.TestCase):
    def test_same_first_114_and_true_family_metadata(self):
        original=SupplementSampler(DATA,42)
        p=policy.ToolSlotPlan(DATA,42)
        first=[(object(),i) for i in range(114)]
        source=object()
        changed=Counter()
        for step in range(1,65):
            base=original.draw()
            old=[*first,*[(source,i) for _,i in base]]
            new,bonus=p.apply_to_batch(step,old,base,source)
            self.assertEqual(new[:114],old[:114])
            self.assertEqual(len(set(i for _,i in bonus)),6)
            for (b,i),(key,j) in zip(base,bonus):
                row=p.rows[j]
                self.assertEqual(key,(row["tool_family"],row["tool_cell"]))
                if i!=j:
                    self.assertIn(p.rows[i]["task"],policy.DONORS)
                    changed[row["task"]]+=1
        self.assertEqual(changed,{"three-math":20,"temp-hotter-weather":19})

    def test_requires_sequential_steps_and_native_source(self):
        p=policy.ToolSlotPlan(DATA,42)
        original=SupplementSampler(DATA,42)
        with self.assertRaisesRegex(ValueError,"sequential"):
            p.draw(2,original.draw())
        with self.assertRaisesRegex(ValueError,"identity"):
            policy.ToolSlotPlan(Path(__file__),42)

    def test_wrapper_reports_committed_draws_only(self):
        a,b=policy.ToolSampler(DATA,42),policy.ToolSampler(DATA,42)
        for _ in range(12):
            selected=a.draw()
            self.assertEqual(selected,b.draw())
            a.tally.update(key for key,_ in selected)
        self.assertEqual(sum(a.statistics()["supplement_rows_consumed_by_cell"].values()),72)
        self.assertEqual(sum(b.statistics()["supplement_rows_consumed_by_cell"].values()),0)


if __name__=="__main__":
    unittest.main()
