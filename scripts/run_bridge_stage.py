"""Bounded single-checkpoint bridge continuation with synchronous snapshot gates and raw evidence."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

import run_char_identity_continuation as base
import bridge_step0
from train_bridge_quotas import FOCUS,KEEP,train,validate_quotas

BUNDLE=Path(__file__).resolve().parent
KNOWN_A="680a14536608ccec7b19dd346351e3ea6964f42509d16e69436a7de05e02eac4"


def integers(text):
    return [int(x) for x in text.split(",")]


def floors(specs):
    result={}
    for s in specs:
        key,rate=s.rsplit("=",1)
        parts=key.split("/")
        val=float(rate)
        if (len(parts)!=3 or parts[0] not in ("fit","dev") or parts[1] not in FOCUS or
                not re.fullmatch(r"[a-zA-Z0-9_]+",parts[2]) or key in result or not 0<=val<=1):
            raise ValueError("floor must be split/stage/group=rate in [0,1]")
        result[key]=val
    return result


def check_c(p,expected,lock,parent_record=None):
    base.require_hash(p,expected)
    side=Path(str(p)+".meta.json")
    m=base.read(side)
    with p.open("rb") as f:
        header=f.read(8192).decode("utf8",errors="ignore")
    config_key=re.search(r'"config"\s*:\s*',header)
    if not config_key or json.JSONDecoder().raw_decode(header[config_key.end():])[0]!=lock["model_config"]:
        raise ValueError("C serialized checkpoint configuration differs")
    if (m.get("checkpoint_sha256")!=expected or m.get("deployment") is not False or
            m["inputs"]["init"]["sha256"]!=KNOWN_A or m["checkpoint_config"]!=lock["model_config"] or
            m["inputs"]["trainer"]["sha256"]!=lock["bundle"]["train_char_identity_tools.py"] or
            m["inputs"]["persona"]["sha256"]!=lock["persona_sha256"] or
            any(m["inputs"][n]["sha256"]!=lock["a"]["tools/"+n+".py"] for n in ("torch_gpt","torch_train")) or
            (m["batch"],m["steps"],m["seed"],m["lr"])!=(120,10000,42,.0001) or
            m["inputs"]["replay"]["sha256"]!=lock["approved_enhanced_replay_sha256"] or
            m["inputs"]["tool_supplement"]["sha256"]!=lock["bundle"]["supplement.jsonl"] or
            m["steps_done"]<=0 or not m.get("selected_at") or m["total_replay_rows_consumed"]!=54*m["steps_done"]):
        raise ValueError("C checkpoint/sidecar/trainer lineage mismatch")
    expected_sources=[*(lock["bundle"][f"train-{s}.jsonl"] for s in base.CHAR_STAGES),*(lock["a"][p] for p in base.OLD_NEW)]
    if [m["inputs"][f"new{i}"]["sha256"] for i in range(8)]!=expected_sources:
        raise ValueError("C checkpoint source corpus differs")
    root=parent_record or p.parent/"run.json"
    is_final=m.get("status")=="finished" and m["steps_done"]==m["steps"] and bool(m.get("finished_at"))
    if not is_final and not (0<m["steps_done"]<m["steps"] and root.is_file()):
        raise ValueError("intermediate C checkpoint requires its original parent run.json")
    parent={}
    if root.is_file():
        record=base.read(root)
        if (record["inputs"]!=m["inputs"] or record["steps"]!=m["steps"] or record["started_at"]!=m["started_at"] or
                record.get("status")!="finished" or not record.get("finished_at") or
                record["steps_done"]!=record["steps"] or record["steps_done"]<m["steps_done"] or
                (is_final and record["checkpoint_sha256"]!=expected)):
            raise ValueError("C parent terminal record disagrees with the selected snapshot")
        parent={"path":str(root),"sha256":base.digest(root),"terminal_weight_sha256":record["checkpoint_sha256"],
                "finished_at":record["finished_at"],"steps_done":record["steps_done"]}
    elif is_final:
        parent={"path":str(side),"sha256":base.digest(side),"terminal_weight_sha256":expected,
                "finished_at":m["finished_at"],"steps_done":m["steps_done"]}
    return {"sha256":expected,"step":m["steps_done"],"sidecar_sha256":base.digest(side),"path":str(p),
            "is_terminal":is_final,"selected_at":m["selected_at"],"parent_terminal":parent}


def preflight(a):
    if a.steps<1 or not 0<a.lr or not math.isfinite(a.lr) or any(not math.isfinite(k) or k<0 for k in (a.qk,a.value)):
        raise ValueError("invalid training budget or loss coefficients")
    if not (1<=a.log_every<=500 and a.save_every>0 and a.cpu_threads>0 and a.eval_batch>0):
        raise ValueError("invalid logging/checkpoint/evaluation settings")
    if not a.gates or a.gates!=sorted(set(a.gates)) or a.gates[-1]!=a.steps or a.gates[0]<1:
        raise ValueError("gates must increase and end at the configured final step")
    validate_quotas(a.focus_quotas,a.keep_quotas)
    lock=base.read(BUNDLE/"c-references.json")
    tool_lock=base.read(BUNDLE/"packet.json")
    for k,v in tool_lock["files"].items():
        base.require_hash(BUNDLE/k,v)
    base.require_hash(a.bridge_lock,a.bridge_lock_sha)
    bridge=base.read(a.bridge_lock)
    if bridge["schema"]!="bridge-training-inputs-v1" or bridge["reservation"]["matched_reserved_names"]!=0:
        raise ValueError("missing frozen bridge input reservation audit")
    for k,h in bridge["files"].items():
        base.require_hash(a.bridge/k,h)
    for k,h in bridge["scorer_files"].items():
        base.require_hash(a.bridge_scorer.parent/k,h)
    if a.bridge_scorer.name!=bridge["scorer"]:
        raise ValueError("unlocked bridge evaluator")
    for k,h in lock["a"].items():
        if (k in (*base.OLD_NEW,"tools/torch_gpt.py","tools/torch_train.py","raw/matrix-run1/summary.json",
                "scripts/evaluate_elementary.py","scripts/eval_multihop_matrix.py","matrix/cases.jsonl") or
                k.startswith("course/fit-")):
            base.require_hash(a.a/k,h)
    for k,h in lock["char"].items():
        base.require_hash(a.char/k,h)
    for k in (*[f"train-{s}.jsonl" for s in base.CHAR_STAGES],"supplement.jsonl"):
        base.require_hash(a.c_pkg/k,lock["bundle"][k])
    base.require_hash(a.persona,lock["persona_sha256"])
    base.require_hash(a.replay,lock["approved_enhanced_replay_sha256"])
    c=check_c(a.init,a.expected_sha,lock,a.c_run_record)
    if (a.reuse_step0 is None)!=(a.reuse_step0_sha is None):
        raise ValueError("both --reuse-step0 and --reuse-step0-sha are required together")
    paths=[*(a.bridge/f"train-{s}.jsonl" for s in FOCUS),*(a.c_pkg/f"train-{s}.jsonl" for s in base.CHAR_STAGES),
           *(a.a/f for f in base.OLD_NEW)]
    return {"schema":"bridge-stage-run-v1","deployment":False,"c":c,"new_paths":list(map(str,paths)),
            "training_hashes":{**{n:base.digest(p) for n,p in zip((*FOCUS,*KEEP),paths,strict=True)},
            "replay":lock["approved_enhanced_replay_sha256"],"tool_supplement":lock["bundle"]["supplement.jsonl"]},
            "bridge_lock_sha256":a.bridge_lock_sha,"packet_sha256":base.digest(BUNDLE/"packet.json"),
            "bridge_lock_path":str(a.bridge_lock),"python_sha256":base.digest(Path(sys.executable)),
            "options":{k:v for k,v in vars(a).items() if not isinstance(v,Path) and k not in ("action",)},
            "floors":floors(a.floor),"matrix_cases":lock["a"]["matrix/cases.jsonl"]}


def job(a,name,cmd,out,required):
    # A unique attempt keeps incomplete evidence available and can retry scoring only.
    node=out/name
    node.mkdir(parents=True,exist_ok=True)
    stamp=node/"completed.json"
    if stamp.exists():
        result=base.read(stamp)
        for rel,h in result["outputs"].items():
            base.require_hash(node/result["attempt"]/rel,h)
        return node/result["attempt"]
    attempt="attempt-"+str(1+len(list(node.glob("*.log"))))
    target=node/attempt
    env={**os.environ,"PYTHONPATH":os.pathsep.join([str(a.a/"tools"),str(a.a/"scripts"),os.environ.get("PYTHONPATH","")]),
            "PYTHONDONTWRITEBYTECODE":"1"}
    print(f"gate_panel={name} started_at={base.now()} log={node/(attempt+'.log')}",flush=True)
    with (node/(attempt+".log")).open("x",encoding="utf8") as log:
        subprocess.run([sys.executable,"-u",*map(str,cmd),"--out",str(target)],stdout=log,stderr=subprocess.STDOUT,env=env,check=True)
    stamp_data={"attempt":attempt,"outputs":{n:base.digest(target/n) for n in required}}
    base.save(stamp,stamp_data)
    return target


def matrix_raw(path,cases):
    raw=base.read(path/"summary.json")
    rows=[json.loads(s) for s in (path/"raw.jsonl").read_bytes().splitlines()]
    wanted={(r["ability"],r["line"],i):m["content"] for r in map(json.loads,cases.read_bytes().splitlines())
            for i,m in enumerate(r["messages"]) if m["role"]=="assistant"}
    actual={(r["ability"],r["line"],r["turn"]):r["target"] for r in rows}
    if len(actual)!=len(rows) or actual!=wanted:
        raise ValueError("matrix output does not exactly cover every frozen case and target turn")
    for cap in base.ABILITIES:
        ids={}
        for r in rows:
            if r["ability"]==cap:
                ids.setdefault(r["line"],[]).append(r["ok"])
        if len(ids)!=100 or raw[cap]["cases"]!=100 or raw[cap]["cases_correct"]!=sum(all(v) for v in ids.values()):
            raise ValueError("incomplete or inconsistent six-capability matrix")
    return raw


def evaluate(a,reg,step,model,record):
    path=a.out/"evaluations"/f"step-{step}"
    path.mkdir(parents=True,exist_ok=True)
    h=base.digest(model)
    if h!=record["checkpoint_sha256"]:
        raise ValueError("evaluation weight does not match checkpoint sidecar")
    stamp={"checkpoint_sha256":h,"input_lock_sha256":base.digest(a.out/"inputs.json"),"step":step}
    if (path/"identity.json").exists():
        if base.read(path/"identity.json")!=stamp:
            raise ValueError("attempted to rescore a different weight at the same step")
    else:
        base.save(path/"identity.json",stamp)
    common=["--model",model,"--persona",a.persona,"--device",a.device,"--batch-size",a.eval_batch]
    matrix_dir=job(a,"matrix",[a.a/"scripts/eval_multihop_matrix.py","eval",*common,"--cases",a.a/"matrix/cases.jsonl"],path,["summary.json","raw.jsonl"])
    scores=matrix_raw(matrix_dir,a.a/"matrix/cases.jsonl")
    run1=base.read(a.a/"raw/matrix-run1/summary.json")
    ancestor=base.read(BUNDLE/"a-matrix.json")
    if ancestor["cases_sha256"]!=reg["matrix_cases"] or ancestor["checkpoint_sha256"]!=KNOWN_A:
        raise ValueError("A reference matrix has incompatible frozen cases or weight identity")
    c=base.read(a.out/"evaluations/step-0/report.json")["matrix"] if step else scores
    cmp={name:base.matrix_gate(v,scores) for name,v in (("C",c),("A",ancestor["matrix"]),("run1",run1))}
    failures=[name+"/"+cap for name,v in cmp.items() for cap in v["regressions_over_five_points"]]
    stages={}
    for split in ("fit","dev"):
        d=job(a,split,[a.bridge_scorer,*common,"--tools",a.a/"tools","--tokens","32","--pack",a.bridge,"--split",split],path,["summary.json","raw.jsonl","inputs.json"])
        result=base.read(d/"summary.json")["stages"]
        if set(result)!=set(FOCUS) or any(v["scenes"]!=100 for v in result.values()):
            raise ValueError("bridge gate requires every frozen 100-scene stratum")
        stages[split]=result
    for key,minimum in reg["floors"].items():
        split,stage,metric=key.split("/")
        val=stages[split][stage]["groups"][metric]
        if val["n"]!=100:
            raise ValueError("requested bridge group floor does not cover 100 scenes: "+key)
        if val["rate"]<minimum:
            failures.append(key)
    char_dir=job(a,"char-dev",[a.char/"eval_char_identity_course.py",*common,"--tools",a.a/"tools",
            "--pack",a.char/"pack","--audit",a.char/"audit.json","--split","dev","--seed","2026120202","--scenes-per-stratum","40",
            "--frozen-draw",a.char/"frozen-draw.json","--tokens","32"],path,["summary.json","raw.jsonl"])
    fit_stages=("binding","hops1","hops2","partner")
    old_dir=job(a,"original-fit",[a.a/"course/fit-tools/eval_mixed_train_fit.py","eval",*common,"--tools",a.a/"tools",
            "--stages",*fit_stages,"--selection",a.a/"course/fit-cases","--tokens","32"],path,
            [f"{s}.{f}" for s in fit_stages for f in ("raw.jsonl","summary.json")])
    prior={s:base.read(old_dir/f"{s}.summary.json")["all"] for s in fit_stages}
    report={**stamp,"matrix":scores,"matrix_comparison":cmp,"bridge":stages,"old_train_fit":prior,
            "char_dev_groups":base.read(char_dir/"summary.json")["whole_groups"],"failures":failures}
    base.save(path/"report.json",report)
    done=sorted((base.read(f) for f in (a.out/"evaluations").glob("step-*/report.json")),key=lambda r:r["step"])
    curve=[{"step":r["step"],"sha256":r["checkpoint_sha256"],"failures":r["failures"],
            "matrix":{k:v["cases_correct"] for k,v in r["matrix"].items()},
            "bridge":{f"{split}/{st}":{"strict":v["all"]["strict_exact_and_stop"],"all3_base":v["groups"]["all3_base"],
                    "roles_both_base":v["groups"]["roles_both_base"]} for split,sets in r["bridge"].items() for st,v in sets.items()},
            "old_train_fit":{k:v["strict_exact_and_stop"] for k,v in r["old_train_fit"].items()},"char_dev":r["char_dev_groups"]}
           for r in done]
    base.save(a.out/"learning-curve.json",curve)
    print(f"gate step={step} failures={','.join(failures) or 'none'}",flush=True)
    return failures


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("preflight","launch","rescore"))
    for field in ("a","c-pkg","char","bridge","bridge-scorer","bridge-lock","replay","init","persona","out"):
        p.add_argument("--"+field,type=lambda v:Path(v).resolve(),required=True)
    p.add_argument("--expected-sha",required=True)
    p.add_argument("--c-run-record",type=lambda v:Path(v).resolve(),help="original C training run.json, required for a relocated intermediate snapshot")
    p.add_argument("--bridge-lock-sha",required=True)
    p.add_argument("--reuse-step0",type=lambda v:Path(v).resolve(),help="origin completed E run, baseline only")
    p.add_argument("--reuse-step0-sha",help="fingerprint from bridge_step0.py on that run")
    p.add_argument("--steps",type=int,default=6000)
    p.add_argument("--gates",type=integers,default=[2000,6000])
    p.add_argument("--focus-quotas",type=integers,default=[12]*4)
    p.add_argument("--keep-quotas",type=integers,default=[4,2,2,2,2,2,2,2])
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--lr",type=float,default=.0001)
    p.add_argument("--qk",type=float,default=0.)
    p.add_argument("--value",type=float,default=0.)
    p.add_argument("--log-every",type=int,default=250)
    p.add_argument("--save-every",type=int,default=1000)
    p.add_argument("--gate-action",choices=("report","stop"),default="stop")
    p.add_argument("--floor",action="append",default=[])
    p.add_argument("--device",choices=("cpu","cuda"),default="cuda")
    p.add_argument("--cpu-threads",type=int,default=4)
    p.add_argument("--eval-batch",type=int,default=16)
    a=p.parse_args()
    print(f"preflight_started_at={base.now()}",flush=True)
    reg=preflight(a)
    if a.action=="preflight":
        print(json.dumps(reg,ensure_ascii=False));return
    if a.action=="launch":
        a.out.mkdir(parents=True,exist_ok=False)
    with base.exclusive(a.out):
        if a.action=="launch":
            base.save(a.out/"inputs.json",reg)
            if a.reuse_step0 is not None:
                bridge_step0.materialize(a.reuse_step0,a.out/"evaluations/step-0",reg,a.reuse_step0_sha)
        elif base.read(a.out/"inputs.json")!=reg:
            raise ValueError("rescore inputs differ from original contract")
        eval_at=lambda n,p,m:evaluate(a,reg,n,p,m)
        eval_at(0,a.init,{"checkpoint_sha256":reg["c"]["sha256"]})
        if a.action=="launch":
            train(a,reg,eval_at)
        else:
            for n in a.gates:
                f=a.out/"train"/("candidate.json" if n==a.steps else f"candidate.step{n}.json")
                if (m:=Path(str(f)+".meta.json")).exists():
                    eval_at(n,f,base.read(m))


if __name__=="__main__":
    main()
