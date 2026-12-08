"""Launch the standard-LM G continuation with checkpoint-bound, same-process stop gates."""
import argparse
from contextlib import redirect_stdout, redirect_stderr
import json
import math
from pathlib import Path
import re
import sys

import run_char_identity_continuation as base
from g_panel_utils import job, matrix_raw

BUNDLE=Path(__file__).resolve().parent
GPU=Path("/root/autodl-tmp")
A=GPU/"multihop-clean-20261201"
GATES=(2000,6000)
SPLITS=("train","dev-known","dev-novel")


def get_path(a,ref):
    group,relative=ref.split("/",1)
    return getattr(a,group)/relative


def bridge_counts(one,broken):
    return {"one_roles":one["groups"]["roles_both_base"]["correct"],"one_all3":one["groups"]["all3_base"]["correct"],
            "degree_all6":broken["correct"]}


def parent_identity(a,lock):
    base.require_hash(a.parent,a.parent_sha)
    side=Path(str(a.parent)+".meta.json")
    m=base.read(side)
    terminal=base.read(a.parent_run)
    if (terminal.get("status")!="finished" or not terminal.get("finished_at") or terminal["steps_done"]!=terminal["steps"] or
            terminal.get("deployment") is not False or m.get("deployment") is not False or m.get("checkpoint_sha256")!=a.parent_sha or
            not m.get("selected_at") or m["steps_done"]>terminal["steps_done"] or m["started_at"]!=terminal["started_at"] or
            m["steps"]!=terminal["steps"] or m.get("checkpoint_config")!=lock["model_config"] or
            terminal.get("checkpoint_config")!=m["checkpoint_config"] or not re.fullmatch("[0-9a-f]{64}",terminal["checkpoint_sha256"]) or
            (m["steps_done"]==terminal["steps_done"] and terminal["checkpoint_sha256"]!=a.parent_sha)):
        raise ValueError("parent sidecar and original completed run disagree")
    with a.parent.open("rb") as f:header=f.read(8192).decode("utf8",errors="ignore")
    offset=re.search(r'"config"\s*:\s*',header)
    if not offset or json.JSONDecoder().raw_decode(header[offset.end():])[0]!=lock["model_config"]:
        raise ValueError("actual checkpoint differs from ordinary 20M topology")
    c=lock["six_references"]["C2k"]
    lineage={"checkpoint_sha256":a.parent_sha,"steps_done":m["steps_done"],"finished_parent_run":base.digest(a.parent_run),
             "run_path":str(a.parent_run),"weight_path":str(a.parent),"sidecar_sha256":base.digest(side)}
    if a.parent_sha==c["weight"]:
        if m["steps_done"]!=2000 or terminal["inputs"]!=m["inputs"] or m["inputs"]["init"]["sha256"]!=lock["six_references"]["A"]["weight"]:
            raise ValueError("selected C2k lacks its original run inputs")
        return {**lineage,"matrix":c["matrix"],"matrix_raw":c["raw"],"bridge":lock["C2k_bridge"]}
    expected={s:lock["external"][p.split("/",1)[0]][p.split("/",1)[1]] for s,p,_,_ in lock["source_spec"] if s!="role"}
    expected.update(replay=lock["external"]["a"]["replay/public-info-proof-v2.jsonl"],
                    tool_supplement=lock["external"]["c"]["supplement.jsonl"])
    if (m["steps_done"] not in GATES or m.get("init_sha256")!=c["weight"] or m.get("source_rows_sha256")!=expected or
            m.get("qk_weight") not in (0,.5) or (m["qk_weight"],m["value_identity_weight"]) not in ((0.,0.),(.5,.25)) or
            any(m[k]!=terminal[k] for k in ("input_lock_sha256","init_sha256","source_rows_sha256","qk_weight","value_identity_weight"))):
        raise ValueError("parent is neither the verified E/F arm nor C2k")
    parent_root=a.parent_run.resolve().parent.parent
    original=parent_root/"inputs.json"
    base.require_hash(original,m["input_lock_sha256"])
    ev=parent_root/f"evaluations/step-{m['steps_done']}"
    report=base.read(ev/"report.json")
    if (report["checkpoint_sha256"]!=a.parent_sha or report["input_lock_sha256"]!=m["input_lock_sha256"] or
            report["step"]!=m["steps_done"]):raise ValueError("parent evaluation not attached to this model")
    receipt=base.read(ev/"matrix/completed.json")
    matrix_dir=ev/"matrix"/receipt["attempt"]
    for n in ("raw.jsonl","summary.json"):base.require_hash(matrix_dir/n,receipt["outputs"][n])
    matrix=matrix_raw(matrix_dir,a.a/"matrix/cases.jsonl")
    if matrix!=report["matrix"]:raise ValueError("parent matrix differs from original raw turns")
    dev=report["bridge"]["dev"]
    return {**lineage,"matrix":matrix,"matrix_raw":base.digest(matrix_dir/"raw.jsonl"),"bridge_report":base.digest(ev/"report.json"),
            "bridge":bridge_counts(dev["one"],dev["broken"]["groups"]["degree_changed_and_stable_all6"])}


def validate(a):
    lp=BUNDLE/"g-lock.json";base.require_hash(lp,a.lock_sha);lock=base.read(lp)
    for name,h in lock["local_files"].items():base.require_hash(BUNDLE/name,h)
    for group,files in lock["external"].items():
        for name,h in files.items():base.require_hash(getattr(a,group)/name,h)
    base.require_hash(a.persona,lock["persona_sha256"])
    if any(base.read(a.persona)!=base.read(folder/"persona.json") for folder in (a.role,a.rewire,a.matched)):
        raise ValueError("persona content differs across panel protocols")
    parent=parent_identity(a,lock)
    return lock,{"input_lock_sha256":a.lock_sha,"parent":parent,"paths":{k:str(getattr(a,k)) for k in lock["external"]},
                 "persona":str(a.persona),"batch":120,"source_spec":lock["source_spec"],"gates":list(GATES),
                 "device":"cuda","eval_batch":a.eval_batch,"deployment":False,"runtime_python":base.digest(Path(sys.executable))}


def exposure(record,lock,step,parent_sha):
    specs=lock["source_spec"];counts=record["new_rows_consumed"];sizes=[v[3] for v in specs]
    old=record["inputs"];weights=[v[2] for v in specs]
    if (record["steps_done"]!=step or record["source_weights"]!=weights or sum(weights)!=100 or record["new_rows"]!=sizes or
            record["steps"]!=6000 or record["batch"]!=120 or record.get("deployment") is not False or
            (record["seed"],record["lr"],record["log_every"],record["save_every"])!=(42,.0001,250,1000) or
            (record["replay_rows_per_cap_per_update"],record["supplement_rows_consumed"],record["total_tool_rows_consumed"],
             record["total_replay_rows_consumed"])!=(8,6*step,14*step,54*step) or len(counts)!=len(sizes) or
            any(n<0 or n%2 for n in counts) or sum(counts)!=66*step or old["init"]["sha256"]!=parent_sha or
            old["trainer"]["sha256"]!=lock["local_files"]["g_role_trainer.py"]):
        raise ValueError("actual G training budget or parent mismatch")
    for i,(_,ref,_,n) in enumerate(specs):
        group,file=ref.split("/",1)
        if old[f"new{i}"]["sha256"]!=lock["external"][group][file] or not math.isclose(record["effective_new_epochs"][i],counts[i]/n):
            raise ValueError("actual source SHA or epoch mismatch")
    for field,group,file in (("chat_indices","engine","indices.json"),("chat_plan_lock","engine","lock.json"),
            ("chat_sampler","engine","chat_arithmetic_replay_plan.py"),("replay","a","replay/public-info-proof-v2.jsonl"),
            ("tool_supplement","c","supplement.jsonl"),("torch_train","a","tools/torch_train.py"),("torch_gpt","a","tools/torch_gpt.py")):
        if old[field]["sha256"]!=lock["external"][group][file]:raise ValueError("actual input mismatch: "+field)
    if old["persona"]["sha256"]!=lock["persona_sha256"] or record["targeted_chat_draws"]!={"history":step-step//3,"correction":step//3}:
        raise ValueError("persona or targeted-chat exposure differs")
    by_family={}
    for cell,n in record["supplement_rows_consumed_by_cell"].items():
        family=cell.split("/",1)[0];by_family[family]=by_family.get(family,0)+n
    if len(by_family)!=6 or set(by_family.values())!={step} or set(record["replay_counts"])!=set(base.ABILITIES):
        raise ValueError("supplement or six-task exposure mismatch")
    return {"steps_done":step,"new":{r[0]:{"size":r[3],"consumed":c,"epochs":c/r[3]} for r,c in zip(specs,counts)},
            "six_caps":{cap:{"consumed":8*step,"epochs":8*step/n} for cap,n in record["replay_counts"].items()},
            "six_supplement_families":by_family,"supplement_epochs":record["effective_supplement_epochs"],
            "chat_uniform":7*step,"chat_targeted":record["targeted_chat_draws"],"tool_rows":14*step,"replay_rows":54*step}


def evaluate(a,lock,registry,step,model,record):
    verified=exposure(record,lock,step,registry["parent"]["checkpoint_sha256"])
    base.require_hash(model,record["checkpoint_sha256"])
    base.save(a.out/f"exposure-step-{step}.json",verified)
    if step not in GATES:return []
    path=a.out/f"evaluations/step-{step}"
    path.mkdir(parents=True,exist_ok=True)
    identity={"step":step,"checkpoint_sha256":record["checkpoint_sha256"],"input_lock_sha256":base.digest(a.out/"inputs.json")}
    stamp=path/"identity.json"
    if stamp.exists() and base.read(stamp)!=identity:raise ValueError("attempt to overwrite another checkpoint's gate")
    base.save(stamp,identity)
    import torch
    if torch.cuda.is_available():torch.cuda.empty_cache()
    common=["--model",model,"--device","cuda","--batch-size",a.eval_batch]
    scoring=[*common,"--tools",a.a/"tools","--tokens","32"]
    outfiles=["raw.jsonl","summary.json","inputs.json"]
    mdir=job(a,"matrix",[a.a/"scripts/eval_multihop_matrix.py","eval",*common,"--cases",a.a/"matrix/cases.jsonl",
                         "--persona",a.persona],path,["raw.jsonl","summary.json"])
    matrix=matrix_raw(mdir,a.a/"matrix/cases.jsonl")
    refs={k:v["matrix"] for k,v in lock["six_references"].items()};refs["direct-parent"]=registry["parent"]["matrix"]
    comparisons={k:base.matrix_gate(v,matrix) for k,v in refs.items()}
    failures=[ref+"/"+c for ref,cmp in comparisons.items() for c in cmp["regressions_over_five_points"]]
    base.save(path/"matrix-decision.json",{**identity,"compared":comparisons,"hard_failures":failures,"scored_at":base.now()})
    rdir=job(a,"one-fact",[a.role/"eval_one_fact_name_roles.py",*scoring,"--pack",a.role],path,
             ["inputs.json",*[s+"."+t for s in SPLITS for t in ("raw.jsonl","summary.json")]])
    if base.read(rdir/"inputs.json")["model_sha256"]!=identity["checkpoint_sha256"]:raise ValueError("role evaluation model differs")
    roles={}
    for s,n in zip(SPLITS,(384,120,120)):
        r=base.read(rdir/(s+".summary.json"))
        if r["pairs"]!=n or r["rows"]["all"]["strict_exact_plus_stop"]["n"]!=24*n:raise ValueError("partial role split")
        roles[s]={"rows":r["rows"]["all"],"roles8":r["whole_entity_pairs"]["role-all8"],
                  "by_slot":{k:r["rows"][k]["strict_exact_plus_stop"] for k in ("larger","smaller","left","right","copy_left","copy_right")},
                  "flip_both_orders":{k:r["whole_entity_pairs"]["single-char-flip-both-orders/"+k] for k in ("larger","smaller")}}
    matched=job(a,"matched-name",[a.matched/"eval_matched_binding_names.py","score",*scoring,"--persona",a.matched/"persona.json","--pack",a.matched],path,outfiles)
    rr=job(a,"rewire-h2",[a.rewire/"eval_open_rewire.py",*scoring,"--pack",a.rewire,"--hops","2"],path,outfiles)
    one=job(a,"bridge-one",[BUNDLE/"eval_entity_bridge.py",*scoring,"--persona",a.persona,"--pack",a.bridge,"--split","dev","--stages","one"],path,outfiles)
    degree=job(a,"bridge-degree600",[BUNDLE/"eval_entity_bridge_degree.py",*scoring,"--persona",a.persona,"--pack",a.bridge,"--split","dev"],path,outfiles)
    for where,key in ((matched,"sha256"),(one,"sha256"),(degree,None),(rr,None)):
        obj=base.read(where/"inputs.json");model_hash=(obj[key] if key else obj)["model"]
        if model_hash!=identity["checkpoint_sha256"]:raise ValueError("panel checkpoint identity differs")
    ms=base.read(matched/"summary.json");rw=base.read(rr/"summary.json");es=base.read(one/"summary.json")["stages"]["one"];ds=base.read(degree/"summary.json")
    if (ms["rows"]!=1800 or rw["strict_groups"]["h2/all24-both-cohorts"]["n"]!=120 or es["scenes"]!=100 or
            ds["scenes"]!=100):raise ValueError("incomplete transfer/stability panel")
    stability=bridge_counts(es,ds["groups"]["all"]["degree_changed_and_stable_all6"])
    ref=registry["parent"]["bridge"]
    result={**identity,"matrix":matrix,"matrix_comparisons":comparisons,"hard_failures":failures,"role":roles,
            "matched_name":ms["same_scene_strict"],"rewire":rw["strict_groups"],
            "bridge_stability":{"actual_out_of_100":stability,"direct_parent":ref,"delta_points":{k:v-ref[k] for k,v in stability.items()}},
            "finished_at":base.now(),"deployment":False}
    base.save(path/"report.json",result)
    print(f"gate_finished_at={result['finished_at']} step={step} failures={failures}",flush=True)
    return failures


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("action",choices=("preflight","launch","rescore"))
    for k in ("parent","parent-run","out"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("parent-sha","lock-sha"):p.add_argument("--"+k,required=True)
    for k,default in (("a",A),("role",GPU/"single-fact-role-course-20261202-v2"),("engine",GPU/"single-fact-role-engine-20261202-v1"),
                      ("bridge",A/"course/bridge-v2"),("c",GPU/"char-tools-continuation-20261202-pkg-v2"),("matched",A/"course/matched-binding-ac"),
                      ("rewire",A/"course/open-degree-rewire-v1"),("persona",Path("/root/runs/elementary-20m-runs/persona.json"))):
        p.add_argument("--"+k,type=Path,default=default)
    p.add_argument("--eval-batch",type=int,default=32);a=p.parse_args()
    if a.eval_batch<1:p.error("invalid panel batch")
    for k,v in vars(a).items():
        if isinstance(v,Path):setattr(a,k,v.resolve())
    print(f"preflight_started_at={base.now()} action={a.action}",flush=True)
    lock,identity=validate(a)
    if a.action=="preflight":print(json.dumps(identity,ensure_ascii=False));return
    if a.action=="launch":a.out.mkdir(parents=True,exist_ok=False)
    with base.exclusive(a.out):
        if a.action=="rescore":
            if base.read(a.out/"inputs.json")!=identity:raise ValueError("inputs differ from original run")
            for step in GATES:
                model=a.out/"train"/("candidate.json" if step==6000 else f"candidate.step{step}.json")
                side=Path(str(model)+".meta.json")
                if side.exists():evaluate(a,lock,identity,step,model,base.read(side))
            return
        base.save(a.out/"inputs.json",identity)
        sys.path.insert(0,str(a.engine))
        import g_role_trainer
        args=["--init",a.parent,"--tools",a.a/"tools","--persona",a.persona,"--replay",a.a/"replay/public-info-proof-v2.jsonl",
              "--tool-supplement",a.c/"supplement.jsonl","--chat-replay-plan",a.engine,"--out-dir",a.out/"train",
              "--lr","0.0001","--seed","42","--batch","120","--steps","6000","--log-every","250","--save-every","1000",
              "--weights",",".join(str(v[2]) for v in lock["source_spec"]),"--amp","--device","cuda"]
        for _,ref,_,_ in lock["source_spec"]:args.extend(["--new",get_path(a,ref)])
        sys.argv=[str(BUNDLE/"g_role_trainer.py"),*map(str,args)]
        print(f"training_log={a.out/'training.log'}",flush=True)
        with (a.out/"training.log").open("x",encoding="utf8",buffering=1) as log,redirect_stdout(log),redirect_stderr(log):
            g_role_trainer.main(checkpoint_gate=lambda step,model,rec:evaluate(a,lock,identity,step,model,rec))
        done=base.read(a.out/"train/run.json")
        base.save(a.out/"result.json",{"status":done["status"],"deployment":False,"steps_done":done["steps_done"],
                  "finished_at":done.get("finished_at"),"stopped_at":done.get("stopped_at"),"hard_failures":done.get("gate_failures",[])})
        print(json.dumps(base.read(a.out/"result.json")),flush=True)


if __name__=="__main__":main()
