"""Compare actual 144-row native updates across process-style Adam/RNG serialization on CPU."""
import copy
import json
from pathlib import Path
import random
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import torch

import test_anchored_graph_gate as fixture
import run_anchored_graph_replay as r
import train_anchored_graph_replay_segment as segments


class Recovery(unittest.TestCase):
    def test_all_updates_and_resume(self):
        original=fixture.study.fit
        def exercise(a,reg,eligible,callback,h,proof):
            result=original(a,reg,eligible,callback,h,proof)
            root=a.out/"train"
            frozen={"end":{"torch_version":str(torch.__version__)},"prefixes":{}}
            for n in (1,2):
                ck=root/f"candidate.step{n}.json"
                side=r.load(Path(str(ck)+".meta.json"))
                frozen["prefixes"][str(n)]={"weight":r.sha(ck),"draw_hashes":side["draw_hashes"],
                    "final_loss":side["final_loss"],"bytes":r.trace_prefix(root,n)}
            def trial(name,starts,registry):
                alt=copy.copy(a)
                alt.out=a.out.parent/name
                alt.out.mkdir()
                shutil.copy(a.out/"inputs.json",alt.out/"inputs.json")
                for start,end in starts:
                    segments.fit(alt,reg,eligible,h,proof,registry,start,end)
                return alt.out/"train"
            full=trial("continuous",[(0,2)],frozen)
            restored=trial("two-process-states",[(0,1),(1,2)],frozen)
            for n in r.TRACES:
                self.assertEqual((full/n).read_bytes(),(restored/n).read_bytes())
            left=r.load_state(torch,full,2,"cpu")
            right=r.load_state(torch,restored,2,"cpu")
            self.assertEqual(left["samplers"],right["samplers"])
            self.assertEqual(left["python_rng"],right["python_rng"])
            self.assertTrue(torch.equal(left["torch_cpu_rng"],right["torch_cpu_rng"]))
            self.assertEqual(left["adam"]["param_groups"],right["adam"]["param_groups"])
            for p,original_state in left["adam"]["state"].items():
                for name,v in original_state.items():
                    self.assertTrue(torch.equal(v,right["adam"]["state"][p][name]),name)
            self.assertTrue(all(torch.equal(x,right["model"][k]) for k,x in left["model"].items()))
            modified=copy.deepcopy(frozen)
            modified["prefixes"]["1"]["weight"]="0"*64
            with self.assertRaisesRegex(ValueError,"export differs at 1"):
                trial("wrong-weights",[(0,2)],modified)
            self.assertFalse((a.out.parent/"wrong-weights/train/candidate.step2.json").exists())
            for trace in r.TRACES:
                expected=copy.deepcopy(frozen["prefixes"]["2"])
                expected["bytes"][trace]="0"*64
                side=r.load(restored/"candidate.step2.json.meta.json")
                with self.assertRaisesRegex(ValueError,"physical trace"):
                    r.compare_original(restored,2,side,expected)
            return result
        with patch.object(fixture.study,"fit",exercise):
            fixture.AnchoredGraph("test_combined_sampler_and_native_adam").test_combined_sampler_and_native_adam()

    def test_gate_credentials(self):
        with tempfile.TemporaryDirectory() as name:
            g=Path(name)
            identity={"step":1000,"checkpoint_sha256":"w","input_lock_sha256":"i"}
            for p in r.PANELS:
                node=g/p
                (node/"attempt-1").mkdir(parents=True)
                outputs={}
                for member in r.required_members(p):
                    output=node/"attempt-1"/member
                    output.parent.mkdir(exist_ok=True,parents=True)
                    output.write_bytes(b"evidence")
                    outputs[member]=r.sha(output)
                r.save(node/"completed.json",{"attempt":"attempt-1","outputs":outputs})
            report={**identity,"finished_at":"2026-12-02","deployment":False,"hard_failures":[],
                    "matrix":{str(i):{"cases":100} for i in range(6)},"paired":{t:{"n":128} for t in ("fit","open")}}
            r.save(g/"identity.json",identity)
            r.save(g/"report.json",report)
            oksha=r.sha(g/"report.json")
            self.assertEqual(r.checked_gate(g,1000,"w","i",oksha),oksha)
            with self.assertRaisesRegex(ValueError,"wrong gate identity"):
                r.checked_gate(g,1000,"wrong","i",oksha)
            (g/"report.json").write_text(json.dumps({**report,"hard_failures":["matrix/run1/tools"]}))
            with self.assertRaisesRegex(ValueError,"formal gate rejected"):
                r.checked_gate(g,1000,"w","i",r.sha(g/"report.json"))
            receipt=g/"matrix/completed.json"
            good=receipt.read_bytes()
            for missing in ({},{"raw.jsonl":r.sha(g/"matrix/attempt-1/raw.jsonl")}):
                receipt.write_text(json.dumps({"attempt":"attempt-1","outputs":missing}))
                with self.assertRaisesRegex(ValueError,"incomplete native output receipt"):
                    r.checked_gate(g,1000,"w","i",r.sha(g/"report.json"))
            receipt.write_bytes(good)
            (g/"matrix/attempt-1/raw.jsonl").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError,"changed raw"):
                r.checked_gate(g,1000,"w","i",r.sha(g/"report.json"))

    def test_partial_gate_and_interrupted_hard_stop(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);(out/"train").mkdir()
            ck=out/"train/candidate.step3000.json";ck.write_bytes(b"fixture")
            side={"deployment":False,"checkpoint_sha256":r.sha(ck),"steps_done":3000}
            identity={"step":3000,"checkpoint_sha256":r.sha(ck),"input_lock_sha256":"original"}
            gate=out/"evaluations/step-3000";gate.mkdir(parents=True)
            r.save(gate/"identity.json",identity)
            r.save(gate/"exposure.json",{"draw":"same"})
            def write_panel(node):
                attempt=node/"attempt-1"
                attempt.mkdir(parents=True)
                outputs={}
                for name in r.required_members(node.name):
                    output=attempt/name;output.parent.mkdir(exist_ok=True,parents=True)
                    output.write_text(node.name+"/"+name)
                    outputs[name]=r.sha(output)
                r.save(node/"completed.json",{"attempt":attempt.name,"outputs":outputs})
            done=sorted(r.PANELS)[:5]
            for key in done:write_panel(gate/key)
            broken=gate/"original-role"
            broken.mkdir();(broken/"attempt-1.log").write_text("out of memory")
            new=[]
            def native_job(a,name,cmd,folder,required):
                if not (folder/name/"completed.json").exists():
                    new.append(name);write_panel(folder/name)
                r.checked_receipt(folder/name)
            def save_side(path,value):path.write_text(json.dumps(value))
            h=SimpleNamespace(job=native_job,save=save_side)
            args=SimpleNamespace(out=out)
            def evaluator(a,h,gl,reg,kl,step,path,side):
                gate.mkdir()
                r.save(gate/"identity.json",identity);r.save(gate/"exposure.json",{"draw":"same"})
                for key in sorted(r.PANELS):h.job(a,key,[],gate,r.required_members(key))
                failures=["matrix/run1/tools"]
                r.save(gate/"report.json",{**identity,"finished_at":str(len(list(gate.parent.glob("*preserved*")))),
                      "deployment":False,"hard_failures":failures,"matrix":{str(i):{"cases":100} for i in range(6)},
                      "paired":{k:{"n":128} for k in ("fit","open")}})
                return failures
            params=(args,h,None,None,None,3000,ck,side,"original",12500,1,True,evaluator,lambda *a:{"draw":"same"})
            with patch.object(r,"wait_for_memory") as mem:
                failures,stamp=r.recover_or_evaluate(*params)
                self.assertEqual(mem.call_count,12-len(done))
                self.assertEqual(set(new),r.PANELS-set(done))
            previous=gate.with_name("step-3000-preserved-1")
            self.assertTrue((previous/"original-role/attempt-1.log").is_file())
            new.clear()
            # Crash after native report, before terminal run/result. Reload all twelve validated raw receipts.
            with patch.object(r,"wait_for_memory",side_effect=AssertionError("must not invoke GPU")):
                same,old_stamp=r.recover_or_evaluate(*params)
            self.assertEqual((new,same,old_stamp),([],failures,stamp))
            r.finish_run(out,h,ck,side,same,old_stamp)
            self.assertEqual(r.load(out/"result.json")["status"],"gate-stopped")
            self.assertEqual(r.load(out/"train/run.json")["stopped_at"],stamp)
            self.assertEqual(r.load(Path(str(ck)+".meta.json"))["gate_failures"],same)
            self.assertTrue((gate.with_name("step-3000-preserved-2")/"report.json").is_file())


if __name__=="__main__":unittest.main()
