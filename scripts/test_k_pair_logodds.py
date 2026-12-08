"""Check K's physical pairs, causal target offsets, signed gradients, and common optimizer trajectories."""
from collections import Counter
from contextlib import nullcontext
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch

import k_pair_logodds as pair
import test_train_k_paired_structures as fixture

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/"data/reasoning-diagnostics/twohop-paired-structure-k-v2"
ENGINE = ROOT/"out/twohop-changing-pair-comparison-20261202-v1/engine"
sys.path.insert(0,str(ENGINE))
import train_k_paired_structures as plain
import torch_gpt as tg
import torch_train as tt
import train_h_scene as h


class Comparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = plain.load_graph(DATA)
        cls.rows = fixture.lines(DATA/"train.jsonl")
        cls.scenes = json.loads((DATA/"scenes.json").read_bytes())
        cls.pairs = pair.training_pairs(DATA/"train.jsonl",cls.scenes)

    def test_source_and_query(self):
        self.assertEqual(len(self.pairs),2048)
        actual=Counter()
        for s in self.scenes:
            changed=self.pairs[s["scene"]]
            self.assertEqual(len(changed),4)
            self.assertEqual(len({i for p in changed for i in (p.before,p.after)}),8)
            for p in changed:
                a,b=self.rows[p.before],self.rows[p.after]
                self.assertEqual(a["question"].split("。")[-1],b["question"].split("。")[-1])
                self.assertNotEqual(a["answer"],b["answer"])
                self.assertEqual((a["world"],b["world"]),("base","cut"))
                actual[s["kind"],s["direction_control"],a["representation"]]+=1
        self.assertEqual(len(actual),8)
        self.assertEqual(set(actual.values()),{1024})
        with self.assertRaisesRegex(ValueError,"train.jsonl"):
            pair.training_pairs(DATA/"open.jsonl",[])
        with TemporaryDirectory() as td:
            tmp=Path(td)
            s=self.scenes[0]
            subset=[dict(r) for r in self.rows[:12]]
            after=self.pairs[s["scene"]][0].after
            subset[after]["messages"]=[dict(m) for m in subset[after]["messages"]]
            subset[after]["messages"][0]["content"] += "另一个问题？"
            fixture.write(tmp/"train.jsonl",subset)
            with self.assertRaisesRegex(ValueError,"identical queries"):
                pair.training_pairs(tmp/"train.jsonl",[s])

    def test_native_logit_gradients_and_reversal(self):
        logits=torch.tensor([[.4,-.4,.8,.1],[.2,.3,-.7,.5]],dtype=torch.float64,requires_grad=True)
        ids0,ids1=torch.tensor([2]),torch.tensor([0])
        loss,d=pair.margins(torch,logits,ids0,ids1,1.)
        self.assertAlmostEqual(d.item(),1.3)
        self.assertTrue(torch.autograd.gradcheck(lambda x:pair.margins(torch,x,ids0,ids1,1.)[0],(logits,)))
        grad=torch.autograd.grad(loss.sum(),logits)[0]
        strength=torch.sigmoid(1.-d).item()
        expected=torch.zeros_like(logits)
        expected[0,0],expected[0,2],expected[1,0],expected[1,2]=strength,-strength,-strength,strength
        torch.testing.assert_close(grad,expected)
        reverse,reverse_d=pair.margins(torch,logits.flip(0),ids1,ids0,1.)
        torch.testing.assert_close(reverse,loss)
        torch.testing.assert_close(reverse_d,d)
        torch.testing.assert_close(torch.autograd.grad(reverse.sum(),logits)[0],grad)
        improved,delta=pair.margins(torch,logits-.1*grad,ids0,ids1,1.)
        self.assertLess(improved.item(),loss.item())
        self.assertGreater(delta.item(),d.item())

    def test_causal_offsets_and_controlled_optimizer(self):
        torch.set_num_threads(1)
        with TemporaryDirectory() as td:
            tmp=Path(td); graph=tmp/"graph"; graph.mkdir()
            picked=[]; scenes=[]
            for kind in plain.KINDS:
                s=self.graph[kind][0]; other={**s,"representations":{}}
                for rep in plain.REPS:
                    other["representations"][rep]=list(range(len(picked),len(picked)+6))
                    picked.extend(self.rows[i] for i in s["representations"][rep])
                scenes.append(other)
            fixture.write(graph/"train.jsonl",picked)
            (graph/"scenes.json").write_text(json.dumps(scenes))
            persona={"name":"甲","grade":"乙","city":"丙","father":"丁"}
            path=tmp/"persona.json";path.write_text(json.dumps(persona))
            simple={"messages":[{"role":"user","content":"甲"},{"role":"assistant","content":"乙"}]}
            review=tmp/"review.jsonl";fixture.write(review,[dict(simple,group="x")]*2)
            replay=tmp/"replay.jsonl";fixture.write(replay,[dict(simple,capability=k) for k in fixture.g.CAPS])
            prefix=tt.PREFIX.format(**persona)
            vocab="".join(sorted(set(prefix+"问：答：\n"+"".join(
                m["content"] for r in [*picked,*fixture.lines(fixture.SUP),simple] for m in r["messages"]))))
            enc=tg.Encoder(vocab);cfg={"dim":8,"heads":2,"layers":1,"context":1024,"vocab_size":len(vocab)+2}
            torch.manual_seed(135);model=tg.GPT(cfg);ck=tmp/"parent.json"
            tg.write_checkpoint(str(ck),cfg,vocab,model.flat())
            c=fixture.g.Corpus(graph/"train.jsonl",enc,prefix,tt.encode_row,1024)
            targets=h.positions(c,[{"rows":s["representations"][rep]} for s in scenes for rep in plain.REPS],enc,tg.EOS)
            idx=list(range(len(picked)));padded,columns,ids=pair.prefixes(torch,c,targets,idx,"cpu",tg.EOS)
            self.assertEqual(set(ids.tolist()),{enc.encode(n)[0] for n in plain.LABELS})
            with torch.no_grad():
                batched=model(padded)[torch.arange(len(idx)),columns]
                for i,row in enumerate(picked):
                    full,mask=tt.encode_row(row,enc,prefix)
                    printed=enc.encode("答案："+row["answer"]+"。\n")+[tg.EOS]
                    self.assertEqual(full[-len(printed):],printed)
                    self.assertEqual(full[columns[i]+1],enc.encode(row["answer"])[0])
                    self.assertTrue(mask[columns[i]+1])
                    self.assertEqual(padded[i,:columns[i]+1].tolist(),full[:columns[i]+1])
                    torch.testing.assert_close(batched[i],model(torch.tensor([full]))[0,columns[i]],rtol=3e-5,atol=3e-6)
            paths=dict.fromkeys(plain.SOURCES,str(review));paths.update(graph=str(graph/"train.jsonl"),
                      replay=str(replay),tool_supplement=str(fixture.SUP))
            reg={"sources":paths,"source_sha256":{k:plain.digest(Path(v)) for k,v in paths.items()},
                 "parent":{"checkpoint_sha256":plain.digest(ck)},"settings":{}}
            def run(tag,weight,through_controller):
                out=tmp/tag
                a=SimpleNamespace(out=out,parent=ck,a=ROOT,graph=graph,tool_plan=fixture.TOOL,persona=path,engine=tmp,
                                  steps=2,gates=[1,2],save_every=1,log_every=1,seed=42,device="cpu",cpu_threads=1,
                                  first_weight=.25,lr=5e-5,chat_plan=False,pair_weight=weight,pair_margin=1.,
                                  h=fixture.H.resolve(),parent_sha=plain.digest(ck),action="train")
                gates=[]
                def report(n,ck,side):
                    gates.append(n)
                    return []
                if through_controller:
                    def score(_a,_h,_gl,_reg,_kl,n,checkpoint,side):
                        return report(n,checkpoint,side)
                    import run_h_scene_gate as original_gate
                    with patch.object(controller,"config",return_value=a), patch.object(controller,"register",return_value=({},reg,{})), patch.object(controller,"evaluate",score), patch.object(original_gate,"exclusive",side_effect=lambda _:nullcontext()):
                        controller.main()
                    result=plain.load(out/"train/run.json")
                    self.assertEqual(gates,[0,1,2])
                else:
                    out.mkdir();(out/"inputs.json").write_text(json.dumps(reg))
                    result=plain.train(a,reg,report,h)
                    self.assertEqual(gates,[1,2])
                self.assertEqual(result["status"],"finished")
                return result,(out/"train/ordered-draws.bin").read_bytes(),fixture.lines(out/"train/scene-draws.jsonl")
            # Execute the published zero/positive dispatch itself, using its unchanged frozen policy.
            import run_k_pair_logodds_gate as controller
            baseline,base_trace,base_scenes=run("baseline",0,False)
            disabled,zero_trace,zero_scenes=run("comparison-zero",0,True)
            enabled,trace,seen=run("comparison-active",.1,True)
            self.assertEqual(base_trace,zero_trace);self.assertEqual(base_trace,trace)
            self.assertEqual(base_scenes,zero_scenes)
            self.assertEqual(baseline["checkpoint_sha256"],disabled["checkpoint_sha256"])
            self.assertEqual(baseline["final_loss"],disabled["final_loss"])
            self.assertNotEqual(enabled["checkpoint_sha256"],disabled["checkpoint_sha256"])
            self.assertEqual(enabled["first_token_counts"],disabled["first_token_counts"])
            for row,base in zip(seen,base_scenes):
                self.assertEqual(row["scenes"],base["scenes"])
                self.assertEqual(len(row["changed_training_pairs"]),8)
                self.assertGreater(row["weighted_pair_loss"],0)
                for p in row["changed_training_pairs"]:
                    self.assertEqual((p["A"],p["B"]),(targets[p["before"]][1],targets[p["after"]][1]))
                    self.assertNotEqual(p["A"],p["B"])
            print(json.dumps({"ordinary":baseline["checkpoint_sha256"],"disabled":disabled["checkpoint_sha256"],
                              "active":enabled["checkpoint_sha256"],"native_loss":baseline["final_loss"],
                              "disabled_loss":disabled["final_loss"],"active_loss":enabled["final_loss"],
                              "draw_sha256":enabled["draw_sha256"],"native_token_ids":{n:enc.encode(n)[0] for n in plain.LABELS},
                              "pairs":sum(len(s["changed_training_pairs"]) for s in seen)},ensure_ascii=False))


if __name__=="__main__":
    unittest.main()
