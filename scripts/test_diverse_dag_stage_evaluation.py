import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import diverse_dag_stage_evaluation as dag

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"out"
sys.path[:0]=[str(OUT/"per-visit-renamed-triad-engine-20261202-v1/engine"),str(OUT/"anchored-S-plus-small-graph-144-engine-20261202-v1/engine")]
import visit_triad_evaluation as original


def save(p,r):
    p.parent.mkdir(exist_ok=True,parents=True);p.write_text(json.dumps(r),encoding="utf8")


class NewDagGate(unittest.TestCase):
    def test_native_scopes_and_inherited_stop_persist_with_twenty_receipts(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td);m=out/"parent";m.write_bytes(b"fixed");weight=dag.sha(m)
            data=ROOT/"data/reasoning-diagnostics";a=SimpleNamespace(parent_sha=weight,triad=data/"small-query-triad-v1",visits=data/"small-query-triad-visit-rename-v1")
            reg={"experiment":"fixture"};save(out/"inputs.json",reg);exposure=lambda s,m,w:{"step":s,"checkpoint_sha256":w,"deployment":False,"scope":"48 families"}
            args=SimpleNamespace(out=out,old_gate_context=(a,None,None,reg,None),dag_gate_exposure=exposure)
            def inherited(a,h,gl,r,kl,step,ck,side):
                g=a.out/"evaluations"/f"step-{step}"
                if (g/"visit-gate.json").exists():return
                ident={"step":step,"checkpoint_sha256":weight,"input_lock_sha256":dag.sha(a.out/"inputs.json")}
                save(g/"identity.json",ident)
                exp=original.visit.verify_prefix(None,None,side,step,None) if step else None
                if step:save(g/"exposure.json",exp)
                refs={};panels={}
                with original.extra_members():
                    for name in original.ALL:
                        members=original.serial.required_members(name);base=g/name/"attempt-1";hashes={}
                        for n in members:
                            f=base/n;f.parent.mkdir(exist_ok=True,parents=True);f.write_bytes(b"fixture");hashes[n]=dag.sha(f)
                        stamp=g/name/"completed.json";save(stamp,{"attempt":"attempt-1","outputs":hashes});refs[name]=dag.sha(stamp)
                        if name in original.EXTRA:panels[name]={"native_raw_sha256":hashes["raw.jsonl"]}
                failures=["matrix/frozen/tools"] if step else []
                save(g/"report.json",{**ident,"hard_failures":failures});save(g/"small-graph-report.json",{})
                original.serial.save(g/"visit-gate.json",{"finished_at":"2026-12-02T00:00:00+08:00","identity":ident,"deployment":False,
                     "exposure":exp,"hard_failures":failures,"k_report_sha256":dag.sha(g/"report.json"),"small_report_sha256":dag.sha(g/"small-graph-report.json"),
                     "raw_receipts":refs,"panels":panels,"interpretation":{"consumed-visit-fit":"must be replaced"}})
            def newer(args,step,model,w,gate):
                res={}
                for name in dag.DAG:
                    d=gate/name;r=d/"completed.json"
                    if not r.exists():
                        files={}
                        for n in ("raw.jsonl","inputs.json","summary.json"):
                            f=d/"attempt-1"/n;f.parent.mkdir(exist_ok=True,parents=True);f.write_bytes(b"fixture");files[n]=dag.sha(f)
                        save(r,{"step":step,"model_sha256":w,"attempt":"attempt-1","outputs":files})
                    res[name]={"receipt_sha256":dag.sha(r),"raw_sha256":dag.read(r)["outputs"]["raw.jsonl"]}
                return res
            with patch.dict(sys.modules,{"diverse_dag_gate_panels":SimpleNamespace(score_panels=newer)}),patch.object(original,"evaluate",inherited):
                zero=dag.evaluate(args,0,m,weight,out/"evaluations/step-0")
                self.assertFalse(zero["hard_failures"]);self.assertEqual(len(zero["registered_legacy_panels"])+len(zero["dag_receipts"]),20)
                save(Path(str(m)+".meta.json"),{"steps_done":256,"checkpoint_sha256":weight,"deployment":False})
                gate=out/"evaluations/step-256"
                f=dag.evaluate(args,256,m,weight,gate)
                self.assertEqual(f["hard_failures"],["matrix/frozen/tools"])
                self.assertEqual(f["legacy_semantics"],dag.TRANSFER)
                self.assertEqual(f,dag.evaluate(args,256,m,weight,gate))
                (gate/"dag-original-open/attempt-1/raw.jsonl").write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError,"changed native DAG rows"):dag.evaluate(args,256,m,weight,gate)
                args.dag_gate_exposure=lambda *unused:{"step":255}
                with self.assertRaisesRegex(ValueError,"new-course exposure"):dag.evaluate(args,256,m,weight,gate)


if __name__=="__main__":unittest.main()
