"""Audit frozen turn labels, all held-trajectory exclusions and unchanged ordinary sampler RNG."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random

from audit_chat_matrix_regression import EXPR,category,BASE
from chat_arithmetic_replay_plan import ChatReplayPlan,sha,write
from freeze_char_tool_supplement import canonical


def audit(folder,replay,official,matrix):
    idx=json.loads((folder/"indices.json").read_bytes())
    if any(k not in ("schema","indexing","replay_sha256","all_chat","eligible","turns") for k in idx):
        raise ValueError("unexpected data fields in sampler registry")
    all_ids=[];gold={k:set() for k in ("history","correction")};turn_gold={};kinds=Counter();rows={};verified=0
    for i,r in enumerate(map(json.loads,replay.read_bytes().splitlines())):
        if r["capability"]!="chat":continue
        all_ids.append(i);rows[i]=canonical(r["messages"]);history=[]
        for t in range(1,len(r["messages"]),2):
            q=r["messages"][t-1]["content"].removeprefix("【对话】");ans=r["messages"][t]["content"]
            cat=category(q,ans);m=EXPR.fullmatch(ans)
            if not m:continue
            _,x,op,y,z,_=m.groups()
            if cat.endswith("previous-turn-operand"):
                k="history";src="first-original" if q.startswith("那如果") else "last-result"
                want=history[0][0] if src=="first-original" else history[-1][1]
                if want!=x:raise ValueError("independent history trace differs")
            elif cat.endswith("explicit-correction"):
                k="correction";src="current-correction"
                if x+op+y not in q:raise ValueError("current correction does not contain equation")
            else:
                history.append((x,z));continue
            gold[k].add(i);turn_gold[i,(t+1)//2]=(k,src,op);kinds[src]+=1;verified+=1
            history.append((x,z))
    if all_ids!=idx["all_chat"] or any(v!=set(idx["eligible"][k]) for k,v in gold.items()):
        raise ValueError("row eligibility disagreement")
    recorded={}
    for i,vs in idx["turns"].items():
        for v in vs:
            if set(v)!={"assistant_turn","kind","operator","left_source"}:raise ValueError("unexpected turn data in record")
            key=int(i),v["assistant_turn"]
            if key in recorded:raise ValueError("duplicate turn label")
            recorded[key]=(v["kind"],v["left_source"],v["operator"])
    if recorded!=turn_gold:raise ValueError("incomplete or incorrect turn annotations")
    files={};held=set()
    for f in sorted(official.glob("*.generalization.jsonl")):
        with f.open("rb") as stream:held.update(canonical(r["messages"]) for r in map(json.loads,stream))
        files[f.name]=sha(f)
    if not all(canonical(r["messages"]) in held for r in map(json.loads,matrix.read_bytes().splitlines())):
        raise ValueError("fixed matrix not contained in full exclusion files")
    overlap=set(rows.values())&held
    if overlap:raise ValueError("normalized held-out dialog in original chat pool")
    plan=ChatReplayPlan(folder,replay,trainer_chat_rows=all_ids)
    baseline=random.Random(42);ours=random.Random(42);target=Counter();sampled=Counter()
    for step in range(1,10001):
        old=[baseline.choice(all_ids) for _ in range(8)];new=plan.draw(step,ours)
        if len(new)!=8 or old[:7]!=new[:7] or baseline.getstate()!=ours.getstate():
            raise ValueError(f"sampling or main RNG diverged at {step}")
        k=plan.target_kind(step);target[k]+=1
        if new[-1] not in gold[k]:raise ValueError("incorrect targeted draw")
        for ix in new:
            for cat,pool in gold.items():
                if ix in pool:sampled[cat]+=1
    return {"indices_sha256":sha(folder/"indices.json"),"training_replay_sha256":sha(replay),
        "checker_sha256":sha(Path(__file__)),"all_train_chat_trajectories":len(rows),"annotated_gold_turns":verified,
        "independent_turn_agreement":len(recorded),"false_positives":0,"false_negatives":0,"by_source":dict(kinds),
        "original_chat_trajectory_overlap_with_all_full_generalization_files":len(overlap),
        "generalization_sources_for_postfreeze_exclusion_only":files,"fixed_matrix_sha256":sha(matrix),
        "dry_run_updates":10000,"target_slots":dict(target),"dry_run_all_eight_slot_kind_exposures":dict(sampled),
        "baseline_first_seven_draws_and_main_RNG_identical_each_update":True}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--plan",type=Path,required=True)
    p.add_argument("--replay",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--official",type=Path,default=Path(__file__).resolve().parents[1]/"data/generalization-7m/v1")
    p.add_argument("--matrix",type=Path,default=BASE/"matrix/cases.jsonl");a=p.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    result=audit(a.plan,a.replay,a.official,a.matrix);write(a.out,result);print(json.dumps(result,ensure_ascii=False))
