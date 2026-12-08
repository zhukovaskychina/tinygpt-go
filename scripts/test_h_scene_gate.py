"""Check H's honest partitions, name gates and parent provenance without running training."""
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import run_h_scene_gate as h

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"out"
EV=OUT/"reasoning-expansion/clean-goal-20261201"
BRIDGE=ROOT/"data/reasoning-diagnostics/entity-bridge-course-v2"
DEGREE=OUT/"bridge-degree-six-sampler-20261202-v1"


class HGate(unittest.TestCase):
    def test_independent_all_eight_frozen_schedules(self):
        source=OUT/"twohop-whole-scene-h-20261202-v1/sampler-audit.json"
        if not source.exists():self.skipTest("frozen schedule unavailable")
        for key,steps in h.read(source)["trace"].items():
            scope,dose,chat=key.split("/");a=SimpleNamespace(seed=42,scene_scope=scope,scene_rows=int(dose),chat_plan=chat=="chat-7+1")
            for n,item in steps.items():
                actual={"draw_sha256":item["draw_sha256"]};h.match_prospective_schedule(a,int(n),actual,source)
                self.assertEqual(actual["independent_draw_sha256"],item["draw_sha256"])
                with self.assertRaisesRegex(ValueError,"independently frozen"):
                    h.match_prospective_schedule(a,int(n),{"draw_sha256":"0"*64},source)

    def test_real_geometry_and_one_row_tamper(self):
        if not DEGREE.exists():self.skipTest("opened degree sampler unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            degree=Path(tmp);index=h.read(DEGREE/"scenes.json")
            for name in ("manifest.json","scenes.json"):(degree/name).write_bytes((DEGREE/name).read_bytes())
            for name in ("tiny-fit","remainder"):
                (degree/name).mkdir()
                chosen={s["scene"] for s in index if s["tiny_fit"]==(name=="tiny-fit")}
                source=degree/name/"degree-control-fit.jsonl"
                with source.open("wb") as f,(BRIDGE/"train-broken.jsonl").open("rb") as original:
                    for line in original:
                        r=json.loads(line)
                        if r["scene"] in chosen and r["view"] in ("base","counter","sham") and r["facet"] in ("probe_forward","probe_reverse"):f.write(line)
                h.save(source.parent/"manifest.json",{"controls_per_stage":len(chosen),"files":{source.name:{"sha256":h.digest(source)}}})
            a=SimpleNamespace(degree=degree,bridge=BRIDGE);lock=h.read(h.G/"g-lock.json")
            data=h.split_geometry(a,lock)
            self.assertEqual((data["tiny_fit"],data["remainder"],data["previous_fit_in_remainder"],data["outside_previous_fit_in_remainder"]),(16,496,84,412))
            raw=source.read_bytes().splitlines();row=json.loads(raw[0]);row["answer"]="tamper";raw[0]=json.dumps(row).encode()
            source.write_bytes(b"\n".join(raw)+b"\n")
            h.save(source.parent/"manifest.json",{"controls_per_stage":496,"files":{source.name:{"sha256":h.digest(source)}}})
            with self.assertRaisesRegex(ValueError,"no longer equals"):h.split_geometry(a,lock)

    def test_open_old_names_and_exact_threshold(self):
        path=OUT/"matched-binding-names-20261202-v1/A/raw.jsonl"
        if not path.exists():self.skipTest("opened A raw unavailable")
        result=h.matched_name_groups(path)
        self.assertEqual(len(result),9)
        self.assertEqual({v["n"] for v in result.values()},{100})
        prev={"known":{"correct":100,"n":120},"novel":{"correct":102,"n":120}}
        delta,bad=h.scored_fractions(prev,{"known":{"correct":94,"n":120},"novel":{"correct":95,"n":120}})
        self.assertEqual(delta["known"],-5.)
        self.assertEqual(bad,["novel"])

    def test_named_gate_stopped_g_and_wrong_terminal(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp);train=d/"train";train.mkdir();w=train/"candidate.step2000.json"
            lock=h.read(h.G/"g-lock.json")
            w.write_bytes(json.dumps({"config":lock["model_config"],"weights":[]}).encode())
            meta={"deployment":False,"started_at":"2026-12-02T12:00:00+08:00","selected_at":"2026-12-02T12:10:00+08:00",
                  "steps":6000,"steps_done":2000,"checkpoint_config":lock["model_config"],"checkpoint_sha256":h.digest(w),"inputs":{}}
            original={"input_lock_sha256":h.G_LOCK,"source_spec":lock["source_spec"],"parent":{"checkpoint_sha256":"selected"}}
            h.save(d/"inputs.json",original)
            h.save(Path(str(w)+".meta.json"),meta)
            run={**meta,"status":"gate-stopped","gate_failures":["run1/tools"],"stopped_at":"2026-12-02T12:11:00+08:00"}
            h.save(train/"run.json",run);a=SimpleNamespace(parent=w,parent_run=train/"run.json",parent_sha=h.digest(w),parent_kind="G")
            with patch.object(h.g,"exposure") as check:
                self.assertEqual(h.checked_parent(a,lock)["status"],"gate-stopped")
                self.assertEqual(check.call_count,2)
            run["checkpoint_sha256"]="0"*64;h.save(train/"run.json",run)
            with self.assertRaisesRegex(ValueError,"original terminal"):h.checked_parent(a,lock)

    def test_tiny_h_to_all_bound_to_gate_raw_and_optimizer_trace(self):
        gl=h.read(h.G/"g-lock.json")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);train=root/"train";train.mkdir();model=train/"candidate.step64.json"
            model.write_bytes(json.dumps({"config":gl["model_config"],"fixture":True}).encode());model_sha=h.digest(model)
            s={"scene_scope":"tiny_fit","scene_rows":36,"first_weight":0.,"chat_plan":True,"steps":512,"seed":42,"lr":.0001,"gates":[64,256,512]}
            old={"h_lock_sha256":h.H_V1_LOCK,"g_lock_sha256":h.G_LOCK,"deployment":False,"settings":s,"parent":{"checkpoint_sha256":"a"*64}}
            h.save(root/"inputs.json",old);old_sha=h.digest(root/"inputs.json")
            sources={k:gl["external"][p.split("/",1)[0]][p.split("/",1)[1]] for k,p,_,_ in gl["source_spec"]}
            sources.update(replay=gl["external"]["a"]["replay/public-info-proof-v2.jsonl"],tool_supplement=gl["external"]["c"]["supplement.jsonl"])
            sizes={v[0]:v[3] for v in gl["source_spec"]};sizes.update(replay=24600,tool_supplement=1634)
            review={v[0]:2 for v in gl["source_spec"][:-1]};review["role"]=8
            counts={k:64*v for k,v in dict(review,broken=36,replay=48,tool_supplement=6).items()}
            trace=train/"ordered-draws.bin";trace.write_bytes(bytes(64*120*5))
            tiny={r["scene"]:24 for r in h.read(DEGREE/"scenes.json") if r["tiny_fit"]}
            failures=["matrix/run1/tools"];time="2026-12-02T12:10:00+08:00"
            rec={**s,"steps_done":64,"selected_at":time,"started_at":time,"stopped_at":time,"status":"gate-stopped","checkpoint_config":gl["model_config"],
                 "deployment":False,"checkpoint_sha256":model_sha,"gate_failures":failures,"input_lock_sha256":old_sha,
                 "train_module_sha256":h.H_V1_TRAINER,"ordinary_lm_module_sha256":gl["local_files"]["g_role_trainer.py"],
                 "init_sha256":"a"*64,"schema":"h-whole-scene-train-v1","optimizer":"fresh Adam","scene_index_sha256":h.digest(DEGREE/"scenes.json"),
                 "source_rows_sha256":sources,"review_quotas":review,"source_rows_consumed":counts,"source_rows":sizes,
                 "first_token_counts":dict.fromkeys(("是","否","无法确定"),768),"total_replay_rows_consumed":3456,"scene_visits":tiny,
                 "ordinary_six_capability_rows":dict.fromkeys(h.g.base.ABILITIES,512),"draw_sha256":h.digest(trace)}
            h.save(Path(str(model)+".meta.json"),rec);h.save(train/"run.json",rec)
            gate=root/"evaluations/step-64";mat=gate/"matrix/attempt-1";mat.mkdir(parents=True)
            src=EV/"foundation-10k-final/raw/binding-foundation/final-matrix"
            for file in ("summary.json","raw.jsonl"):shutil.copyfile(src/file,mat/file)
            h.save(mat.parent/"completed.json",{"attempt":"attempt-1","outputs":{k:h.digest(mat/k) for k in ("raw.jsonl","summary.json")}})
            stamp={"step":64,"h_inputs_sha256":old_sha,"checkpoint_sha256":model_sha};h.save(gate/"identity.json",stamp)
            h.save(gate/"hard-decision.json",dict(stamp,failures=failures))
            h.save(gate/"report.json",dict(stamp,hard_failures=failures,finished_at=time,deployment=False,matrix=h.read(mat/"summary.json")))
            a=SimpleNamespace(parent=model,parent_sha=model_sha,parent_run=train/"run.json",parent_kind="H",scene_scope="all",
                              lock_sha="b"*64,degree=DEGREE,a=EV)
            verified=h.checked_parent(a,gl)
            self.assertEqual((verified["parent_scene_scope"],verified["next_scene_scope"],verified["next_optimizer"]),("tiny_fit","all","fresh Adam"))
            self.assertEqual(verified["gate_matrix_raw_sha256"],h.digest(mat/"raw.jsonl"))
            with trace.open("r+b") as f:f.write(b"x")
            with self.assertRaisesRegex(ValueError,"ordered draws"):h.checked_parent(a,gl)
            with trace.open("r+b") as f:f.write(bytes(1))
            with (mat/"raw.jsonl").open("ab") as f:f.write(b" ")
            with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):h.checked_parent(a,gl)


if __name__=="__main__":unittest.main()
