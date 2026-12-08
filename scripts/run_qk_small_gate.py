"""Run the original S1024 small-course recipe with a preregistered optional query identity term."""
import argparse
from contextlib import redirect_stderr,redirect_stdout
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE="/root/autodl-tmp/anchored-S-plus-small-graph-144-engine-20261202-v1"
DEGREE="/root/autodl-tmp/equal-degree-transfer-from-two-courses-20261202-v1/pack"


def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def load(p):
    return json.loads(Path(p).read_bytes())


def check(ok,why):
    if not ok:
        raise ValueError(why)


def checked(folder,files):
    for n,digest in files.items():
        p=Path(n)
        check(not p.is_absolute() and ".." not in p.parts and sha(folder/p)==digest,"frozen input differs: "+n)


def checkpoints(a,h,base,gl,reg,kl,n,ck,side):
    # Run all inherited panels and keep their original stop decision; both additional reports are observational.
    failures=base.score(a,h,gl,reg,kl,n,ck,side)
    root=a.out/f"evaluations/step-{n}"
    check(sha(ck)==side["checkpoint_sha256"],"candidate differs from original gate")
    args=["--model",ck,"--tools",a.a/"tools","--persona",a.persona,"--pack",a.equal,
          "--device",a.extra_device,"--batch-size",a.extra_batch]
    head=h.job(a,"equal-degree-fixed-name-head",[HERE/"score_fixed_query_name_head.py",*args],root,h.RAW)
    degree=h.job(a,"equal-degree-free",[a.equal/"score_equal_degree_triad.py",*args,"--split","open"],root,h.RAW)
    reports={}
    for k,p in (("fixed_name_head",head),("equal_degree_open_with_shams",degree)):
        inp=load(p/"inputs.json")
        s=load(p/"summary.json")
        check(inp["model"]==side["checkpoint_sha256"] and inp["full_panel"] and s["full_panel"] and
              inp["manifest"]==sha(a.equal/"manifest.json") and s["raw_sha256"]==sha(p/"raw.jsonl"),"unrelated additional panel")
        if k=="fixed_name_head":
            check(inp["fixed_layer_zero_based"]==3 and inp["fixed_head_zero_based"]==8 and s["groups"]["all"]["anchors"]==1920,
                  "changed fixed-head panel")
            metrics=s["groups"]
        else:
            check((s["scenes"],s["rows"])==(80,1440) and inp["cases"]["open-sham.jsonl"]==sha(a.equal/"open-sham.jsonl"),
                  "missing equal degree scenes or shams")
            metrics={"groups":s["groups"],"rows":s["token_scores"]}
        reports[k]=dict(raw_sha256=s["raw_sha256"],summary_sha256=sha(p/"summary.json"),metrics=metrics)
    h.save(root/"query-name-qk-report.json",dict(deployment=False,step=n,checkpoint_sha256=side["checkpoint_sha256"],
           original_gate_sha256=sha(root/"small-graph-report.json"),original_hard_failures=failures,extra=reports))
    return failures


def main():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument("--plain-engine",type=Path,default=Path(BASE))
    p.add_argument("--equal",type=Path,default=Path(DEGREE))
    p.add_argument("--qk-lock-sha",required=True)
    p.add_argument("--qk-weight",type=float,choices=(0.,.10),default=.10)
    p.add_argument("--extra-panel-device",choices=("cpu","cuda"))
    p.add_argument("--extra-panel-batch",type=int,default=8)
    own,other=p.parse_known_args()
    sys.argv[1:]=other
    old=own.plain_engine.resolve()
    equal=own.equal.resolve()
    check(sha(HERE/"qk-lock.json")==own.qk_lock_sha,"unregistered Q/K engine")
    lock=load(HERE/"qk-lock.json")
    checked(HERE,lock["files"])
    check(sha(old/"triad-study-lock.json")==lock["plain_engine_lock"],"wrong plain trainer release")
    check(sha(equal/"files.json")==lock["equal_degree_lock"],"wrong equal-degree release")
    checked(equal,load(equal/"files.json")["files"])
    sys.path.insert(0,str(old))
    import run_small_graph_gate as base
    a=base.config()
    a.equal=equal
    a.extra_device=own.extra_panel_device or a.device
    a.extra_batch=own.extra_panel_batch
    check(0<a.extra_batch<=32 and a.graph_plan=="triad-only","unsupported panel batch or course")
    sys.path.insert(0,str(a.h))
    import run_h_scene_gate as h
    gl,reg,kl,eligible,proof=base.register(a,h)
    reference=load(HERE/"plain-registration.json")
    check(reg==reference,"the inherited native registration differs from the real original S1024 triad-only run")
    check(lock["sampler"]==sha(old/"sampler-small-144.json") and sha(a.triad/"train.jsonl")==lock["triad_train"],
          "training schedule or corpus changed")
    check(sha(a.a/"tools/torch_gpt.py")==lock["model_implementation"] and sha(a.a/"tools/torch_train.py")==lock["row_encoding"],
          "native model or training encoder changed")
    reg.update(schema="s144-query-name-qk-identity-v1",query_name_qk=dict(weight=own.qk_weight,
        layer_zero_based=3,head_zero_based=8,selection_source="144 training rows, prompt only",calibration_sha256=lock["calibration"],
        train_rows_each_update=24,supervised_names_each_update=48 if own.qk_weight else 0,
        normalization="mean per occurrence within entity, row mean over its two queried names, sum/24 across microbatches",
        qk_lock=own.qk_lock_sha,reference_registration_sha256=sha(HERE/"plain-registration.json"),
        equal_degree_release_sha256=lock["equal_degree_lock"],extra_evaluation_device=a.extra_device,extra_evaluation_batch=a.extra_batch))
    if a.action=="preflight":
        print(json.dumps(reg,ensure_ascii=False))
        return
    a.out.mkdir(parents=True,exist_ok=False)
    with h.exclusive(a.out):
        h.save(a.out/"inputs.json",reg)
        with (a.out/"training.log").open("x",encoding="utf8",buffering=1) as log,redirect_stdout(log),redirect_stderr(log):
            zero=checkpoints(a,h,base,gl,reg,kl,0,a.parent,{"checkpoint_sha256":a.parent_sha})
            if zero:
                stopped=h.now()
                h.save(a.out/"result.json",dict(deployment=False,status="parent-gate-stopped",gate_failures=zero,step=0,
                                               steps_done=0,stopped_at=stopped,checkpoint_sha256=a.parent_sha))
                print(f"stopped_at={stopped} step=0 failures={zero}",flush=True)
                return
            from qk_small_training import fit
            result=fit(a,reg,eligible,lambda n,p,s:checkpoints(a,h,base,gl,reg,kl,n,p,s),h,proof)
        h.save(a.out/"result.json",{k:result.get(k) for k in ("deployment","status","steps_done","checkpoint_sha256",
                                                              "gate_failures","finished_at","stopped_at")})


if __name__=="__main__":
    main()
