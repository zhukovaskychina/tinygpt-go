"""Two-update worker fixture with byte-exact no-loss control and checkpoint recovery."""
import copy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch
import visit_name_boundary_loss as boundary
import test_visit_triad_course as control
import train_visit_premise_segment as worker


class NameEnds(unittest.TestCase):
    def test_segmented_worker(self):
        def four(step):
            names=("是否","是否是","否否","否否")
            roles=("focus-period","focus-suffix","partner-period","partner-period")
            q="是比否大吗？"
            return [dict(id=str(i),source_idx=4*step-4+i,answer=name,question=q,decision_role=role,
                         messages=[{"role":"user","content":q},{"role":"assistant","content":"答案："+name+"。"}])
                    for i,(name,role) in enumerate(zip(names,roles))]
        course=SimpleNamespace(rows=four,ids=lambda step:tuple(range(4*step-4,4*step)))
        def compared(a,reg,eligible,h,proof,start,end):
            zero=copy.copy(a);zero.premise_weight=0.;zero.premise_course=course
            result=worker.fit(zero,reg,eligible,h,proof,start,end)
            self.assertEqual(result["applied_premises"]["rows"],0)
            self.assertIsNone(result["last_unweighted_premise_first_ce"])
            if not a.rename:
                return result
            plus=copy.copy(a);plus.premise_weight=.25;plus.premise_course=course
            plus.out=a.out.parent/"positive-name-ends"
            if not start:
                plus.out.mkdir()
                (plus.out/"inputs.json").write_bytes((a.out/"inputs.json").read_bytes())
            previous=None
            if (plus.out/"train/candidate.json").is_file():
                import run_visit_triad_gate as gate
                previous=control.serial.sha(plus.out/"train/candidate.json")
                gate.restart_interrupted(plus,start,control.serial)
            pos=worker.fit(plus,reg,eligible,h,proof,start,end)
            self.assertNotEqual(pos["checkpoint_sha256"],result["checkpoint_sha256"])
            if previous:
                self.assertEqual(previous,pos["checkpoint_sha256"])
            for key in ("draw_hashes","logical_draw_hashes","source_rows_consumed","teacher_total_tokens"):
                self.assertEqual(pos[key],result[key])
            if not start:
                self.assertEqual(pos["last_native_144_loss"],result["final_loss"])
            self.assertEqual(pos["applied_premises"]["rows"],4*end)
            self.assertAlmostEqual(pos["last_native_144_loss"]+.25*pos["last_unweighted_premise_first_ce"],pos["final_loss"],places=5)
            return result
        with patch.object(worker,"premises",boundary),patch.object(control.worker,"fit",compared):
            control.VisitNumerics("test_zero_and_physically_reindexed_equal_tokens").test_zero_and_physically_reindexed_equal_tokens()

    def test_target_positions(self):
        scores=torch.arange(4*6*11,dtype=torch.float32).view(4,6,11).requires_grad_()
        batch=[((3,4),2),((1,3,4,2),1),((1,3,4,3,5,6),4),((4,4,1),4)]
        (.25*boundary.chosen_losses(torch,lambda _:scores,batch,"cpu").mean()).backward()
        reference=torch.zeros_like(scores)
        for i,(prompt,gold) in enumerate(batch):
            idx=len(prompt)-1
            reference[i,idx]=scores[i,idx].detach().softmax(-1)*(.25/4)
            reference[i,idx,gold]-=.25/4
        torch.testing.assert_close(reference,scores.grad,rtol=1e-6,atol=1e-8)


if __name__=="__main__":
    unittest.main()
