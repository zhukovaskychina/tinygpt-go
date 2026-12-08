"""Verify H sampling, native CE and a real CPU Adam update with locally reduced fixtures."""
import array
import json
from pathlib import Path
import random
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import train_h_scene as h
from bridge_degree_six import WholeSceneSampler

ROOT = Path(__file__).resolve().parents[1]
G = ROOT/"out/single-fact-role-gate-20261202-v2"
DEGREE = ROOT/"out/bridge-degree-six-sampler-20261202-v1"
SOURCE = ROOT/"data/reasoning-diagnostics/entity-bridge-course-v2/train-broken.jsonl"
sys.path.insert(0,str(G))
import g_role_trainer as g


class Tests(unittest.TestCase):
    def test_complete_passes(self):
        for scope, count in (("tiny_fit",16),("all",512)):
            for dose in (24,36):
                self.assertEqual(sum(h.REVIEW_QUOTAS[dose])+dose,66)
                stream = h.SceneStream(WholeSceneSampler(DEGREE,SOURCE,42,scope))
                seen = []
                for _ in range(2*count):
                    nxt = stream.take(dose//6)
                    names = [s["scene"] for s in nxt]
                    self.assertEqual(len(set(names)),dose//6)
                    seen.extend(names)
                for i in range(0,len(seen),count):
                    self.assertEqual(len(set(seen[i:i+count])),count)

    def test_full_vocab_loss_and_gradient(self):
        import torch
        corpus = SimpleNamespace(ids=array.array("I",[0,2,3,1]*6),mask=bytearray([0,0,1,1]*6),
                                 offsets=[4*i for i in range(7)],length=lambda _:4)
        mb = [(corpus,i) for i in range(6)]
        alignment = {i:(1,3,"是") for i in range(6)}
        logits = torch.zeros((6,3,11),requires_grad=True)
        def loss(weight):
            return h.objective(torch,g,lambda _:logits,mb,"cpu",1,corpus,alignment,6,weight)
        ordinary = g.loss_sum(torch,lambda _:logits,mb,"cpu",1)/120
        plain = loss(0)
        self.assertTrue(torch.equal(plain,ordinary))
        extra = loss(.75)-plain
        self.assertAlmostEqual(float(extra.detach()),.75*float(torch.log(torch.tensor(11.))),places=6)
        grad, = torch.autograd.grad(extra,logits)
        for i in range(6):
            self.assertAlmostEqual(float(grad[i,1,0]),.75/(6*11),places=7)
            self.assertAlmostEqual(float(grad[i,1,3]),-.75*(1-1/11)/6,places=7)
        self.assertEqual(torch.count_nonzero(grad[:,[0,2]]),0)
        for dose in (24,36):
            self.assertEqual({v["auxiliary_sum"] for v in h.coefficients(dose,.75).values()},{.25})

    def test_real_training_loop_small_cpu(self):
        import torch
        sys.path.insert(0,str(ROOT/"tools"))
        import torch_gpt as tg
        import torch_train as tt
        with (DEGREE/"tiny-fit/degree-control-fit.jsonl").open(encoding="utf8") as f:
            records = list(map(json.loads,f))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def dump(path, rows):
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf8")
            role = {"messages":[{"role":"user","content":"甲"},{"role":"assistant","content":"乙"}]}
            review = root/"review.jsonl"
            dump(review,[role,role])
            source = root/"broken.jsonl"
            dump(source,records)
            dump(root/"replay/public-info-proof-v2.jsonl",[dict(role,capability=cap) for cap in g.CAPS])
            dump(root/"supplement.jsonl",[dict(role,capability="tools",tool_family=cap,tool_cell=cap) for cap in g.TOOL_FAMILIES])
            persona = {"name":"甲","grade":"乙","city":"丙","father":"丁"}
            (root/"persona.json").write_text(json.dumps(persona))
            vocab = "".join(sorted(set("问：答：甲乙\n"+tt.PREFIX.format(**persona)+
                                       "".join(m["content"] for r in records for m in r["messages"]))))
            cfg = {"dim":8,"heads":2,"layers":1,"context":512,"vocab_size":len(vocab)+2}
            model = root/"init.json"
            torch.manual_seed(826)
            tg.write_checkpoint(str(model),cfg,vocab,tg.GPT(cfg).flat())
            reg = {"parent":{"checkpoint_sha256":h.digest(model)},"source_paths":[str(review)]*12+[str(source)]}
            # Only the storage of the selected real 96 rows is compressed for this fixture.
            def fixture_sampler(degree, p, seed, scope):
                self.assertEqual(p,source)
                sampler = WholeSceneSampler(DEGREE,SOURCE,seed,scope)
                index = {r["id"]:i for i,r in enumerate(records)}
                sampler.scenes = [{**s,"rows":[index[f"{s['scene']}/{v}/{f}"] for v in ("base","counter","sham")
                                                for f in ("probe_forward","probe_reverse")]} for s in sampler.scenes]
                return sampler
            def run(name,weight):
                output = root/name
                output.mkdir()
                (output/"inputs.json").write_text(json.dumps(reg))
                args = SimpleNamespace(out=output,parent=model,persona=root/"persona.json",a=root,c=root,engine=root,
                      degree=DEGREE,device="cpu",cpu_threads=1,steps=2,gates=[1,2],log_every=1,save_every=1,lr=.0001,
                      scene_scope="tiny_fit",scene_rows=36,seed=42,first_weight=weight,chat_plan=False)
                # Native modules are already loaded from ROOT/tools above.
                with patch.object(h,"WholeSceneSampler",fixture_sampler):
                    record = h.train(args,reg,lambda *_:[])
                return record,(output/"train/ordered-draws.bin").read_bytes()
            def original(torch, g, model, batch, device, eos, *unused):
                return g.loss_sum(torch,model,batch,device,eos)/120
            with patch.object(h,"objective",original):
                reference,draws = run("standard",0)
            disabled,other = run("disabled",0)
            enabled,active = run("enabled",.5)
            self.assertEqual(draws,other)
            self.assertEqual(draws,active)
            self.assertEqual(reference["checkpoint_sha256"],disabled["checkpoint_sha256"])
            self.assertEqual(reference["final_loss"],disabled["final_loss"])
            self.assertNotEqual(disabled["checkpoint_sha256"],enabled["checkpoint_sha256"])
            self.assertEqual(enabled["first_token_counts"],dict.fromkeys(h.LABELS,24))
            self.assertEqual(enabled["source_rows_consumed"]["broken"],72)
            self.assertEqual(enabled["total_replay_rows_consumed"],108)
            self.assertEqual(enabled["status"],"finished")
            self.assertTrue(enabled["finished_at"])


if __name__ == "__main__":
    unittest.main()
