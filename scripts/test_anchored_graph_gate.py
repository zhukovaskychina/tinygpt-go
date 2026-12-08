"""Check each coefficient against native logits and run two complete 144-row CPU Adam updates."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch
import test_train_k_paired_structures as fixture
import train_anchored_graph as study
import torch_gpt as tg
import torch_train as tt
import train_h_scene as h

ROOT=Path(__file__).resolve().parents[1];DATA=ROOT/"data/reasoning-diagnostics/twohop-paired-structure-k-v2"


class AnchoredGraph(unittest.TestCase):
    def test_teacher_native_and_first_coefficients(self):
        # Token-table models make expected logits and supervised positions visible to the independent oracle.
        from array import array
        class Corpus:
            def __init__(self):
                self.ids=array("I",[0,2,3,4,1, 0,2,4,3,1, 0,3,2,1]);self.offsets=[0,5,10,14]
                self.mask=bytearray([0,0,1,1,1, 0,0,1,1,1, 0,0,1,1])
            def length(self,i):return self.offsets[i+1]-self.offsets[i]
        corpus=Corpus();seq=[(corpus,i) for i in range(3)]
        model=torch.nn.Embedding(5,5)
        torch.manual_seed(41);model.weight.data.normal_()
        teacher=torch.nn.Embedding(5,5).requires_grad_(False)
        teacher.weight.zero_();teacher.weight[2,3]=3;teacher.weight[3,1]=2;teacher.weight[4,1]=4
        targets={0:(1,3,"是"),1:(1,4,"否"),2:(1,2,"无法确定")}
        oracle_ce=0;oracle_kl=0;oracle_first=0;kept=0;supervised=0
        for _,i in seq:
            a,b=corpus.offsets[i:i+2];ids=corpus.ids[a:b]
            count=sum(corpus.mask[a+1:b]);supervised+=count
            for j in range(1,len(ids)):
                if not corpus.mask[a+j]:continue
                v=model.weight[ids[j-1]];gold=ids[j];t=teacher.weight[ids[j-1]]
                ce=torch.logsumexp(v,0)-v[gold]
                oracle_ce+=ce/count
                if j==2:oracle_first+=ce
                if int(t.argmax())==gold:
                    kept+=1;pr=(t/2).softmax(0)
                    oracle_kl+=4*(pr*(pr.log()-(v/2).log_softmax(0))).sum()/count
        self.assertTrue(0<kept<supervised)
        for pieces in ([seq],[seq[:1],seq[1:]]):
            ce=anchor=first=0;actual_kept=actual_tokens=0
            for mb in pieces:
                plain,_,_=study.native_anchored_loss(model,None,mb,"cpu",1)
                combined,nk,ns=study.native_anchored_loss(model,teacher,mb,"cpu",1)
                graph=study.graph_loss(torch,fixture.g,model,mb,"cpu",1,targets)
                ce=ce+plain;anchor=anchor+(combined-plain);first=first+(graph-plain)
                actual_kept+=int(nk);actual_tokens+=ns
            self.assertEqual((actual_kept,actual_tokens),(kept,supervised))
            for actual,wanted in ((ce,oracle_ce/144),(anchor,oracle_kl/120),(first,.25*oracle_first/24),
                                  (ce+anchor,(oracle_ce+oracle_kl)/120+(1/144-1/120)*oracle_ce)):
                torch.testing.assert_close(actual,wanted)
                ag=torch.autograd.grad(actual,model.weight,retain_graph=True)[0]
                wg=torch.autograd.grad(wanted,model.weight,retain_graph=True)[0]
                torch.testing.assert_close(ag,wg,rtol=1e-4,atol=1e-7)
            self.assertIsNone(teacher.weight.grad);self.assertFalse(teacher.weight.requires_grad)

    def test_combined_sampler_and_native_adam(self):
        import g_role_trainer as g
        import run_h_scene_gate as hg
        sys.path.insert(0,str(ROOT/"out/single-fact-role-gate-20261202-v2"))
        import chat_arithmetic_replay_plan as chat_module
        class Chat:
            def __init__(self,engine,path,seed,chat):
                self.rows=chat;self.eligible={"history":chat,"correction":chat}
            def draw(self,step,rng):return rng.choices(self.rows,k=8)
        torch.set_num_threads(1)
        k=study.k;graph=k.load_graph(DATA);rows=fixture.lines(DATA/"train.jsonl")
        with TemporaryDirectory() as td:
            d=Path(td);gpath=d/"graph";gpath.mkdir()
            selected=[];registry=[]
            for kind in k.KINDS:
                group=graph[kind][0];local={**group,"representations":{}}
                for rep in k.REPS:
                    local["representations"][rep]=list(range(len(selected),len(selected)+6))
                    selected.extend(rows[i] for i in group["representations"][rep])
                registry.append(local)
            (gpath/"scenes.json").write_text(json.dumps(registry))
            fixture.write(gpath/"train.jsonl",selected)
            persona={"name":"甲","grade":"乙","city":"丙","father":"丁"};pp=d/"persona.json";pp.write_text(json.dumps(persona))
            simple={"messages":[{"role":"user","content":"甲"},{"role":"assistant","content":"乙"}]}
            source=d/"review.jsonl";fixture.write(source,[dict(simple,group="x")]*6)
            replay=d/"replay.jsonl";fixture.write(replay,[dict(simple,capability=cap) for cap in g.CAPS])
            vocab="".join(sorted(set(tt.PREFIX.format(**persona)+"问：答：\n"+"".join(m["content"]
                for row in [*selected,*fixture.lines(fixture.SUP),simple] for m in row["messages"]))))
            cfg={"dim":8,"heads":2,"layers":1,"context":1024,"vocab_size":len(vocab)+2}
            ck=d/"s1024.json";torch.manual_seed(37);tg.write_checkpoint(str(ck),cfg,vocab,tg.GPT(cfg).flat())
            teachers={}
            for key in ("parent","chat","tools"):
                p=d/(key+".json");tg.write_checkpoint(str(p),cfg,vocab,tg.GPT(cfg).flat());teachers[key]=str(p)
            sources=dict.fromkeys(study.QUOTAS,str(source));sources.update(replay=str(replay),supplement=str(fixture.SUP),graph=str(gpath/"train.jsonl"))
            reg={"settings":{},"sources":sources,"source_sha256":{n:k.digest(Path(p)) for n,p in sources.items()},
                 "teachers":teachers,"teacher_sha256":{n:k.digest(Path(p)) for n,p in teachers.items()}}
            out=d/"run";out.mkdir();(out/"inputs.json").write_text(json.dumps(reg))
            a=SimpleNamespace(out=out,a=ROOT,graph=gpath,tool_plan=fixture.TOOL,persona=pp,engine=d,steps=3,gates=[1,2,3],
                save_every=1,log_every=1,seed=42,device="cpu",cpu_threads=1,lr=1e-5,parent=ck,parent_sha=k.digest(ck))
            gates=[]
            def callback(n,p,side):
                gates.append(n)
                return ["fixture-stop"] if n==2 else []
            with patch.object(chat_module,"ChatReplayPlan",Chat):
                record=study.fit(a,reg,[list(range(6))],callback,hg,{})
            self.assertEqual(gates,[1,2]);self.assertEqual(record["status"],"gate-stopped")
            self.assertEqual(record["gate_failures"],["fixture-stop"]);self.assertTrue(record["stopped_at"])
            self.assertNotEqual(record["checkpoint_sha256"],a.parent_sha)
            self.assertEqual(record["source_rows_consumed"],{k:v*2 for k,v in study.QUOTAS.items()})
            self.assertEqual(record["first_token_counts"],dict.fromkeys(k.LABELS,16))
            self.assertEqual(record["old_cap_consumed"],{c:v*2 for c,v in study.CAP_QUOTAS.items()})
            self.assertEqual(record["draw_hashes"]["all"],k.digest(out/"train/ordered-draws.bin"))
            self.assertEqual(record["draw_hashes"]["teachers"],k.digest(out/"train/teachers.bin"))
            self.assertEqual((out/"train/ordered-draws.bin").stat().st_size,2*144*5)
            mask=(out/"train/teachers.bin").read_bytes()
            for j in (0,144):self.assertEqual(mask[j+120:j+144],bytes(24))
            self.assertTrue(all(k.digest(Path(p))==reg["teacher_sha256"][n] for n,p in teachers.items()))
            self.assertTrue(all(v>0 for v in record["teacher_total_tokens"].values()))
            import run_anchored_graph_gate as gate
            expected={**record["draw_hashes"],"teacher_total_tokens":record["teacher_total_tokens"]}
            (d/"sampler144.json").write_text(json.dumps({"gates":{"2":expected}}))
            with patch.object(gate,"HERE",d):
                checked=gate.exposure(a,reg,record,2,{})
                self.assertEqual(checked["graph_first_counts"],record["first_token_counts"])
                bad=bytearray(mask);bad[120]=3
                (out/"train/teachers.bin").write_bytes(bad)
                with self.assertRaisesRegex(ValueError,"teacher IDs"):
                    gate.exposure(a,reg,record,2,{})
            print(json.dumps({k:record[k] for k in ("checkpoint_sha256","draw_hashes","teacher_total_tokens","source_rows_consumed","final_loss")},ensure_ascii=False))


if __name__=="__main__":unittest.main()
