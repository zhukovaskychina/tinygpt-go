"""Exercise the released small-course optimizer, trace auditor, optional switch and original replay."""
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import torch
import test_train_k_paired_structures as fixture

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"out"
RELEASE=OUT/"anchored-S-plus-small-graph-144-engine-20261202-v1/engine"
sys.path.insert(0,str(RELEASE))
import small_graph_course as c
import train_small_graph as train
import run_small_graph_gate as runner
import torch_gpt as tg
import torch_train as tt
import run_h_scene_gate as hg
import g_role_trainer as g

SMALL=ROOT/"data/reasoning-diagnostics/small-query-triad-v1"
K=OUT/"twohop-paired-structure-k-v2/extracted";k=c.k


class SmallCourse(unittest.TestCase):
    def test_projections_and_switch(self):
        proof=k.load(RELEASE/"sampler-small-144.json")
        kset=k.load_graph(K);small=c.load_triads(SMALL)
        for plan in c.PLANS:
            stream=c.Stream(small,kset,42,plan);hashes=c.DrawHashes()
            for step in range(1,6001):
                name,scenes=stream.draw(step)
                selected=[(name,i,None) for sc in scenes for rep in k.REPS for i in sc["representations"][rep]]
                if step==1001 and plan=="triad-1000-then-k":
                    self.assertEqual(scenes,k.Stream(kset,42).draw())
                hashes.consume([("expanded",0,"parent")]*120+selected)
                reference=proof["plans"][plan]["gates"].get(str(step))
                if reference:self.assertEqual(hashes.values()["graph"],reference["graph"])

    def test_released_two_updates_then_trace_gate(self):
        import chat_arithmetic_replay_plan as cm
        class Chat:
            def __init__(self,engine,path,seed,chat):self.rows=chat;self.eligible=dict(history=chat,correction=chat)
            def draw(self,n,rng):return rng.choices(self.rows,k=8)
        with TemporaryDirectory() as td:
            d=Path(td);kr=d/"k";kr.mkdir();sets=k.load_graph(K);rows=fixture.lines(K/"train.jsonl");selected=[];registry=[]
            for kind in k.KINDS:
                scene=sets[kind][0];new={**scene,"representations":{}}
                for rep in k.REPS:
                    new["representations"][rep]=list(range(len(selected),len(selected)+6))
                    selected.extend(rows[i] for i in scene["representations"][rep])
                registry.append(new)
            fixture.write(kr/"train.jsonl",selected);(kr/"scenes.json").write_text(json.dumps(registry))
            persona={"name":"甲","grade":"乙","city":"丙","father":"丁"};pp=d/"persona.json";pp.write_text(json.dumps(persona))
            simple={"messages":[{"role":"user","content":"甲"},{"role":"assistant","content":"乙"}]}
            old=d/"old.jsonl";fixture.write(old,[dict(simple,group="x")]*6)
            replay=d/"replay.jsonl";fixture.write(replay,[dict(simple,capability=cap) for cap in g.CAPS])
            vocab=set(tt.PREFIX.format(**persona)+"问：答：\n")
            for r in [*selected,*fixture.lines(SMALL/"train.jsonl"),*fixture.lines(fixture.SUP),simple]:
                for m in r["messages"]:vocab.update(m["content"])
            vocab="".join(sorted(vocab));cfg={"dim":8,"heads":2,"layers":1,"context":1024,"vocab_size":len(vocab)+2}
            ck=d/"init.json";torch.manual_seed(36);tg.write_checkpoint(str(ck),cfg,vocab,tg.GPT(cfg).flat())
            sources=dict.fromkeys(c.SOURCE_ORDER,str(old));sources.update(replay=str(replay),supplement=str(fixture.SUP),graph=str(kr/"train.jsonl"),triad=str(SMALL/"train.jsonl"))
            reg={"settings":{"graph_plan":"triad-only"},"sources":sources,"source_sha256":{n:k.digest(Path(p)) for n,p in sources.items()},
                 "teachers":dict.fromkeys(("parent","chat","tools"),str(ck)),"teacher_sha256":dict.fromkeys(("parent","chat","tools"),k.digest(ck))}
            out=d/"run";out.mkdir();(out/"inputs.json").write_text(json.dumps(reg))
            a=SimpleNamespace(out=out,a=ROOT,graph=kr,triad=SMALL,graph_plan="triad-only",tool_plan=fixture.TOOL,persona=pp,engine=d,
                              steps=2,gates=[1,2],save_every=1,log_every=1,seed=42,device="cpu",cpu_threads=1,lr=1e-5,parent=ck,parent_sha=k.digest(ck))
            with patch.object(cm,"ChatReplayPlan",Chat):
                rec=train.fit(a,reg,[list(range(6))],lambda *x:[],hg,{})
            self.assertEqual(rec["status"],"finished");self.assertTrue(rec["finished_at"]);self.assertNotEqual(k.digest(ck),rec["checkpoint_sha256"])
            self.assertEqual(rec["source_rows_consumed"]["triad"],48);self.assertNotIn("graph",rec["source_rows_consumed"])
            proof={**rec["draw_hashes"],"teacher_total_tokens":rec["teacher_total_tokens"],"source_rows_consumed":rec["source_rows_consumed"],
                   "teacher_row_counts":{"none":112,"parent":84,"tools":64,"chat":28}}
            (d/"sampler-small-144.json").write_text(json.dumps({"plans":{"triad-only":{"gates":{"2":proof}}}}))
            with patch.object(runner,"HERE",d):
                audit=runner.exposure(a,reg,rec,2,{})
                self.assertEqual(audit["visits_by_stage"],{"direct":2,"turn":1,"rewire":1})
                tf=out/"train/teachers.bin";raw=bytearray(tf.read_bytes());raw[143]=3;tf.write_bytes(raw)
                with self.assertRaisesRegex(ValueError,"teacher IDs"):runner.exposure(a,reg,rec,2,{})


if __name__=="__main__":unittest.main()
