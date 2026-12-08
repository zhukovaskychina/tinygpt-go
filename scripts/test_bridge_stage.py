import json
from pathlib import Path
import random
import tempfile
from types import SimpleNamespace
import unittest

import audit_entity_bridge as audit
from bridge_name_objective import bridge_alignment
import run_bridge_stage as run
import train_bridge_quotas as engine
from test_train_binding_course import ROOT,fixture,row,torch


PACK=ROOT/"data/reasoning-diagnostics/entity-bridge-course-v2"


def rows(path):
    with path.open(encoding="utf8") as handle:
        for line in handle:
            yield json.loads(line)


def supplement(p):
    p.write_text("\n".join(json.dumps(row("乙",capability="tools",tool_family=k,tool_cell="x"))
                           for k in engine.old.TOOL_FAMILIES)+"\n",encoding="utf8")


class Contracts(unittest.TestCase):
    def test_quota_and_trace(self):
        focus,keep=[12]*4,[4,2,2,2,2,2,2,2]
        engine.validate_quotas(focus,keep)
        with self.assertRaises(ValueError):
            engine.validate_quotas([14]*4,[2]*8)
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            supp=d/"supplement.jsonl"
            supplement(supp)
            class Source:
                def pair(self,rng):
                    return rng.sample(range(10),2)
            src=[Source() for _ in range(12)]
            replay=SimpleNamespace(by_cap={k:[i] for i,k in enumerate(engine.old.CAPS)})
            def trace():
                rng=random.Random(42)
                sampler=engine.old.SupplementSampler(supp,42)
                last=[]
                for _ in range(100):
                    picks,bonus=engine.sample(rng,src,focus+keep,replay,supp,sampler)
                    self.assertEqual([sum(s is x for s,i in picks) for x in src],focus+keep)
                    self.assertEqual([i for s,i in picks if s is replay],[i for i in range(6) for _ in range(8)])
                    self.assertEqual([k[0] for k,i in bonus],list(engine.old.TOOL_FAMILIES))
                    last.extend(i for s,i in picks)
                return last
            self.assertEqual(trace(),trace())

    def test_snapshot_lineage_and_no_false_finish(self):
        ref=ROOT/"out/char-tools-continuation-20261202-v2/lock.json"
        orig=ROOT/"out/reasoning-expansion/clean-goal-20261201/char-2k-paired/train/candidate.step2000.json.meta.json"
        lock=run.base.read(ref)
        with tempfile.TemporaryDirectory() as wd:
            d=Path(wd); p=d/"candidate.step6000.json"
            p.write_text(json.dumps({"config":lock["model_config"],"vocabulary":"fixture","weights":[]}))
            side=Path(str(p)+".meta.json")
            m=run.base.read(orig)
            m.update(checkpoint_sha256=run.base.digest(p),steps_done=6000,total_replay_rows_consumed=324000)
            run.base.save(side,m)
            with self.assertRaises(ValueError):
                run.check_c(p,m["checkpoint_sha256"],lock)
            terminal={**m,"steps_done":10000,"total_replay_rows_consumed":540000,"finished_at":"2026-12-02T00:59:00+08:00",
                      "checkpoint_sha256":"b"*64,"status":"finished"}
            run.base.save(d/"run.json",terminal)
            selected=run.check_c(p,m["checkpoint_sha256"],lock)
            self.assertEqual(selected["step"],6000)
            self.assertFalse(selected["is_terminal"])
            self.assertEqual(selected["parent_terminal"]["steps_done"],10000)
            run.base.save(d/"run.json",{**terminal,"started_at":"different run"})
            with self.assertRaises(ValueError):
                run.check_c(p,m["checkpoint_sha256"],lock)

    def test_offsets_duplicate_mentions_and_rejection(self):
        class Encoder:
            def encode(self,s):
                return list(map(ord,s))
        enc=Encoder()
        rec=next(rows(PACK/"train-one.jsonl"))
        q,g=rec["question"],rec["answer"]
        prefix="角色：甲。\n"
        pre=prefix+"问："+q+"\n答："
        ids=[1]+enc.encode(pre+"答案："+g+"。\n")+[2]
        mask=[False]*(1+len(pre))+[True]*(len(ids)-len(pre)-1)
        first,width,keys,starts=bridge_alignment(rec,enc,prefix,ids,mask,audit.inspect_question)
        self.assertEqual(ids[first+1],ord(g))
        self.assertEqual(width,1)
        self.assertEqual(len(starts),2)
        self.assertEqual(len(keys),3)
        # This name occurs in the roster too. Only the fact and explicit copy literal qualify.
        self.assertGreater(ids.index(ord(g),1+len(prefix)),0)
        self.assertNotIn(ids.index(ord(g),1+len(prefix)),starts)
        for bad in (dict(gold_name_spans=rec["gold_name_spans"][:1]),dict(split="fit"),dict(answer="乙")):
            with self.assertRaises(ValueError):
                bridge_alignment({**rec,**bad},enc,prefix,ids,mask,audit.inspect_question)
        wrong=ids[:]
        wrong[first+1]=0
        with self.assertRaises(ValueError):
            bridge_alignment(rec,enc,prefix,wrong,mask,audit.inspect_question)
        label=next(x for x in rows(PACK/"train-one.jsonl") if x["facet"]=="unknown")
        self.assertIsNone(bridge_alignment(label,enc,prefix,[],[],audit.inspect_question))

    def test_group_floor_strata(self):
        self.assertEqual(run.floors(["fit/one/all3_base=0.5"]),{"fit/one/all3_base":.5})
        with self.assertRaises(ValueError):
            run.floors(["holdout/one/all3_base=0.5"])


@unittest.skipUnless(torch,"requires CPU torch")
class Smoke(unittest.TestCase):
    def test_positive_auxiliary_writes_ordinary_checkpoint(self):
        import itertools
        import sys
        sys.path.insert(0,str(ROOT/"tools"))
        import torch_gpt as tg
        import torch_train as tt
        with tempfile.TemporaryDirectory() as td:
            d=Path(td); foundation,replay=fixture(d)
            supplement(d/"supplement.jsonl")
            persona={"name":"甲","city":"乙","grade":"丙","father":"丁"}
            (d/"persona.json").write_text(json.dumps(persona))
            text=tt.PREFIX.format(**persona)+"问：答：好甲乙丙丁\n"
            paths=[]
            for stage in engine.FOCUS:
                source=d/(stage+".jsonl")
                picked=list(itertools.islice(rows(PACK/f"train-{stage}.jsonl"),2))
                source.write_text("\n".join(map(json.dumps,picked))+"\n",encoding="utf8")
                paths.append(str(source))
                text+="".join(m["content"] for r in picked for m in r["messages"])
            paths.extend([str(foundation)]*8)
            vocab="".join(sorted(set(text)))
            cfg={"dim":12,"layers":3,"heads":3,"context":512,"vocab_size":len(vocab)+2}
            torch.manual_seed(3)
            tg.write_checkpoint(str(d/"init.json"),cfg,vocab,tg.GPT(cfg).flat())
            reg={"new_paths":paths,"c":{"sha256":run.base.digest(d/"init.json")},"training_hashes":{}}
            weights=[]
            traces=[]
            for label,q,v in (("E",0,0),("F",.5,.25)):
                out=d/label;out.mkdir();run.base.save(out/"inputs.json",reg)
                a=SimpleNamespace(a=ROOT,init=d/"init.json",out=out,focus_quotas=[12]*4,keep_quotas=[4,2,2,2,2,2,2,2],
                    qk=q,value=v,lr=.0001,seed=42,device="cpu",cpu_threads=1,persona=d/"persona.json",
                    gates=[1],steps=1,log_every=1,save_every=1,gate_action="report",replay=replay,c_pkg=d,
                    bridge_scorer=ROOT/"scripts/eval_entity_bridge.py")
                rec=engine.train(a,reg,lambda *args:[])
                ordinary=tg.read_checkpoint(out/"train/candidate.json")
                self.assertEqual(ordinary[:2],(cfg,vocab))
                weights.append(rec["checkpoint_sha256"])
                traces.append(rec["draw_sha256"])
                if q:
                    self.assertEqual(rec["alignment_rows_consumed"],48)
                    self.assertEqual(rec["value_rows_consumed"],48)
                    self.assertGreater(rec["value_mean_full_vocab_ce_per_eligible_row"],0)
            self.assertEqual(*traces)
            self.assertNotEqual(*weights)

    def test_two_real_updates_stop_or_continue(self):
        import sys
        sys.path.insert(0,str(ROOT/"tools"))
        import torch_gpt as tg
        import torch_train as tt
        with tempfile.TemporaryDirectory() as td:
            d=Path(td); n,r=fixture(d)
            supplement(d/"supplement.jsonl")
            persona={"name":"甲","city":"乙","grade":"丙","father":"丁"}
            (d/"persona.json").write_text(json.dumps(persona),encoding="utf8")
            vocab="".join(sorted(set(tt.PREFIX.format(**persona)+"问：答：好甲乙丙丁\n")))
            cfg={"dim":8,"layers":1,"heads":2,"context":128,"vocab_size":len(vocab)+2}
            torch.manual_seed(1)
            tg.write_checkpoint(str(d/"init.json"),cfg,vocab,tg.GPT(cfg).flat())
            reg={"new_paths":[str(n)]*12,"c":{"sha256":run.base.digest(d/"init.json")},"training_hashes":{}}
            for mode,want in (("stop",1),("report",2)):
                out=d/mode;out.mkdir();run.base.save(out/"inputs.json",reg)
                a=SimpleNamespace(a=ROOT,init=d/"init.json",out=out,focus_quotas=[12]*4,keep_quotas=[4,2,2,2,2,2,2,2],
                    qk=0,value=0,lr=.0001,seed=42,device="cpu",cpu_threads=1,persona=d/"persona.json",
                    gates=[1,2],steps=2,log_every=1,save_every=1,gate_action=mode,replay=r,c_pkg=d)
                seen=[]
                def gate(step,p,m):
                    seen.append(step)
                    self.assertEqual(run.base.digest(p),m["checkpoint_sha256"])
                    return ["test-failed"] if step==1 else []
                result=engine.train(a,reg,gate)
                self.assertEqual(result["steps_done"],want)
                self.assertEqual(seen,list(range(1,want+1)))
                self.assertEqual(result["new_rows_consumed"],[want*x for x in a.focus_quotas+a.keep_quotas])
                self.assertEqual(result["supplement_rows_consumed"],6*want)
                self.assertEqual(len(list(rows(out/"train/training-curve.jsonl"))),want)
                self.assertEqual(result["status"],"gate-stopped" if mode=="stop" else "finished")
                self.assertFalse(result["deployment"])


if __name__=="__main__":
    unittest.main()
