"""Keep historical native gates intact and bind 48-family public measurements to the new training trace."""
import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
from unittest.mock import patch


TRANSFER={
    "small-fit":"Historical fixed names on the previous 120 structures; transfer panel.",
    "small-open":"Historical public development set with its original fixed names.",
    "consumed-visit-fit":"Historical first visits from the earlier 360-scene course. Any directly reused rows belong to the original direct subcourse. This panel does not measure the new 288-scene training fit.",
    "original-alias-2":"Historical second fixed-name group; transfer panel.",
    "original-alias-3":"Historical third fixed-name group; transfer panel.",
    "original-alias-all360":"All 360 historical fixed-name structures; transfer panel.",
}
DAG={"dag-first-visit-fit","dag-original-open","dag-screened-open"}
HISTORICAL_CASES={
    "small-fit":"1a8783a55006f9b47747b21306113ba949e7fe0a029050181c4857655e25da08",
    "small-open":"8a5ca93a9139bbfe4061566d341c593a0e042a37c28e5ec0da7b3badb405fac3",
    "consumed-visit-fit":"9e5e53f17ac6c0f4f1ae7b2ec5b564854008f92cfb602ea15b8d136aee4992f8",
    "original-alias-2":"81f85df0fbd61e54aaa2cd4272ba9ddecfeb7ef2f4327c48a786a524fa1d3a30",
    "original-alias-3":"19847b95adfd93c20e4ccc7cec9b1bc77d6a9bd770118fa084f4c044264d99ae",
}


def sha(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def read(path):return json.loads(path.read_bytes())


def require(value,message):
    if not value:raise ValueError(message)


def write_once(path,content):
    if path.is_file():
        require(read(path)==content,"different existing gate receipt "+str(path));return
    # The training controller serializes gates; an interrupted publication leaves its temporary artifact diagnosable.
    tmp=path.with_name(path.name+".pending")
    if tmp.exists():tmp.rename(path.with_name(path.name+".interrupted-"+str(tmp.stat().st_mtime_ns)))
    with tmp.open("x",encoding="utf8") as f:json.dump(content,f,ensure_ascii=False,indent=2)
    tmp.rename(path)


def evaluate(args,step,model,model_sha,gate):
    import visit_triad_evaluation as old
    from diverse_dag_gate_panels import score_panels
    model=Path(model);gate=Path(gate)
    a,h,gl,reg,kl=args.old_gate_context
    require(gate.resolve()==(Path(args.out)/"evaluations"/f"step-{step}").resolve(),"wrong training stage gate directory")
    require(sha(model)==model_sha,"DAG score model identity changed")
    registration=Path(args.out)/"inputs.json"
    require(registration.is_file() and read(registration)==json.loads(json.dumps(reg)),"new training registration differs from inputs.json")
    identity={"step":step,"checkpoint_sha256":model_sha,"input_lock_sha256":sha(registration)}
    if step:
        side=read(Path(str(model)+".meta.json"))
        require(side["steps_done"]==step and side["checkpoint_sha256"]==model_sha and side["deployment"] is False,"wrong candidate sidecar")
        exposure=args.dag_gate_exposure(step,model,model_sha)
        require(exposure.get("step")==step and exposure.get("checkpoint_sha256")==model_sha and exposure.get("deployment") is False,
                "no matching new-course exposure receipt")
    else:
        require(model_sha==a.parent_sha,"wrong step-zero parent")
        exposure=None;side={"steps_done":0,"checkpoint_sha256":model_sha,"deployment":False}
    gate.mkdir(parents=True,exist_ok=True)
    write_once(gate/"dag-gate-identity.json",identity)
    if step:write_once(gate/"dag-exposure.json",exposure)
    legacy=copy.copy(a);legacy.out=gate/"legacy-17";legacy.out.mkdir(exist_ok=True)
    # These are the historical test directories, independently of which physical stream the new optimizer consumed.
    legacy.visits=Path(getattr(args,"old_visits",a.visits))
    legacy.triad=Path(getattr(args,"old_triad",a.triad))
    cases={"small-fit":legacy.triad/"fit.jsonl","small-open":legacy.triad/"open.jsonl","consumed-visit-fit":legacy.visits/"fit.jsonl",
           "original-alias-2":legacy.visits/"original-alias-2/fit.jsonl","original-alias-3":legacy.visits/"original-alias-3/fit.jsonl"}
    require(all(sha(source)==HISTORICAL_CASES[name] for name,source in cases.items()),"historical control source changed")
    legacy.memory_floor=getattr(a,"memory_floor",12500);legacy.memory_wait=getattr(a,"memory_wait",600)
    local_registration=legacy.out/"inputs.json"
    if not local_registration.exists():local_registration.write_bytes(registration.read_bytes())
    require(sha(local_registration)==identity["input_lock_sha256"],"historical gates did not receive the new input identity")
    if step:
        previous=Path(args.out)/"evaluations/step-0"
        parent_record=read(previous/"dag-stage-report.json")
        root0=previous/"legacy-17/evaluations/step-0/report.json"
        require(parent_record["identity"]["checkpoint_sha256"]==a.parent_sha and parent_record["legacy_core_sha256"]==sha(root0),
                "unrelated or unfinished initial retention baseline")
        zero=legacy.out/"evaluations/step-0";zero.mkdir(parents=True,exist_ok=True)
        copy0=zero/"report.json"
        if not copy0.is_file():copy0.write_bytes(root0.read_bytes())
        require(sha(copy0)==sha(root0),"altered initial retention baseline")
    write_original=old.serial.save
    def write_scoped(path,value):
        if Path(path).name=="visit-gate.json":
            value={**value,"interpretation":dict(TRANSFER)}
        return write_original(path,value)
    # The historical grader asks for the active trial's exposure twice; give it the new signed stream both times.
    with patch.object(old.visit,"verify_prefix",lambda *unused:exposure),patch.object(old.serial,"save",write_scoped):
        old.evaluate(legacy,h,gl,reg,kl,step,model,side)
    oldroot=legacy.out/"evaluations"/f"step-{step}"
    with old.extra_members():refs=old.checked_attempt(oldroot,identity,exposure,True)
    prior=read(oldroot/"visit-gate.json");core=read(oldroot/"report.json")
    require(len(refs)==17 and prior["interpretation"]==TRANSFER and prior["hard_failures"]==core["hard_failures"],"historical scoring scope changed")
    newpanels=score_panels(args,step,model,model_sha,gate)
    require(set(newpanels)==DAG,"missing prospective DAG panel")
    dags={}
    for name,score in newpanels.items():
        node=gate/name;receipt=node/"completed.json";stamp=read(receipt);attempt=stamp["attempt"]
        require(stamp["step"]==step and stamp["model_sha256"]==model_sha and
                set(stamp["outputs"])=={"inputs.json","raw.jsonl","summary.json"} and
                isinstance(attempt,str) and attempt.startswith("attempt-") and attempt[8:].isdigit(),"incomplete native DAG receipt")
        folder=(node/attempt).resolve()
        require(folder.is_relative_to(node.resolve()) and all(sha(folder/n)==v for n,v in stamp["outputs"].items()),"changed native DAG rows")
        require(score["receipt_sha256"]==sha(receipt) and score["raw_sha256"]==stamp["outputs"]["raw.jsonl"],"DAG score row identity differs")
        dags[name]=sha(receipt)
    target=gate/"dag-stage-report.json"
    record={"schema":"diverse-dag-retained-native-gate-v1","deployment":False,"identity":identity,"hard_failures":core["hard_failures"],
            "legacy_core_sha256":sha(oldroot/"report.json"),"legacy_report_sha256":sha(oldroot/"visit-gate.json"),"registered_legacy_panels":prior["raw_receipts"],
            "legacy_semantics":dict(TRANSFER),"legacy_panels":prior["panels"],"dag_panels":newpanels,"dag_receipts":dags,
            "new_panels_policy":"Pre-registered descriptive fit and open evaluations; the inherited retention thresholds remain in force.",
            "exposure":exposure,"finished_at":read(target)["finished_at"] if target.is_file() else datetime.now().astimezone().isoformat(timespec="seconds")}
    write_once(target,record)
    return record
