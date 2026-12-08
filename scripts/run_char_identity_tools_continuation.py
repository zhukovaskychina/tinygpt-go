"""Launch the fixed C-v2 schedule and verify the actual exposure on its terminal checkpoint."""
import argparse
from pathlib import Path
import json
import os
import sys

import run_char_identity_continuation as base


TRAINER = "train_char_identity_tools.py"
ENHANCED = "fe7ffdded550c4fce87f3212bb23d9182d4cab5e6ad92cc29c601e2d635b2358"
WEIGHTS = [45,25,5,5,8,6,2,4]


def preflight(args):
    lock, registry = base.preflight(args)
    report = base.read(base.BUNDLE/"supplement-audit.json")
    if (report["reservation"]["matched_reserved_names"] or report["overlap_with_old_or_eval"] or
            report["supplement_sha256"] != lock["bundle"]["supplement.jsonl"] or report["selected_rows"]!=1634):
        raise ValueError("supplement audit differs from the released selection")
    registry.update(tool_supplement={"sha256":report["supplement_sha256"],"rows":report["selected_rows"]},
                    schedule="66 paired course + 48 six-capability replay + 6 stratified tool trajectories",
                    orchestrator_sha256=base.digest(Path(__file__)))
    return lock, registry


def train_cmd(args):
    ordinary = base.training(args)
    return [base.BUNDLE/TRAINER,*ordinary[1:],"--tool-supplement",base.BUNDLE/"supplement.jsonl"]


def accounting(record,registry,lock):
    n=record["steps_done"]
    if (record["source_weights"]!=WEIGHTS or record["lr"]!=0.0001 or record["seed"]!=42 or record["batch"]!=120 or
            record["log_every"]!=250 or record["save_every"]!=1000 or record["replay_fraction"]!=0.45 or
            record["per_update"]!={"new":66,"six_capability_replay":48,"tool_supplement":6} or
            record["replay_rows_per_cap_per_update"]!=8 or record["total_tool_rows_per_update"]!=14):
        raise ValueError("trained schedule differs from C-v2")
    if (record["inputs"]["tool_supplement"]["sha256"]!=registry["tool_supplement"]["sha256"] or
            record["inputs"]["replay"]["sha256"]!=registry["replay"]["sha256"] or
            record["replay_counts"]!=registry["replay"]["rows_by_capability"]):
        raise ValueError("actual replay sources differ from the verified preflight")
    expected=[*(lock["bundle"][f"train-{s}.jsonl"] for s in base.CHAR_STAGES),*(lock["a"][p] for p in base.OLD_NEW)]
    if [record["inputs"][f"new{i}"]["sha256"] for i in range(8)]!=expected:
        raise ValueError("actual curriculum sources differ from the verified preflight")
    tally={k:0 for k in ("math-follow","math-three","weather-follow","city-choice","temperature","other-tool")}
    for key,count in record["supplement_rows_consumed_by_cell"].items():
        tally[key.split("/",1)[0]]+=count
    if (set(tally.values())!={n} or sum(record["new_rows_consumed"])!=66*n or
            record["supplement_rows_consumed"]!=6*n or record["total_tool_rows_consumed"]!=14*n or
            record["total_replay_rows_consumed"]!=54*n):
        raise ValueError("actual exposure totals disagree with completed updates")
    return {k:record[k] for k in ("steps_done","source_weights","new_rows","new_rows_consumed",
        "effective_new_epochs","replay_counts","effective_replay_epochs_by_cap","supplement_rows",
        "supplement_rows_consumed","effective_supplement_epochs","total_replay_rows_consumed",
        "total_tool_rows_consumed","supplement_rows_consumed_by_cell","supplement_epochs_by_cell")}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    for mode in ("preflight","launch","evaluate"):
        s=sub.add_parser(mode)
        for key in ("a","char","legacy","init","out","replay"):
            s.add_argument("--"+key,type=lambda v:Path(v).resolve(),required=True)
        s.add_argument("--expected-sha",required=True)
        s.add_argument("--replay-sha",default=ENHANCED)
        s.add_argument("--persona",type=lambda v:Path(v).resolve(),default=Path("/root/runs/elementary-20m-runs/persona.json"))
    for mode in ("watch","status"):
        sub.add_parser(mode).add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    if args.action in ("watch","status"):
        return base.monitor(args.out,args.action=="watch")
    print(f"started_at={base.now()} phase=preflight",flush=True)
    lock,registry=preflight(args)
    if args.action=="preflight":
        print(json.dumps(registry,ensure_ascii=False));return 0
    if args.action=="launch":
        args.out.mkdir(parents=True,exist_ok=False)
    with base.exclusive(args.out):
        if args.action=="launch":
            base.save(args.out/"inputs.json",registry)
        elif base.read(args.out/"inputs.json")!=registry:
            raise ValueError("resume inputs differ from original inputs")
        statefile=args.out/"state.json"
        try:
            if args.action=="launch":
                logfile=args.out/"training.log"
                base.save(statefile,{"status":"training","pid":os.getpid(),"log":str(logfile),"updated_at":base.now()})
                base.invoke(train_cmd(args),logfile)
            record=base.read(args.out/"train/run.json")
            actual=accounting(record,registry,lock)
            # Input must be ordinary A. The output is produced by the separately frozen 66/48/6 trainer.
            candidate_lock={**lock,"a":{**lock["a"],base.TRAINER:lock["bundle"][TRAINER]}}
            base.evaluate(args,candidate_lock,registry)
            out=args.out/"evaluation.json"
            report=base.read(out)
            report["training_accounting"]=actual
            base.save(out,report)
        except BaseException as exc:
            state=base.read(statefile) if statefile.is_file() else {}
            base.save(statefile,dict(state,status="failed",error=repr(exc),finished_at=base.now()))
            raise
        base.save(statefile,{"status":"finished","finished_at":base.now()})
    print(f"finished_at={base.now()}",flush=True)
    return 0


if __name__=="__main__":
    sys.exit(main())
