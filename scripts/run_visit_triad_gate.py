"""Run the source-verified single-factor, fresh-name-per-presentation triad comparison."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


HERE=Path(__file__).resolve().parent
GPU=Path("/root/autodl-tmp")
S=GPU/"anchored-role-repair-S-20261202-v1"
S_SHA="8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b"
SMALL_LOCK="6f0fd6c36a4ae6a64404510f3e604a6322dcd68e3714daa4f3d7550b7c8f8ad7"
ANCHORED_LOCK="86d71ba0dd5e6c3c104b48eab70563f346c0a42ef0f3e2b95513f93d15ac3d16"
K_LOCK="3593eff8e6e7cf8abf4e7f0daa3ae5baea942ea4b571f92c7749dda938cbac33"
REPLAY_LOCK="17fb39cc5c729289305aacf293f60cdfb339b4a7e7f2d6d9553ac18194c4abd0"
GATES=(0,256,1000,3000,6000)


def digest(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()


def cli():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("preflight","train","_segment"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--lock-sha",required=True)
    p.add_argument("--base-engine",type=Path,default=GPU/"anchored-S-plus-small-graph-144-engine-20261202-v1")
    p.add_argument("--recovery-engine",type=Path,default=GPU/"anchored-graph-exact-replay-engine-20261202-v3")
    p.add_argument("--visits",type=Path,default=GPU/"small-triad-visit-renamed-course-20261202-v1")
    p.add_argument("--rename",type=int,choices=(0,1),default=1,help="1 uses the registered same-length visit names; 0 retains the fixed baseline")
    p.add_argument("--resume",action="store_true")
    p.add_argument("--from-step",type=int,choices=GATES[:-1],default=0)
    return p.parse_args()


def checked(a0):
    if digest(HERE/"visit-lock.json")!=a0.lock_sha:raise ValueError("changed study lock")
    lock=json.loads((HERE/"visit-lock.json").read_bytes())
    for key,want in lock["files"].items():
        if Path(key).name!=key or digest(HERE/key)!=want:raise ValueError("changed study member: "+key)
    if digest(a0.recovery_engine/"files.json")!=REPLAY_LOCK or digest(a0.base_engine/"triad-study-lock.json")!=SMALL_LOCK:
        raise ValueError("frozen numerical or recovery engine changed")
    for name,want in json.loads((a0.recovery_engine/"files.json").read_bytes())["files"].items():
        if Path(name).name!=name or digest(a0.recovery_engine/name)!=want:raise ValueError("changed serial recovery member")
    sys.path[0:0]=[str(HERE),str(a0.base_engine),str(a0.recovery_engine)]
    import run_small_graph_gate as baseline
    import run_anchored_graph_replay as serial
    from visit_triad_course import VisitIndex
    real=["train","--parent-kind","S","--parent",str(S/"train/candidate.json"),"--parent-run",str(S/"train/run.json"),
          "--parent-sha",S_SHA,"--out",str(a0.out),"--triad-study-lock-sha",SMALL_LOCK,
          "--study-lock-sha",ANCHORED_LOCK,"--lock-sha",K_LOCK,"--graph-plan","triad-only"]
    sys.argv=[str(a0.base_engine/"run_small_graph_gate.py"),*real]
    a=baseline.config();sys.path.insert(0,str(a.h));import run_h_scene_gate as h
    gl,reg,kl,eligible,proof=baseline.register(a,h)
    a.control_proof=proof
    a.visits=a0.visits.resolve();a.rename=a0.rename;a.memory_floor=12500;a.memory_wait=600
    for name,want in lock["visit_files"].items():serial.require(digest(a.visits/name)==want,"changed physical dataset "+name)
    a.visit_index=VisitIndex(a.visits,a.triad)
    a.visit_proof=serial.load(HERE/"visit-sampler.json")
    a.visit_index.validate_schedule(a.triad,a.visit_proof)
    original=reg["source_sha256"]["triad"]
    if a.rename:
        reg["sources"]["triad"]=str(a.visits/"train.jsonl")
        reg["source_sha256"]["triad"]=lock["visit_files"]["train.jsonl"]
    reg.update(schema="triad-per-visit-native-144-v1",original_triad_sha256=original,visit_lock_sha256=a0.lock_sha,
               per_visit_names=bool(a.rename),visit_files=lock["visit_files"],held_gate_panel="original open",
               prospective_consumed_panel="first actual visits of the original 120 fixed structures",
               logical_and_physical_order=True,torch_version="2.12.1+cu130",training_only=True,extra_objective=0)
    from visit_triad_evaluation import ALL
    sys.path.insert(0,str(a.triad))
    import eval_small_query_triad as native_eval
    refs={"small-fit":(a.triad,"fit"),"small-open":(a.triad,"open"),"consumed-visit-fit":(a.visits,"fit"),
          "original-alias-2":(a.visits/"original-alias-2","fit"),"original-alias-3":(a.visits/"original-alias-3","fit")}
    native_sources={}
    for tag,(folder,split) in refs.items():
        f=folder/(split+".jsonl");rows=list(map(json.loads,f.read_bytes().splitlines()));source_sha=digest(f)
        serial.require(serial.load(folder/"manifest.json")["files"][f.name]["sha256"]==source_sha and
                       len(native_eval.choose(rows,split,0))==1440,"unqualified native panel: "+tag)
        native_sources[tag]={"rows":1440,"scenes":len({x["scene"] for x in rows}),"source_sha256":source_sha}
    reg.update(registered_native_panels=sorted(ALL),triad_evaluation_sources=native_sources,
               independent_release_sha256=lock["files"]["independent-release-check.json"])
    reg["settings"]["rename"]=a.rename
    return a,h,gl,reg,kl,eligible,proof,serial


def restart_interrupted(a,start,serial):
    """Preserve incomplete workers and rebuild a new canonical train dir from the signed prior commit."""
    train=a.out/"train"
    history=a.out/"interrupted-workers";history.mkdir(exist_ok=True)
    stage=history/f"pending-{start}"
    journal=history/f"swap-{start}.json"
    if journal.exists():
        record=serial.load(journal);hold=history/record["archive"]
        serial.require(hold.parent==history and hold.name.startswith(f"after-{start}-attempt-"),"invalid recovery journal")
        if not hold.exists():
            serial.require(train.is_dir() and stage.is_dir(),"interrupted work cannot be identified")
            train.rename(hold)
        if stage.exists():
            if start:
                serial.require(not train.exists(),"ambiguous interrupted stage")
                stage.rename(train)
            else:stage.rmdir()
        serial.require(not start or train.is_dir(),"missing verified restored prefix")
        journal.rename(hold/"committed-prefix-swap.json")
        return
    if not train.exists():return
    hold=history/f"after-{start}-attempt-{1+len(list(history.glob('after-*')))}"
    if stage.exists():
        # This is an incomplete NEW directory, before any recorded swap; preserve it too.
        stage.rename(history/f"abandoned-preparation-{start}-{1+len(list(history.glob('abandoned-preparation-*')))}")
    if start:
        side=train/f"restart-{start}.receipt.json"
        receipt=serial.load(side)
        serial.require(serial.sha(train/f"restart-{start}.pt")==receipt["sha256"] and
                       serial.trace_prefix(train,start)==receipt["trace_bytes"],"prior restart cannot certify interrupted state")
    stage.mkdir(exist_ok=False)
    if start:
        import re
        for file in train.iterdir():
            if file.name=="inputs.json" or (m:=re.fullmatch(r"(?:candidate\.step|restart-)(\d+)(?:\.json(?:\.meta\.json)?|\.pt|\.receipt\.json)",file.name)) and int(m[1])<=start:
                os.link(file,stage/file.name)
        for name,size in (("ordered-draws.bin",720),("logical-draws.bin",720),("teachers.bin",144),("scene-draws.jsonl",0)):
            with (train/name).open("rb") as src,(stage/name).open("xb") as dest:
                dest.write(src.read(start*size) if size else b"".join(next(src) for _ in range(start)))
        serial.require(serial.trace_prefix(stage,start)==receipt["trace_bytes"],"restored prefix changed")
    serial.save(journal,{"archive":hold.name,"start":start})
    train.rename(hold)
    if start:stage.rename(train)
    else:stage.rmdir()
    journal.rename(hold/"committed-prefix-swap.json")
    print("archived_interrupted_worker="+str(hold),flush=True)


def main():
    original_argv=sys.argv[1:]
    a0=cli()
    a,h,gl,reg,kl,eligible,proof,serial=checked(a0)
    if a0.action=="preflight":
        print(json.dumps({"registered":True,"training_started":False,"source_count":len(reg["sources"]),
                          "visits":len(a.visit_index.visits),"mode":a.rename,"old_parent":a.parent_sha,"physical_sha":reg["source_sha256"]["triad"],
                          "logical_sha":reg["original_triad_sha256"],"first_visit_fit_rows":len(a.visit_index.fit_indices),
                          "native_panel_count":len(reg["registered_native_panels"]),"native_panels":reg["registered_native_panels"],
                          "triad_native_sources":reg["triad_evaluation_sources"],"external_release_sha256":reg["independent_release_sha256"]}),flush=True)
        return
    from visit_triad_evaluation import evaluate
    from train_visit_triad_segment import fit
    if a0.action=="_segment":
        serial.require(os.environ.get("TINYGPT_VISIT_WORKER")==str(os.getppid()),"serial controller is required")
        start=a0.from_step
        prior=serial.load(a.out/f"evaluations/step-{start}/visit-gate.json")
        serial.require(not prior["hard_failures"],"retention gate closed")
        end=GATES[GATES.index(start)+1]
        fit(a,reg,eligible,h,proof,start,end)
        return
    with serial.serial_lease(GPU/"anchored-recovery-gpu.lock"):
        serial.sibling_finished()
        if a0.resume:
            serial.require(serial.load(a.out/"inputs.json")==json.loads(json.dumps(reg)) and not (a.out/"result.json").exists(),"resume identity or terminal status differs")
        else:
            a.out.mkdir(parents=True,exist_ok=False)
            h.save(a.out/"inputs.json",reg)
        for i,n in enumerate(GATES):
            if n==0:
                ck=a.parent;side={"checkpoint_sha256":a.parent_sha,"deployment":False,"steps_done":0}
            else:
                start=GATES[i-1];root=a.out/"train"
                ck=root/("candidate.json" if n==a.steps else f"candidate.step{n}.json")
                receipt=root/f"restart-{n}.receipt.json"
                if not (a0.resume and receipt.is_file()):
                    logs=a.out/"worker-logs";logs.mkdir(exist_ok=True)
                    attempts=list(logs.glob(f"step-{start}-{n}-*.log"))
                    if attempts:restart_interrupted(a,start,serial)
                    log=logs/f"step-{start}-{n}-{len(attempts)+1}.log"
                    serial.wait_for_memory(a.memory_floor,a.memory_wait)
                    cmd=[sys.executable,"-u",str(Path(__file__).resolve()),"_segment",*original_argv[1:],"--from-step",str(start)]
                    env={**os.environ,"TINYGPT_VISIT_WORKER":str(os.getpid())}
                    with log.open("x") as file:subprocess.run(cmd,stdout=file,stderr=subprocess.STDOUT,env=env,check=True)
                saved=serial.load(receipt);side=serial.load(Path(str(ck)+".meta.json"))
                serial.require(saved["step"]==n and saved["checkpoint_sha256"]==side["checkpoint_sha256"]==digest(ck) and
                               saved["sha256"]==digest(root/f"restart-{n}.pt") and saved["trace_bytes"]==serial.trace_prefix(root,n),"training phase incomplete")
            report=evaluate(a,h,gl,reg,kl,n,ck,side)
            print(f"gate_finished_at={report['finished_at']} step={n} failures={report['hard_failures']}",flush=True)
            if report["hard_failures"] or n==a.steps:
                if n:serial.finish_run(a.out,h,ck,side,report["hard_failures"],report["finished_at"])
                else:serial.save(a.out/"result.json",{"status":"parent-gate-stopped","deployment":False,"steps_done":0,"stopped_at":report["finished_at"],"gate_failures":report["hard_failures"]})
                return


if __name__=="__main__":main()
