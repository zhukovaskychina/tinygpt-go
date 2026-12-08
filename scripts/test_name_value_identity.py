import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

import torch
import torch.nn.functional as F

import name_attention_objective as qk
import name_value_identity as vi
import train_binding_course as course
from test_name_attention_objective import FULL,ORD,COPY,PARTNER,LABEL,UNKNOWN

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import torch_gpt as tg
import torch_train as tt


class ValueIdentityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)
        cls.persona=dict(name="小青",city="白沙",grade="三",father="林青")
        cls.prefix=tt.PREFIX.format(**cls.persona)
        cls.vocab="".join(sorted(set(cls.prefix+"问：答。：\n"+"".join(
            r["question"]+r["messages"][1]["content"] for r in (FULL,ORD,COPY,PARTNER,LABEL,UNKNOWN)))))
        cls.enc=tg.Encoder(cls.vocab)
        cls.cfg=dict(dim=12,layers=3,heads=3,context=128,vocab_size=cls.enc.size())

    def test_manual_full_width_readout_and_repeated_mention_ce(self):
        torch.manual_seed(14)
        model=tg.GPT(self.cfg).double()
        model.final_gamma.data.uniform_(.7,1.4)
        model.final_beta.data.uniform_(-.4,.3)
        model.head=torch.nn.Linear(12,self.enc.size(),bias=True).double()
        block=model.blocks[1]
        vs=torch.randn(2,11,12,dtype=torch.float64,requires_grad=True)
        # Two tokens with two mentions in row 0; one token and one mention in row 1.
        data=[SimpleNamespace(offsets=[0],ids=v) for v in ([0,2,3,9,2,3,8,7,5,2,3],[0,3,4,2,8,7,5,4])]
        samples=[(s,0) for s in data]
        targets=[(0,(8,2,[1,2,4,5],[1,4])),(1,(6,1,[1,2,3],[2]))]
        actual=vi.identity_loss(torch,model,block,1,vs,samples,targets)
        manual=0
        for row,pos,gold,frac in [(0,1,2,.25),(0,4,2,.25),(0,2,3,.25),(0,5,3,.25),(1,2,4,1)]:
            hidden=torch.zeros(12,dtype=torch.float64)
            hidden[4:8]=vs[row,pos,4:8].detach()
            output=block.out(hidden)
            std=torch.sqrt(((output-output.mean())**2).mean()+tg.LN_EPS)
            norm=(output-output.mean())/std*model.final_gamma+model.final_beta
            manual-=frac*model.head(norm).log_softmax(0)[gold]
        self.assertAlmostEqual(actual.item(),manual.item(),places=11)
        actual.backward()
        expected=torch.zeros_like(vs,dtype=torch.bool)
        for r,p in [(0,1),(0,2),(0,4),(0,5),(1,2)]:
            expected[r,p,4:8]=True
        self.assertEqual(vs.grad[~expected].count_nonzero().item(),0)
        self.assertEqual(vs.grad[expected].count_nonzero().item(),expected.sum().item())
        self.assertGreater(block.out.weight.grad[:,4:8].norm().item(),0)
        self.assertEqual(block.out.weight.grad[:,:4].count_nonzero().item()+block.out.weight.grad[:,8:].count_nonzero().item(),0)
        for param in (model.final_gamma,model.final_beta,model.head.weight,model.head.bias):
            self.assertGreater(param.grad.norm().item(),0)
        data[0].ids[4]=8
        with self.assertRaisesRegex(ValueError,"source token differs"):
            vi.identity_loss(torch,model,block,1,vs,samples,targets)

    def test_bfloat16_projection_keeps_float32_softmax_path(self):
        torch.manual_seed(8)
        model=tg.GPT(self.cfg)
        block=model.blocks[1]
        v=torch.randn(7,4).to(torch.bfloat16).requires_grad_()
        expected=vi.value_logits(model,block,0,v.float())
        with torch.autocast("cpu",dtype=torch.bfloat16):
            result=vi.value_logits(model,block,0,v)
            loss=F.cross_entropy(result,torch.arange(7))
        self.assertEqual(result.dtype,torch.float32)
        torch.testing.assert_close(result,expected,rtol=0,atol=0)
        loss.backward()
        self.assertTrue(torch.isfinite(v.grad).all())
        block.out.bias=torch.nn.Parameter(torch.zeros(12))
        with self.assertRaisesRegex(ValueError,"shared output-projection bias"):
            vi.value_logits(model,block,0,v)

    def test_independent_terms_replay_exclusion_and_zero_training_equivalence(self):
        torch.manual_seed(9)
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/"p").write_text(json.dumps(self.persona),encoding="utf8")
            data=d/"n"; replay=d/"r"
            data.write_text("".join(json.dumps(dict(r,group=str(i//2)))+"\n" for i,r in enumerate((FULL,ORD,COPY,PARTNER,LABEL,UNKNOWN))),encoding="utf8")
            replay.write_text("".join(json.dumps(dict(COPY,capability=c))+"\n" for c in course.CAPS),encoding="utf8")
            model=tg.GPT(self.cfg)
            tg.write_checkpoint(str(d/"init"),self.cfg,self.vocab,model.flat())
            aux=vi.Objective(.3,.7,1,1,1)
            new=aux.corpus(data,self.enc,self.prefix,tt.encode_row,128)
            old=course.Corpus(replay,self.enc,self.prefix,tt.encode_row,128,replay=True)
            aux.prepare(model,[new])
            items=[(new,i) for i in range(6)]+[(old,0)]
            def calculate(wq,wv,wl):
                obj=vi.Objective(wq,wv,wl,1,1)
                result=obj.loss_sum(torch,model,items,"cpu",tg.EOS)
                return result,obj.statistics()
            lm=course.loss_sum(torch,model,items,"cpu",tg.EOS)
            val,sv=calculate(0.,1.,0)
            att,_=calculate(1.,0.,0)
            total,st=calculate(.3,.7,1)
            torch.testing.assert_close(total,lm+.3*att+.7*val)
            self.assertEqual(st["alignment_rows_consumed"],4)
            self.assertEqual(sv["value_rows_consumed"],4)
            self.assertEqual(sv["value_characters_consumed"],8)
            self.assertEqual(sv["value_character_mentions_consumed"],10)
            val.backward()
            b=model.blocks[1]
            self.assertGreater(b.v.weight.grad[4:8].norm().item(),0)
            self.assertEqual(b.v.weight.grad[:4].count_nonzero()+b.v.weight.grad[8:].count_nonzero(),0)
            self.assertEqual(b.q.weight.grad.count_nonzero()+b.k.weight.grad.count_nonzero(),0)
            self.assertGreater(model.head.weight.grad.norm().item(),0)
            replay_only=vi.Objective(0.,1.,0,1,1).loss_sum(torch,model,[(old,0)],"cpu",tg.EOS)
            self.assertTrue(replay_only.requires_grad and replay_only.item()==0)
            results={}
            for tag,script,flags in [
                ("standard","train_binding_course.py",[]),("zero","train_name_value.py",[]),
                ("qk","train_name_attention.py",["--attention-align-weight",".3","--attention-align-head","1"]),
                ("qk-v0","train_name_value.py",["--attention-align-weight",".3","--attention-align-head","1"]),
                ("on","train_name_value.py",["--value-identity-weight",".7","--attention-align-weight",".3","--attention-align-head","1"])]:
                dest=d/tag
                cmd=[sys.executable,"-X","utf8",str(ROOT/"scripts"/script),"--init",str(d/"init"),
                     "--new",str(data),"--replay",str(replay),"--persona",str(d/"p"),"--out-dir",str(dest),
                     "--steps","1","--batch","30","--device","cpu","--cpu-threads","1","--token-budget","160",*flags]
                run=subprocess.run(cmd,capture_output=True,encoding="utf8",env={**os.environ,"PYTHONUTF8":"1"})
                self.assertEqual(run.returncode,0,run.stderr)
                results[tag]=(dest/"candidate.json").read_bytes()
            self.assertEqual(results["standard"],results["zero"])
            self.assertEqual(results["qk"],results["qk-v0"])
            self.assertNotEqual(results["qk"],results["on"])
            c,_,flat=tg.read_checkpoint(d/"on"/"candidate.json")
            clone=tg.GPT(c);clone.load_flat(flat)
            self.assertEqual(set(clone.state_dict()),set(model.state_dict()))
            self.assertTrue(torch.isfinite(clone(torch.tensor([[0,2,3]]))).all())


if __name__=="__main__":
    unittest.main()
