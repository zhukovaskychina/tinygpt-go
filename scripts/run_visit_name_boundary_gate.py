"""Single-factor training-only name-ending CE on the signed per-visit 144-row run."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import visit_name_boundary_loss as aux


HERE=Path(__file__).resolve().parent
GPU=Path("/root/autodl-tmp")
VISIT_LOCK="3df7696f1b29fab8d403ed2700d84845b9762614308cf8b846882d566b6f0d71"
WORKER_LOCK="2e9ce7cd3d91ae6ae1e1795da86a2f37d48952cd49b0408b7776d2665e7e40c1"
BOUNDARY_FILES="63931f6ed61bc308100177da1108dd2ccba029493c6f0cde59a5854a85f7209b"


def read(path):
    return json.loads(path.read_bytes())


def check_lock(root,filename,want):
    path=root/filename
    aux.require(aux.sha(path)==want,"changed external registration: "+str(path))
    doc=read(path)
    for name,sha in doc.get("files",doc).items():
        ph=(root/name).resolve()
        aux.require(ph.is_relative_to(root.resolve()) and aux.sha(ph)==sha,"changed signed member: "+name)
    return doc


def trace(course,nodes):
    applied=aux.Applied(course,.25)
    result={}
    for step in range(1,max(nodes)+1):
        applied.commit(step,course.ids(step))
        if step in nodes:
            result[str(step)]=applied.snapshot()
    return result


def audit(args):
    own=check_lock(HERE,"boundary-engine-lock.json",args.boundary_lock)
    check_lock(args.visit_engine,"visit-lock.json",VISIT_LOCK)
    check_lock(args.worker_engine,"premise-lock.json",WORKER_LOCK)
    check_lock(args.boundary_pack,"files.json",BOUNDARY_FILES)
    course=aux.Course(args.boundary_pack/"train.jsonl")
    aux.require(trace(course,(256,1000,3000,6000))==own["draws"],"invalid pre-registered train row schedule")
    return own,course


def score_boundary(a,model,step,visit_report,pack):
    base=a.out/"name-ending-gates"/f"step-{step}"
    base.mkdir(parents=True,exist_ok=True)
    source=pack/"dev-novel.jsonl"
    identity=dict(model=aux.sha(model),cases=aux.sha(source),native_gate_sha256=aux.sha(a.out/f"evaluations/step-{step}/visit-gate.json"))
    aux.require(identity["model"]==visit_report["identity"]["checkpoint_sha256"],"native gate scored a different checkpoint")
    def summarize(node):
        raw=node/"native/dev-novel.raw.jsonl"
        pairs=node/"paired/pairs.jsonl"
        result=read(node/"paired/summary.json")
        info=read(node/"native/inputs.json")
        aux.require(info["greedy"] and info["tokens"]==32 and info["limit_pairs"]==0 and
                    identity["model"]==info["model_sha256"]==result["model_sha256"] and
                    result["cases_sha256"]==identity["cases"] and result["raw_scoring_sha256"]==aux.sha(raw) and
                    result["paired_raw_sha256"]==aux.sha(pairs),"native boundary receipt mismatch")
        families=defaultdict(list)
        cells=defaultdict(list)
        for r in map(json.loads,pairs.read_bytes().splitlines()):
            families[r["family"]].append(r["both_free"])
            cells[f"{r['change']}/{r['task']}/{r['short_length']}"].append(r["both_free"])
        stops=Counter(r["finish_reason"] for r in map(json.loads,raw.read_bytes().splitlines()))
        aux.require(sum(stops.values())==4608 and len(families)==96 and all(len(v)==24 for v in families.values()),"incomplete boundary panel")
        aux.require(len(cells)==12 and all(len(v)==192 for v in cells.values()),"incomplete comparison strata")
        return dict(identity=identity,raw_sha256=result["raw_scoring_sha256"],paired_sha256=result["paired_raw_sha256"],
                    all48=[sum(all(v) for v in families.values()),96],stops=dict(stops),max_ce_diff=result["max_boundary_ce_abs_difference"],
                    cells={k:[sum(v),len(v)] for k,v in cells.items()})
    for old in sorted(base.glob("attempt-*")):
        if (old/"complete.json").exists():
            out=read(old/"complete.json")
            aux.require(summarize(old)==out,"changed completed boundary gate")
            return out
    dest=base/f"attempt-{len(list(base.glob('attempt-*')))+1}"
    dest.mkdir()
    cmds=[[pack/"eval_one_fact_name_roles.py","--model",model,"--tools",a.a/"tools",
           "--pack",pack,"--splits","dev-novel","--device",a.device,"--tokens","32","--batch-size","32","--out",dest/"native"],
          [HERE/"score_name_end_boundary.py","--model",model,"--tools",a.a/"tools","--pack",pack,
           "--device",a.device,"--native",dest/"native","--out",dest/"paired"]]
    with (dest/"metrics.log").open("x") as log:
        for cmd in cmds:
            subprocess.run([sys.executable,"-u",*map(str,cmd)],check=True,stdout=log,stderr=subprocess.STDOUT)
    report=summarize(dest)
    (dest/"complete.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    return report


def main():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument("--boundary-lock",required=True)
    p.add_argument("--boundary-weight",type=float,choices=(0.,.25),required=True)
    p.add_argument("--boundary-pack",type=Path,required=True)
    p.add_argument("--visit-engine",type=Path,default=GPU/"per-visit-renamed-triad-engine-20261202-v1")
    p.add_argument("--worker-engine",type=Path,default=GPU/"per-visit-premise-first-ce-engine-20261202-v1")
    own,rest=p.parse_known_args()
    lock,course=audit(own)
    if rest==["verify-inputs"]:
        print(json.dumps(dict(training_started=False,weight=own.boundary_weight,registered=lock["draws"])),flush=True)
        return
    sys.path[:0]=[str(own.visit_engine),str(own.worker_engine)]
    import run_visit_triad_gate as control
    with patch.object(sys,"argv",[sys.argv[0],*rest]):
        a0=control.cli()
    aux.require(a0.rename==1 and a0.lock_sha==VISIT_LOCK,"requires original 144-row visit-renamed comparator")
    register=control.checked
    with ExitStack() as stack:
        def extended(options):
            a,h,gl,reg,kl,eligible,proof,serial=register(options)
            reg.update(schema="per-visit-name-end-next-token-v1",extra_objective=own.boundary_weight,
                       boundary_engine_sha256=own.boundary_lock,boundary_train_sha256=aux.TRAIN_SHA,
                       boundary_eval_files_sha256=BOUNDARY_FILES,extra_readouts=4 if own.boundary_weight else 0,
                       extra_native_ce_rows=0,premise_auxiliary=False)
            reg["settings"]["boundary_weight"]=own.boundary_weight
            # The previously signed worker exposes its optional CE via these slots.
            # Swap only its objective provider. The native objectives, teachers, optimizer and resume path remain in that worker.
            import train_visit_triad_segment as original
            import train_visit_premise_segment as worker
            import visit_triad_evaluation as panels
            aux.require(Path(worker.__file__).resolve()==(own.worker_engine/"train_visit_premise_segment.py").resolve() and
                        Path(original.__file__).resolve()==(own.visit_engine/"train_visit_triad_segment.py").resolve(),
                        "optimizer worker came from an unsigned module path")
            a.premise_weight=own.boundary_weight
            a.premise_course=course
            native_gate=panels.evaluate
            def evaluate(a,h,gl,reg,kl,step,ck,side):
                if step:
                    ledger=aux.Applied(course,own.boundary_weight)
                    ledger.restore(step,side["applied_premises"])
                    if own.boundary_weight:
                        aux.require(ledger.snapshot()==lock["draws"][str(step)],"boundary exposure mismatch")
                    else:
                        aux.require(side["last_unweighted_premise_first_ce"] is None,"zero arm executed side loss")
                result=native_gate(a,h,gl,reg,kl,step,ck,side)
                receipt=score_boundary(a,ck,step,result,own.boundary_pack)
                print(f"step={step} boundary_all48={receipt['all48']} name_ending_weight={own.boundary_weight}",flush=True)
                return result
            stack.enter_context(patch.object(worker,"premises",aux))
            stack.enter_context(patch.object(original,"fit",worker.fit))
            stack.enter_context(patch.object(panels,"evaluate",evaluate))
            if options.action=="preflight":
                print(json.dumps({"boundary_weight":own.boundary_weight,"native_batch":144,
                                  "boundary_readouts":reg["extra_readouts"],"boundary_gates":sorted(lock["draws"]),
                                  "source":aux.TRAIN_SHA,"training_started":False}),flush=True)
            return a,h,gl,reg,kl,eligible,proof,serial
        stack.enter_context(patch.object(control,"cli",lambda:a0))
        stack.enter_context(patch.object(control,"checked",extended))
        stack.enter_context(patch.object(control,"__file__",str(Path(__file__).resolve())))
        # The signed controller forwards all arguments after the action to segment subprocesses.
        forwarded=[*rest[1:],"--boundary-lock",own.boundary_lock,"--boundary-weight",str(own.boundary_weight),
                   "--boundary-pack",str(own.boundary_pack),"--visit-engine",str(own.visit_engine),"--worker-engine",str(own.worker_engine)]
        stack.enter_context(patch.object(sys,"argv",[str(Path(__file__).resolve()),rest[0],*forwarded]))
        control.main()


if __name__=="__main__":
    main()
