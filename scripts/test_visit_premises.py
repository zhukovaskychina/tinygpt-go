"""Check a full-vocabulary decision gradient, rejected offsets, native two-step equality and Adam resume."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch
import test_visit_triad_course as control
import train_visit_premise_segment as worker
import visit_premise_loss as obj


class Premises(unittest.TestCase):
    def test_only_target_positions_and_all_vocab_ids_receive_four_way_mean(self):
        logits=torch.zeros(4,5,9,requires_grad=True)
        inputs=[((1,2,3),3),((2,4),4),((2,5,8,4),4),((1,2,3,2,3),3)]
        def model(ids):
            self.assertEqual(tuple(ids.shape),(4,5));return logits
        loss=obj.first_ce(torch,model,inputs,"cpu")
        self.assertAlmostEqual(float(loss.detach()),float(torch.log(torch.tensor(9.0))),places=6)
        (.25*loss).backward()
        expected=torch.zeros_like(logits)
        for j,(seq,gold) in enumerate(inputs):
            expected[j,len(seq)-1,:]=.25/36
            expected[j,len(seq)-1,gold]-=.25/4
        torch.testing.assert_close(logits.grad,expected,atol=1e-8,rtol=0)
        with self.assertRaises(ValueError):obj.first_ce(torch,model,inputs[:3],"cpu")

    def test_reject_shifted_supervision(self):
        import torch_train as tt
        import torch_gpt as tg
        text="甲比乙大吗？";q=dict(question=text,answer="是",messages=[dict(role="user",content=text),dict(role="assistant",content="答案：是。")])
        enc=tg.Encoder("甲乙比大小吗？问：答案是不否。\n")
        ids,gold=obj.encode_decision(q,enc,"",tt.encode_row,200,tg.EOS)
        self.assertEqual(list(ids[-3:]),enc.encode("答案："));self.assertEqual(gold,enc.encode("是")[0])
        def shift(q,enc,prefix):
            ids,mask=tt.encode_row(q,enc,prefix)
            mask[0]=True
            return ids,mask
        with self.assertRaises(ValueError):obj.encode_decision(q,enc,"",shift,200,tg.EOS)
        with self.assertRaises(ValueError):obj.encode_decision(q,enc,"",tt.encode_row,3,tg.EOS)

    def test_signed_visit_stream_two_steps_with_resume(self):
        def checked(a,reg,eligible,h,proof,start,end):
            zero=copy.copy(a);zero.premise_weight=0.;zero.premise_course=None
            result=worker.fit(zero,reg,eligible,h,proof,start,end)
            self.assertEqual(result["applied_premises"]["rows"],0)
            self.assertIsNone(result["last_unweighted_premise_first_ce"])
            if a.rename:
                plus=copy.copy(a);plus.premise_weight=.25;plus.out=a.out.parent/"positive-four-premises"
                if not start:
                    plus.out.mkdir();(plus.out/"inputs.json").write_bytes((a.out/"inputs.json").read_bytes())
                previous=None
                if (plus.out/"train/candidate.json").is_file():
                    import run_visit_triad_gate as gate
                    previous=control.serial.sha(plus.out/"train/candidate.json")
                    gate.restart_interrupted(plus,start,control.serial)
                def examples(step):
                    output=[]
                    for i,label in enumerate(("是","否","是","否")):
                        text="甲比乙大。甲比乙大吗？"
                        output.append(dict(aux_row_0based=4*step-4+i,question=text,answer=label,
                                           messages=[dict(role="user",content=text),dict(role="assistant",content="答案："+label+"。")]))
                    return output
                plus.premise_course=SimpleNamespace(updates=[dict(source_forward_row_0based=24*i+12,source_reverse_row_0based=24*i+13) for i in range(2)],rows=examples)
                side=worker.fit(plus,reg,eligible,h,proof,start,end)
                if previous:self.assertEqual(previous,side["checkpoint_sha256"])
                self.assertNotEqual(result["checkpoint_sha256"],side["checkpoint_sha256"])
                for key in ("draw_hashes","logical_draw_hashes","source_rows_consumed","teacher_total_tokens"):
                    self.assertEqual(result[key],side[key])
                if not start:self.assertEqual(result["final_loss"],side["last_native_144_loss"])
                self.assertAlmostEqual(side["final_loss"],side["last_native_144_loss"]+.25*side["last_unweighted_premise_first_ce"],places=5)
                self.assertEqual(side["applied_premises"]["rows"],4*end)
            return result
        with patch.object(control.worker,"fit",checked):
            control.VisitNumerics("test_zero_and_physically_reindexed_equal_tokens").test_zero_and_physically_reindexed_equal_tokens()


if __name__=="__main__":unittest.main()
