"""Exercise K's real graph schema, fixed quotas, native CE and checkpoint termination on CPU."""
from collections import Counter
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import train_k_paired_structures as k

ROOT=Path(__file__).resolve().parents[1]
H=ROOT/"out/twohop-whole-scene-h-20261202-v2/engine"
GRAPH=Path(os.getenv("TINYGPT_K_GRAPH_FIXTURE",ROOT/"data/reasoning-diagnostics/twohop-paired-structure-k-v1"))
TOOL=ROOT/"out/twohop-tool-six-repair-20261202-v1"
SUP=ROOT/"data/multihop-six-replay/tool-supplement-v1/supplement.jsonl"
for v in (ROOT/"tools",H,H/"g-role-v2"):sys.path.insert(0,str(v))
import g_role_trainer as g


def lines(path):
    with path.open("rb") as fp:return [json.loads(r) for r in fp]


def write(path,rows):
    path.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf8")


class K(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry=k.load_graph(GRAPH);cls.allrows=lines(GRAPH/"train.jsonl")

    def test_epoch_kinds_and_quotas(self):
        self.assertEqual({n:len(rs) for n,rs in self.registry.items()},dict.fromkeys(k.KINDS,1024))
        self.assertEqual(Counter(i for n in range(1,4) for i in k.review_at(n)),dict.fromkeys(k.REVIEW,2))
        stream=k.Stream(self.registry,42)
        for epoch in range(2):
            seen=set()
            for _ in range(1024):
                ss=stream.draw();self.assertEqual([s["kind"] for s in ss],list(k.KINDS))
                for sc in ss:
                    ids=sum((sc["representations"][r] for r in k.REPS),[])
                    self.assertEqual(Counter(self.allrows[i]["answer"] for i in ids),dict.fromkeys(k.LABELS,4))
                    self.assertNotIn(sc["scene"],seen);seen.add(sc["scene"])
            self.assertEqual(len(seen),2048)

    def graph_fixture(self,dest):
        src=[];graph=[]
        for kind in k.KINDS:
            scene=self.registry[kind][0];new={**scene,"representations":{}}
            for rep in k.REPS:
                seq=[self.allrows[i] for i in scene["representations"][rep]]
                new["representations"][rep]=list(range(len(src),len(src)+6));src.extend(seq)
            graph.append(new)
        write(dest/"train.jsonl",src);(dest/"scenes.json").write_text(json.dumps(graph))
        return src

    def test_invalid_label_or_wrong_source_offset(self):
        with TemporaryDirectory() as td:
            dest=Path(td);source=self.graph_fixture(dest);k.load_graph(dest)
            rows=source.copy();rows[0]={**rows[0],"answer":"incorrect"}
            write(dest/"train.jsonl",rows)
            with self.assertRaises(ValueError):k.load_graph(dest)
            self.graph_fixture(dest);idx=k.load(dest/"scenes.json")
            idx[0]["representations"]["augmented"][0]=idx[0]["representations"]["base"][0]
            (dest/"scenes.json").write_text(json.dumps(idx))
            with self.assertRaises(ValueError):k.load_graph(dest)

    def test_double_ancestor_name_floor(self):
        import run_h_scene_gate as h
        from run_k_paired_gate import fixed_name_floors
        floors=k.load(ROOT/"out/twohop-paired-K-engine-20261202-v2/ancestor-floors.json")
        current={key:dict(v) for key,v in floors["I2k"]["name_groups"].items()}
        names={("plain/"+key.removeprefix("original/") if key.startswith("original/") else key):v
               for key,v in current.items() if not key.startswith("expansion/")}
        extra={"metrics":{k:v for k,v in current.items() if k.startswith("expansion/")}}
        _,before=fixed_name_floors(h,{"I2k":floors["I2k"]},names,extra)
        self.assertEqual(before,[])
        hot=names["plain/dev-novel/role-all8"];hot["correct"]-=6
        _,at5=fixed_name_floors(h,floors,names,extra)
        failure="retention/I2k/original/dev-novel/role-all8"
        self.assertNotIn(failure,at5)
        hot["correct"]-=1
        _,after=fixed_name_floors(h,floors,names,extra)
        self.assertIn(failure,after)

    def test_real_adam_and_weight_zero_control(self):
        import torch
        import torch_gpt as tg
        import torch_train as tt
        import train_h_scene as h
        with TemporaryDirectory() as td:
            dest=Path(td);graph=dest/"graph";graph.mkdir();graphs=self.graph_fixture(graph)
            persona={"name":"甲","grade":"乙","city":"丙","father":"丁"}
            (dest/"persona.json").write_text(json.dumps(persona))
            simple={"messages":[{"role":"user","content":"甲"},{"role":"assistant","content":"乙"}]}
            write(dest/"review.jsonl",[dict(simple,group="a"),dict(simple,group="a")])
            replay=dest/"replay.jsonl";write(replay,[dict(simple,capability=s) for s in g.CAPS])
            corpus=[*graphs,*lines(SUP),simple]
            vocab="".join(sorted(set(tt.PREFIX.format(**persona)+"问：答：\n"+"".join(m["content"] for row in corpus for m in row["messages"]))))
            cfg={"dim":8,"heads":2,"layers":1,"context":1024,"vocab_size":len(vocab)+2}
            model=dest/"init.json";torch.manual_seed(135);tg.write_checkpoint(str(model),cfg,vocab,tg.GPT(cfg).flat())
            paths=dict.fromkeys(k.SOURCES,str(dest/"review.jsonl"));paths.update(graph=str(graph/"train.jsonl"),replay=str(replay),tool_supplement=str(SUP))
            reg={"sources":paths,"source_sha256":{key:k.digest(Path(p)) for key,p in paths.items()},"parent":{"checkpoint_sha256":k.digest(model)},"settings":{}}
            def run(name,weight,early=False):
                out=dest/name;out.mkdir();(out/"inputs.json").write_text(json.dumps(reg))
                a=SimpleNamespace(out=out,parent=model,a=ROOT,graph=graph,tool_plan=TOOL,persona=dest/"persona.json",engine=dest,
                                  steps=3 if early else 2,gates=[1,2,3] if early else [1,2],save_every=1,log_every=1,seed=42,
                                  device="cpu",cpu_threads=1,first_weight=weight,lr=.00005,chat_plan=False)
                side=k.train(a,reg,lambda n,*_:["fixture-limit"] if n==2 and early else [],h)
                self.assertEqual(json.loads((out/"train/run.json").read_bytes()),side)
                return side,(out/"train/ordered-draws.bin").read_bytes()
            def standard(torch_,g_,model_,mb,device,eos,*extra):return g_.loss_sum(torch_,model_,mb,device,eos)/120
            with patch.object(h,"objective",standard):control,d0=run("native",0.)
            disabled,d1=run("zero",0.);enabled,d2=run("weighted",.25,True)
            self.assertEqual(control["checkpoint_sha256"],disabled["checkpoint_sha256"]);self.assertEqual(control["final_loss"],disabled["final_loss"])
            self.assertNotEqual(disabled["checkpoint_sha256"],enabled["checkpoint_sha256"])
            self.assertEqual(d0,d1);self.assertEqual(d1,d2);self.assertEqual(len(d2),120*2*5)
            self.assertEqual(enabled["source_rows_consumed"]["graph"],48)
            self.assertEqual(enabled["first_token_counts"],dict.fromkeys(k.LABELS,16))
            self.assertEqual(enabled["status"],"gate-stopped");self.assertTrue(enabled["stopped_at"])
            self.assertEqual(enabled["gate_failures"],["fixture-limit"]);self.assertFalse((dest/"weighted/train/candidate.json").exists())
            self.assertEqual(disabled["status"],"finished");self.assertTrue(disabled["finished_at"])


if __name__=="__main__":unittest.main()
