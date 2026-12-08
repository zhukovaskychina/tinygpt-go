"""CPU tests on synthetic transitions only; the final acceptance pack is never used."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace

import torch

import name_attention_objective as aux
import train_binding_course as course

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import torch_gpt as tg
import torch_train as tt


def task(q,ans,kind="larger",name="binding",**extra):
    return {"question":q,"answer":ans,"task":name,"kind":kind,"split":"train",
            "messages":[{"role":"user","content":q},{"role":"assistant","content":f"答案：{ans}。"}],**extra}


FULL=task("【抽取】林青比林青石大。林青比白沙小。第一条比较中，谁更大？","林青")
ORD=task("名单：林青石、白沙、林青、蓝兰。请写出第三个名字。","林青","ordinal")
COPY=task("【抽取】请照抄这个名字：白沙。","白沙","copy")
PARTNER=task("只看直接比较。没有唯一答案就答无法确定。林青比林青石大。白沙比林青石小。谁比林青石大？",
             "林青","base","direct-partner",anchor="林青石",direction="larger",state="unique")
LABEL=task("林青比白沙大。白沙比林青小吗？","是","yes","comparison")
UNKNOWN=task("未知","无法确定","base","direct-partner",state="ambiguous")


class AlignmentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)
        cls.persona={"name":"林青","city":"白沙","grade":"三","father":"林青石"}
        cls.prefix=tt.PREFIX.format(**cls.persona)
        cls.vocab="".join(sorted(set(cls.prefix+"问：答：。好\n"+"".join(
            r["question"]+r["messages"][1]["content"] for r in (FULL,ORD,COPY,PARTNER,LABEL,UNKNOWN)))))
        cls.enc=tg.Encoder(cls.vocab)

    def test_exact_sources_and_teacher_shift(self):
        for row,n_gold in [(FULL,2),(ORD,1),(COPY,1),(PARTNER,1)]:
            ids,mask=tt.encode_row(row,self.enc,self.prefix)
            first,width,keys,starts=aux.alignment(row,self.enc,self.prefix,ids,mask)
            self.assertEqual(len(starts),n_gold)
            self.assertEqual(ids[first],self.enc.ids["："])
            self.assertEqual(self.enc.decode(ids[first+1:first+1+width]),row["answer"])
            self.assertTrue(all(self.enc.decode(ids[x:x+width])==row["answer"] for x in starts))
            self.assertGreaterEqual(min(keys),len(self.prefix)+3)
            self.assertLess(max(keys),first)
            self.assertTrue(all(x+j in keys for x in starts for j in range(width)))
            if row is FULL:
                q0=1+len(self.prefix+"问：")
                nested=q0+row["question"].index("林青石")
                self.assertNotIn(nested,starts)
                self.assertIn(nested,keys)
            if row is PARTNER:
                q0=1+len(self.prefix+"问：")
                self.assertLess(max(keys),q0+row["question"].index("谁比"))
        for row in (LABEL,UNKNOWN,dict(COPY,split="holdout"),dict(COPY,task="other")):
            self.assertIsNone(aux.evidence(row))
        with self.assertRaises(ValueError):
            aux.evidence(task(FULL["question"],"林青石"))

    def test_marginal_softmax_masks_and_gradients(self):
        torch.manual_seed(4)
        q=torch.randn(2,14,8,dtype=torch.float64,requires_grad=True)
        k=torch.randn(2,14,8,dtype=torch.float64,requires_grad=True)
        block=SimpleNamespace(width=4,scale=0.5)
        entries=[(0,(9,2,[2,3,4,5,6,7],[2,6]))]
        got=aux.marginal_loss(torch,{"q":q,"k":k},block,1,entries)
        manual=[]
        for j in range(2):
            probs=(k[0,2:8,4:]@q[0,9+j,4:]*0.5).softmax(0)
            manual.append(-torch.log(probs[j]+probs[4+j]))
        self.assertLess(abs(got.item()-torch.stack(manual).mean().item()),1e-12)
        got.backward()
        self.assertTrue(torch.isfinite(q.grad).all() and torch.isfinite(k.grad).all())
        self.assertGreater(k.grad[0,2:8,4:].norm().item(),0)
        self.assertEqual(k.grad[:,:,:4].count_nonzero().item(),0)
        self.assertEqual(k.grad[0,[0,1,8,9,10,11,12,13]].count_nonzero().item(),0)
        self.assertEqual(q.grad[1].count_nonzero().item(),0)

    def test_standard_and_zero_match_enabled_updates_only_ordinary_parameters(self):
        with tempfile.TemporaryDirectory() as temp:
            t=Path(temp)
            person=t/"persona.json"
            person.write_text(json.dumps(self.persona),encoding="utf-8")
            new=t/"new.jsonl"; replay=t/"replay.jsonl"
            records=[FULL,ORD,COPY,PARTNER,LABEL,UNKNOWN]
            new.write_text("".join(json.dumps(dict(r,group="s"+str(j//2)),ensure_ascii=False)+"\n"
                                   for j,r in enumerate(records)),encoding="utf-8")
            # Every replay row even looks like a supported copy row. It must be excluded.
            replay.write_text("".join(json.dumps(dict(COPY,capability=c),ensure_ascii=False)+"\n" for c in course.CAPS),encoding="utf-8")
            torch.manual_seed(8)
            cfg={"dim":12,"layers":3,"heads":3,"context":128,"vocab_size":self.enc.size()}
            init=t/"init.json"
            model=tg.GPT(cfg)
            tg.write_checkpoint(str(init),cfg,self.vocab,model.flat())
            obj=aux.Objective(.35,-2,1)
            data=obj.corpus(new,self.enc,self.prefix,tt.encode_row,128)
            old=course.Corpus(replay,self.enc,self.prefix,tt.encode_row,128,replay=True)
            obj.prepare(model,[data])
            samples=[(data,i) for i in range(6)]+[(old,0),(old,1)]
            base=course.loss_sum(torch,model,samples,"cpu",tg.EOS)
            total=obj.loss_sum(torch,model,samples,"cpu",tg.EOS)
            self.assertGreater(total.item(),base.item())
            (total-base).backward()
            self.assertTrue(all(p.grad is None or torch.isfinite(p.grad).all() for p in model.parameters()))
            grad=model.blocks[1].q.weight.grad
            self.assertGreater(grad[4:8].norm().item(),1e-7)
            self.assertGreater(model.blocks[0].k.weight.grad.norm().item(),1e-7)
            self.assertEqual(grad[:4].count_nonzero().item()+grad[8:].count_nonzero().item(),0)
            self.assertEqual(model.head.weight.grad.count_nonzero().item(),0)
            self.assertEqual(obj.statistics()["alignment_rows_consumed"],4)
            self.assertEqual(obj.statistics()["alignment_characters_consumed"],8)
            self.assertTrue(math.isclose(obj.statistics()["lm_mean_ce_per_all_rows"],base.item()/len(samples),abs_tol=1e-7))
            params=set(model.state_dict())
            outputs={}
            for name,script,flags in [
                ("plain","train_binding_course.py",[]),("zero","train_name_attention.py",[]),
                ("enabled","train_name_attention.py",["--attention-align-weight","0.35","--attention-align-head","1"])]:
                dest=t/name
                cmd=[sys.executable,"-X","utf8",str(ROOT/"scripts"/script),"--init",str(init),
                     "--persona",str(person),"--new",str(new),"--replay",str(replay),"--out-dir",str(dest),
                     "--steps","1","--batch","30","--device","cpu","--cpu-threads","1",
                     "--token-budget","180","--log-every","1","--save-every","1",*flags]
                run=subprocess.run(cmd,capture_output=True,encoding="utf-8",env={**os.environ,"PYTHONUTF8":"1"})
                self.assertEqual(run.returncode,0,run.stderr)
                meta=json.loads((dest/"candidate.json.meta.json").read_text(encoding="utf-8"))
                self.assertEqual(meta["new_rows_consumed"],[18]);self.assertFalse(meta["deployment"])
                out=dest/"candidate.json"
                outputs[name]=(out.read_bytes(),meta)
                c,v,flat=tg.read_checkpoint(str(out))
                loaded=tg.GPT(c);loaded.load_flat(flat)
                self.assertEqual(set(loaded.state_dict()),params)
                self.assertTrue(torch.isfinite(loaded(torch.tensor([[0,2,3]]))).all())
            self.assertEqual(outputs["plain"][0],outputs["zero"][0])
            self.assertEqual(outputs["plain"][1]["final_loss"],outputs["zero"][1]["final_loss"])
            self.assertEqual(outputs["zero"][1]["attention_alignment_weight"],0)
            self.assertNotEqual(outputs["enabled"][0],outputs["zero"][0])
            self.assertGreater(outputs["enabled"][1]["alignment_rows_consumed"],0)
            self.assertLessEqual(outputs["enabled"][1]["alignment_rows_consumed"],18)


if __name__=="__main__":
    unittest.main()
