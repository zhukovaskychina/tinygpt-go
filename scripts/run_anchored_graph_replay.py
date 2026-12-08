"""Replay the interrupted anchored K run, fail closed on divergent exports and serialize GPU work."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import time


GPU = Path("/root/autodl-tmp")
STUDY = "86d71ba0dd5e6c3c104b48eab70563f346c0a42ef0f3e2b95513f93d15ac3d16"
K_LOCK = "3593eff8e6e7cf8abf4e7f0daa3ae5baea942ea4b571f92c7749dda938cbac33"
S_SHA = "8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b"
TRACES = ("ordered-draws.bin", "teachers.bin", "scene-draws.jsonl")
STAGES = ((0,1000),(1000,3000),(3000,6000))
PANELS = {"matrix","matched-name","original-role","bridge-one","independent-h2","paired-fit","paired-open",
          "tiny16","remainder496","open100","additional-names-expansion","additional-names-mixed-length"}
HERE = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def save(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def trace_prefix(root, step):
    result = {}
    for name,size in zip(TRACES,(720,144,None)):
        with (root/name).open("rb") as fp:
            content = fp.read(size*step) if size else b"".join(next(fp) for _ in range(step))
            require(size is None or len(content) == size*step, "incomplete " + name)
            result[name] = hashlib.sha256(content).hexdigest()
    return result


def compare_original(root, step, side, expected):
    weight = root/f"candidate.step{step}.json"
    require(sha(weight) == expected["weight"] == side["checkpoint_sha256"], f"export differs at {step}")
    require(side["steps_done"] == step and side["final_loss"] == expected["final_loss"], f"loss or step differs at {step}")
    require(side["draw_hashes"] == expected["draw_hashes"], f"ordered/old/graph/teacher projections differ at {step}")
    require(trace_prefix(root,step) == expected["bytes"], f"physical trace differs at {step}")
    if "accounting_sha256" in expected:
        require(accounting_sha(side)==expected["accounting_sha256"],f"optimizer or teacher exposure differs at {step}")


def accounting_sha(side):
    keys=("source_rows_consumed","old_cap_consumed","first_token_counts","scene_visits","teacher_total_tokens",
          "teacher_correct_tokens","tool_statistics","effective_source_epochs")
    return hashlib.sha256(json.dumps({k:side[k] for k in keys},sort_keys=True,separators=(",",":")).encode()).hexdigest()


def sampler_state(rng,extra,stream,tool):
    return {
        "main":rng.getstate(), "extra_chat":extra.getstate(), "graph_rng":{k:v.getstate() for k,v in stream.rng.items()},
        "graph_bags":{k:[x["scene"] for x in v] for k,v in stream.bags.items()},
        "tool_baseline_rng":tool.base.rng.getstate(), "tool_cells":dict(tool.base.cell_bags), "tool_rows":dict(tool.base.row_bags),
        "tool_plan_rng":tool.plan.rng.getstate(), "tool_plan_bags":dict(tool.plan.bags),
        "tool_step":tool.plan.step, "tool_replacements":tool.plan.replaced, "tool_counts":dict(tool.plan.counts),
        "tool_tally":dict(tool.tally), "tool_last":tool.last_control,
    }


def restore_samplers(state,rng,extra,stream,tool):
    rng.setstate(state["main"])
    extra.setstate(state["extra_chat"])
    for kind,gen in stream.rng.items():
        gen.setstate(state["graph_rng"][kind])
        source = {r["scene"]:r for r in stream.items[kind]}
        stream.bags[kind] = [source[key] for key in state["graph_bags"][kind]]
    tool.base.rng.setstate(state["tool_baseline_rng"])
    tool.plan.rng.setstate(state["tool_plan_rng"])
    for bag,key in ((tool.base.cell_bags,"tool_cells"),(tool.base.row_bags,"tool_rows"),(tool.plan.bags,"tool_plan_bags"),
                    (tool.plan.counts,"tool_counts"),(tool.tally,"tool_tally")):
        bag.clear()
        bag.update(state[key])
    tool.plan.step,tool.plan.replaced,tool.last_control = state["tool_step"],state["tool_replacements"],state["tool_last"]


def restore_trace(root, step, trace):
    with (root/TRACES[0]).open("rb") as rows, (root/TRACES[1]).open("rb") as teachers, (root/TRACES[2]).open("rb") as scenes:
        for idx in range(step):
            raw,mask=rows.read(720),teachers.read(144)
            require(len(raw)==720 and len(mask)==144 and json.loads(scenes.readline())["step"]==idx+1, "truncated segment trace")
            for key,data in (("all",raw),("old",raw[:600]),("graph",b"".join(struct.pack("<BI",0,i) for _,i in struct.iter_unpack("<BI",raw[600:]))),("teachers",mask)):
                trace.hashes[key].update(data)
        require(not any(f.read(1) for f in (rows,teachers,scenes)), "trailing uncommitted trace rows")
    side=load(root/f"candidate.step{step}.json.meta.json")
    require(trace.values()==side["draw_hashes"],"previous segment hashes differ")


def restore_rng(torch,state,device):
    random.setstate(state["python_rng"])
    torch.set_rng_state(state["torch_cpu_rng"].cpu())
    if device=="cuda":
        torch.cuda.set_rng_state_all([r.cpu() for r in state["torch_cuda_rng"]])


def optimizer_steps(opt):
    return [int(x["step"].item()) for x in opt.state.values()]


def save_state(torch, root, step, model, opt, side, rng, extra, stream, tool, device):
    path=root/f"restart-{step}.pt"
    require(not path.exists() and optimizer_steps(opt)==[step]*len(list(model.parameters())), "incomplete native Adam state")
    sampling=sampler_state(rng,extra,stream,tool)
    content={"schema":"anchored-native-adam-recovery-v1","step":step,"checkpoint_sha256":side["checkpoint_sha256"],
             "model":model.state_dict(),"adam":opt.state_dict(),"samplers":sampling,"python_rng":random.getstate(),
             "torch_cpu_rng":torch.get_rng_state(),"torch_cuda_rng":torch.cuda.get_rng_state_all() if device=="cuda" else []}
    partial=path.with_suffix(".partial")
    with partial.open("xb") as fp:
        torch.save(content,fp)
    partial.rename(path)
    save(path.with_suffix(".receipt.json"),{"step":step,"sha256":sha(path),"checkpoint_sha256":side["checkpoint_sha256"],
         "trace_bytes":trace_prefix(root,step),"adam_tensors":len(opt.state),"torch":str(torch.__version__),"device":device,
         "cuda":torch.version.cuda,"recorded_at":now()})


def load_state(torch,root,step,device):
    path=root/f"restart-{step}.pt"
    receipt=load(path.with_suffix(".receipt.json"))
    ck=root/f"candidate.step{step}.json"
    require(receipt["step"]==step and receipt["device"]==device and receipt["torch"]==str(torch.__version__) and
            receipt["cuda"]==torch.version.cuda and sha(path)==receipt["sha256"] and sha(ck)==receipt["checkpoint_sha256"] and
            trace_prefix(root,step)==receipt["trace_bytes"],"restart state or training evidence differs")
    # Map to CPU first. Adam.load_state_dict restores per-parameter device while preserving native host step counters.
    state=torch.load(path,map_location="cpu",weights_only=True)
    require(state["schema"]=="anchored-native-adam-recovery-v1" and state["step"]==step and
            state["checkpoint_sha256"]==receipt["checkpoint_sha256"],"incompatible native restart state")
    return state


def required_members(panel):
    require(panel in PANELS,"unknown formal panel "+panel)
    if panel=="matrix":
        return {"raw.jsonl","summary.json"}
    if panel in {"original-role","additional-names-mixed-length","additional-names-expansion"}:
        expansion=panel=="additional-names-expansion"
        prefix="expansion/" if expansion else ""
        splits=("train","dev-known") if expansion else ("train","dev-known","dev-novel")
        return {prefix+"inputs.json",*(prefix+s+"."+f for s in splits for f in ("raw.jsonl","summary.json"))}
    return {"inputs.json","raw.jsonl","summary.json"}


def checked_receipt(node):
    path=node/"completed.json"
    stamp=load(path)
    attempt=stamp["attempt"]
    require(isinstance(attempt,str) and attempt.startswith("attempt-") and attempt[8:].isdigit(),"invalid evaluation attempt")
    require(set(stamp["outputs"])==required_members(node.name),"incomplete native output receipt "+node.name)
    folder=(node/attempt).resolve()
    require(folder.is_relative_to(node.resolve()),"evaluation attempt escaped its formal panel")
    for member,want in stamp["outputs"].items():
        item=(folder/member).resolve()
        require(item.is_relative_to(folder) and item!=folder and sha(item)==want,"changed raw receipt "+node.name)
    return stamp


def checked_gate(gate, step, weight, inputs_sha, required_sha=None, allow_failures=False):
    report=gate/"report.json"
    if required_sha:require(sha(report)==required_sha,"formal gate report digest differs")
    r=load(report)
    identity=load(gate/"identity.json")
    for item in (r,identity):
        require((item["step"],item["checkpoint_sha256"],item["input_lock_sha256"])==(step,weight,inputs_sha),"wrong gate identity")
    require(r["deployment"] is False and r.get("finished_at") and isinstance(r["hard_failures"],list),"unfinished gate report")
    receipts={p.parent.name:p for p in gate.glob("*/completed.json")}
    require(PANELS==receipts.keys(),"missing formal gate receipts")
    for path in receipts.values():checked_receipt(path.parent)
    require(len(r["matrix"])==6 and all(v["cases"]==100 for v in r["matrix"].values()) and
            all(r["paired"][split]["n"]==128 for split in ("fit","open")),"incomplete original matrix or graph panel")
    require(allow_failures or not r["hard_failures"],"formal gate rejected this checkpoint: "+str(r["hard_failures"]))
    return sha(report)


def gate_history(gate, identity, exposure):
    """Archive interrupted attempts intact. Validate every completed output BEFORE moving anything."""
    previous=[]
    receipt_sources={}
    reports=[]
    prefix=gate.name+"-preserved-"
    for node in [*sorted(gate.parent.glob(prefix+"*")),gate]:
        if not node.exists():continue
        require(node.is_dir() and not node.is_symlink(),"invalid archived gate directory")
        active=list(node.iterdir())
        if active:require(load(node/"identity.json")==identity,"partial gate identity differs")
        stamps=list(node.glob("*/completed.json"))
        if stamps or (node/"exposure.json").is_file():
            require(load(node/"exposure.json")==exposure,"partial gate exposure differs")
        for stamp in stamps:
            name=stamp.parent.name
            checked_receipt(stamp.parent)
            if name in receipt_sources:
                require(load(stamp)["outputs"]==load(receipt_sources[name]/"completed.json")["outputs"], "two completed attempts disagree: "+name)
            receipt_sources[name]=stamp.parent
        if (node/"report.json").is_file():
            checked_gate(node,identity["step"],identity["checkpoint_sha256"],identity["input_lock_sha256"],allow_failures=True)
            reports.append(load(node/"report.json"))
        previous.append(node)
    if gate in previous:
        index=1
        while gate.with_name(prefix+str(index)).exists():index+=1
        target=gate.with_name(prefix+str(index))
        # Same-parent atomic rename, scoped to this recovery's own evaluation output.
        gate.rename(target)
        for key,node in receipt_sources.items():
            if node.parent==gate:receipt_sources[key]=target/node.name
    return receipt_sources,reports


def recover_or_evaluate(a,h,gl,reg,kl,step,weight,side,inputs,minimum,timeout,allow_existing,evaluator,expose):
    gate=a.out/f"evaluations/step-{step}"
    history=[]
    cache={}
    if gate.exists() or list(gate.parent.glob(gate.name+"-preserved-*")):
        require(allow_existing,"gate already has recovery evidence")
        identity={"step":step,"checkpoint_sha256":sha(weight),"input_lock_sha256":inputs}
        cache,history=gate_history(gate,identity,expose(a,reg,side,step,kl))
    with panel_memory_guard(h,minimum,timeout,cache):
        failures=evaluator(a,h,gl,reg,kl,step,weight,side)
    current=load(gate/"report.json")
    checked_gate(gate,step,sha(weight),inputs,allow_failures=True)
    require(current["hard_failures"]==failures,"gate return value differs from the written report")
    def without_time(report):
        return {k:v for k,v in report.items() if k!="finished_at"}
    for previous in history:
        require(without_time(current)==without_time(previous),"complete original gate changed when rescored from the preserved raw evidence")
    return failures,(history[0] if history else current)["finished_at"]


def guard_original(args,frozen):
    require(sha(args.engine/"train_anchored_graph.py")==frozen["trainer"],"frozen trainer differs")
    original=args.original
    require(sha(original/"inputs.json")==frozen["inputs"] and sha(original/"train/inputs.json")==frozen["train_inputs"],"incorrect original input registry")
    for n,data in frozen["prefixes"].items():
        step=int(n)
        side=original/"train"/f"candidate.step{n}.json.meta.json"
        require(sha(side)==data["sidecar"],"original sidecar changed")
        compare_original(original/"train",step,load(side),data)
    def stamps(gate,n):
        full={p.parent.name:sha(p) for p in gate.glob("*/completed.json")}
        require(full==frozen["formal_receipts"][str(n)],"formal panel membership or receipt SHA differs")
    for n in (0,256):
        probe=original/f"evaluations/step-{n}"
        stamps(probe,n)
        checked_gate(probe,n,S_SHA if n==0 else frozen["prefixes"]["256"]["weight"],frozen["inputs"],frozen["gates"][str(n)]["sha"])
    gate=args.gate_root/"evaluations/step-1000"
    stamps(gate,1000)
    return checked_gate(gate,1000,frozen["prefixes"]["1000"]["weight"],frozen["inputs"],args.gate1000_sha)


def native(args):
    sys.path.insert(0,str(args.engine))
    import run_anchored_graph_gate as study
    s=GPU/"anchored-role-repair-S-20261202-v1"
    sys.argv=[str(args.engine/"run_anchored_graph_gate.py"),"train","--parent-kind","S","--parent",str(s/"train/candidate.json"),
              "--parent-run",str(s/"train/run.json"),"--parent-sha",S_SHA,"--out",str(args.out),"--lock-sha",K_LOCK,"--study-lock-sha",STUDY]
    a=study.config()
    sys.path.insert(0,str(a.h))
    import run_h_scene_gate as h
    gl,reg,kl,eligible,proof=study.register(a,h)
    require(json.loads(json.dumps(reg))==load(args.original/"inputs.json"),"current native registration differs from original")
    return a,h,gl,reg,kl,eligible,proof


@contextmanager
def serial_lease(path):
    import fcntl
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open("a+") as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:raise RuntimeError("another recovery already owns the GPU lease") from exc
        yield


def wait_for_memory(minimum, timeout):
    deadline=time.monotonic()+timeout
    while True:
        lines=subprocess.check_output(["nvidia-smi","--query-gpu=memory.free","--format=csv,noheader,nounits"],text=True).splitlines()
        require(len(lines)==1,"expected the original single CUDA device")
        if int(lines[0].strip())>=minimum:return
        if time.monotonic()>=deadline:raise RuntimeError("GPU memory threshold not reached, evaluation paused")
        time.sleep(min(10,max(.01,deadline-time.monotonic())))


@contextmanager
def panel_memory_guard(h, minimum, timeout, cache):
    native_job=h.job
    def guarded_job(a,name,command,directory,required):
        target=directory/name
        require(set(required)==required_members(name),"native panel output schema changed: "+name)
        if name in cache and not target.exists():
            source=cache[name]
            stamp=checked_receipt(source)
            current=target/stamp["attempt"]
            current.mkdir(parents=True)
            for member in stamp["outputs"]:
                dest=current/member
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source/stamp["attempt"]/member,dest)
            shutil.copyfile(source/"completed.json",target/"completed.json")
            checked_receipt(target)
        for attempt in range(3):
            if not (target/"completed.json").is_file():
                wait_for_memory(minimum,timeout)
            try:
                return native_job(a,name,command,directory,required)
            except subprocess.CalledProcessError:
                logs=sorted(target.glob("attempt-*.log"),key=lambda f:f.stat().st_mtime_ns)
                if attempt==2 or not logs or "out of memory" not in logs[-1].read_text(errors="replace").lower():
                    raise
                print(f"panel={name} retry_after_allocator_release={now()}",flush=True)
                time.sleep(5)
    h.job=guarded_job
    try:
        yield
    finally:
        h.job=native_job


def sibling_finished():
    sibling=GPU/"anchored-S-plus-small-triad-only-20261202-v1"
    final=sibling/"result.json"
    terminal=load(final) if final.is_file() else load(sibling/"train/run.json") if (sibling/"train/run.json").is_file() else {}
    require(terminal.get("status") in ("finished","gate-stopped","failed","stopped","parent-gate-stopped")
            and (terminal.get("finished_at") or terminal.get("stopped_at")), "triad-only has not reached a timestamped terminal state")
    for p in Path("/proc").glob("[0-9]*/cmdline"):
        try:tokens=p.read_bytes().split(b"\0")
        except (FileNotFoundError,PermissionError,ProcessLookupError):continue
        if any(t.endswith(b"/run_small_graph_gate.py") for t in tokens) and b"train" in tokens and os.fsencode(sibling) in tokens:
            raise RuntimeError("triad-only controller still holds its execution slot")


def cli():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("preflight","continue","_worker"))
    p.add_argument("--engine",type=Path,default=GPU/"anchored-S-plus-K-144-engine-20261202-v2")
    p.add_argument("--original",type=Path,default=GPU/"anchored-single-weight-graph-144-20261202-v1")
    p.add_argument("--gate-root",type=Path,default=GPU/"anchored-1000-gate-recovery-20261202-v1")
    p.add_argument("--registration",type=Path,default=HERE/"original.json")
    p.add_argument("--registration-sha",required=True)
    p.add_argument("--release-sha",required=True)
    p.add_argument("--gate1000-sha",required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--min-free-mib",type=int,default=12500)
    p.add_argument("--memory-wait",type=int,default=600)
    p.add_argument("--resume-existing",action="store_true",help="continue from a fully committed recovery segment")
    p.add_argument("--start",type=int,default=0,choices=(0,1000,3000))
    args=p.parse_args()
    require(args.min_free_mib>=12500 and args.memory_wait>=0,"invalid free memory floor or timeout")
    return args


def finish_run(out,h,ck,side,failures,closed):
    stamp="stopped_at" if failures else "finished_at"
    side.update(status="gate-stopped" if failures else "finished",gate_failures=failures,**{stamp:closed})
    for target in (Path(str(ck)+".meta.json"),out/"train/run.json"):
        if target.is_file():
            old=load(target)
            if old.get("status") in ("gate-stopped","finished"):
                require(old["checkpoint_sha256"]==side["checkpoint_sha256"] and old["gate_failures"]==failures and
                        old.get(stamp)==closed,"existing terminal state disagrees with checked gate")
                continue
        h.save(target,side)
    result={k:side[k] for k in ("status","deployment","steps_done","checkpoint_sha256","gate_failures",stamp)}
    save(out/"result.json",result)
    print(stamp+"="+closed,flush=True)


def main():
    original_argv=sys.argv[1:]
    args=cli()
    release=HERE/"files.json"
    require(sha(release)==args.release_sha,"recovery executable lock changed")
    locked=load(release)
    require(args.gate1000_sha==locked["formal_gate_1000_sha256"], "wrong recovered gate")
    for member,want in locked["files"].items():
        require(Path(member).name==member and sha(HERE/member)==want,"recovery member changed: "+member)
    require(sha(args.registration)==args.registration_sha and len(args.gate1000_sha)==64,"required hashes differ")
    frozen=load(args.registration)
    require(set(frozen["prefixes"])=={"256","512","768","1000"},"incomplete frozen trajectory")
    guard_original(args,frozen)
    a,h,gl,reg,kl,eligible,proof=native(args)
    if args.action=="preflight":
        print(json.dumps({"checked":True,"training_started":False,"gate1000":args.gate1000_sha,"four_exports_verified":True}),flush=True)
        return
    if args.action=="_worker":
        sibling_finished()
        require(os.environ.get("TINYGPT_ANCHORED_REPLAY_WORKER")==str(os.getppid()),"worker must be launched by the serial supervisor")
        import train_anchored_graph_replay_segment as worker
        start=args.start
        if start:
            previous=args.gate_root/"evaluations/step-1000" if start==1000 else a.out/f"evaluations/step-{start}"
            ck=sha(a.out/"train"/f"candidate.step{start}.json")
            checked_gate(previous,start,ck,frozen["inputs"],args.gate1000_sha if start==1000 else None)
        worker.fit(a,reg,eligible,h,proof,frozen,start,dict(STAGES)[start])
        return
    with serial_lease(GPU/"anchored-recovery-gpu.lock"):
        sibling_finished()
        registration={"deployment":False,"original":str(args.original),"original_registration":args.registration_sha,
                      "step_1000_gate":str(args.gate_root),"step_1000_gate_sha256":args.gate1000_sha,
                      "stages":[list(x) for x in STAGES],"lease":"exclusive among this recovery entry's users","minimum_free_mib":args.min_free_mib}
        zero=a.out/"evaluations/step-0"
        if args.resume_existing:
            current=load(a.out/"recovery.json")
            require(all(current.get(k)==v for k,v in registration.items()) and not (a.out/"result.json").exists(),
                    "different experiment or already terminal")
            require(sha(a.out/"inputs.json")==frozen["inputs"] and sha(zero/"report.json")==frozen["gates"]["0"]["sha"],
                    "recovery inputs or baseline changed")
        else:
            a.out.mkdir(parents=True,exist_ok=False)
            shutil.copyfile(args.original/"inputs.json",a.out/"inputs.json")
            zero.mkdir(parents=True)
            shutil.copyfile(args.original/"evaluations/step-0/report.json",zero/"report.json")
            save(a.out/"recovery.json",{**registration,"verified_at":now()})
        from anchored_graph_k_evaluation import evaluate
        from run_anchored_graph_gate import exposure
        for start,end in STAGES:
            sibling_finished()
            receipt=a.out/"train"/f"restart-{end}.receipt.json"
            if args.resume_existing and receipt.is_file():
                saved=load(receipt)
                require(saved["step"]==end and sha(a.out/"train"/f"restart-{end}.pt")==saved["sha256"],
                        "damaged segment restart state")
            else:
                wait_for_memory(args.min_free_mib,args.memory_wait)
                command=[sys.executable,"-u",str(Path(__file__).resolve()),"_worker",*original_argv[1:],"--start",str(start)]
                env={**os.environ,"TINYGPT_ANCHORED_REPLAY_WORKER":str(os.getpid())}
                with (a.out/f"worker-{start}-{end}.log").open("x",buffering=1) as log:
                    subprocess.run(command,check=True,stdout=log,stderr=subprocess.STDOUT,env=env)
            # The entire CUDA worker, including the student, three teachers, Adam and allocator, has exited.
            ck=a.out/"train"/("candidate.json" if end==a.steps else f"candidate.step{end}.json")
            side=load(Path(str(ck)+".meta.json"))
            saved=load(receipt)
            require(sha(ck)==side["checkpoint_sha256"]==saved["checkpoint_sha256"],"segment export and restart receipt differ")
            failures=[]
            if end==1000:
                checked_gate(args.gate_root/"evaluations/step-1000",1000,sha(ck),frozen["inputs"],args.gate1000_sha)
            else:
                failures,closed=recover_or_evaluate(a,h,gl,reg,kl,end,ck,side,frozen["inputs"],args.min_free_mib,
                                                    args.memory_wait,args.resume_existing,evaluate,exposure)
            if failures or end==a.steps:
                finish_run(a.out,h,ck,side,failures,closed)
                return


if __name__=="__main__":main()
