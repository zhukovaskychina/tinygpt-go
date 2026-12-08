"""Run the immutable 144-row study loop in a disposable CPU fixture and compare its zero/active identity arms."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch
import test_small_anchored_graph as frozen
import qk_small_training as extension


class PairedStep(unittest.TestCase):
    def test_zero_reproduces_plain_and_active_changes_only_learning(self):
        study=frozen.train
        orig=study.fit
        def exercise(a,reg,eligible,callback,h,proof):
            cfg,vocab,_=frozen.tg.read_checkpoint(a.parent)
            cfg.update(layers=6,heads=12,dim=12)
            torch.manual_seed(73)
            frozen.tg.write_checkpoint(a.parent,cfg,vocab,frozen.tg.GPT(cfg).flat())
            a.parent_sha=frozen.k.digest(a.parent)
            reg["teacher_sha256"]=dict.fromkeys(reg["teachers"],a.parent_sha)
            with patch.object(study,"fit",orig):
                baseline=orig(a,reg,eligible,callback,h,proof)
                paths={}
                arms={}
                for weight in (0.,.1):
                    path=a.out.parent/("alternate-"+str(weight))
                    path.mkdir()
                    args=SimpleNamespace(**{**vars(a),"out":path})
                    rr=deepcopy(reg)
                    rr["query_name_qk"]={"weight":weight}
                    (path/"inputs.json").write_text(json.dumps(rr),encoding="utf8")
                    alt=extension.fit(args,rr,eligible,callback,h,proof)
                    self.assertEqual(alt["draw_hashes"],baseline["draw_hashes"])
                    self.assertEqual(alt["teacher_total_tokens"],baseline["teacher_total_tokens"])
                    self.assertEqual(alt["source_rows_consumed"],baseline["source_rows_consumed"])
                    for n in ("ordered-draws.bin","scene-draws.jsonl","teachers.bin"):
                        self.assertEqual((path/"train"/n).read_bytes(),(a.out/"train"/n).read_bytes())
                    paths[weight]=path
                    arms[weight]=alt
            self.assertEqual(arms[0.]["checkpoint_sha256"],baseline["checkpoint_sha256"])
            self.assertEqual(arms[0.]["final_loss"],baseline["final_loss"])
            self.assertNotEqual(arms[.1]["checkpoint_sha256"],baseline["checkpoint_sha256"])
            tele=json.loads((paths[.1]/"qk-exposure/step-2.json").read_bytes())
            self.assertEqual((tele["supervised_rows"],tele["supervised_anchors"],tele["missing"],tele["invalid_query"]),(48,96,0,0))
            self.assertGreater(tele["sum_row_mean_nll"],0)
            print(json.dumps(dict(fixture="disposable 6-layer 12-head float32 CPU, two native 144-row updates",
                    baseline=baseline["checkpoint_sha256"],zero=arms[0.]["checkpoint_sha256"],active=arms[.1]["checkpoint_sha256"],
                    baseline_final_loss=baseline["final_loss"],zero_final_loss=arms[0.]["final_loss"],
                    active_final_loss=arms[.1]["final_loss"],ordered_draws=baseline["draw_hashes"],active_anchor_count=96)))
            return baseline
        # The frozen fixture owns its temporary file/source schema and all original trace checks.
        with patch.object(study,"fit",exercise):
            frozen.SmallCourse("test_released_two_updates_then_trace_gate").test_released_two_updates_then_trace_gate()


if __name__=="__main__":
    unittest.main(verbosity=2)
