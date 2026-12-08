"""Count native chat arithmetic and reconstruct the original C replay draws. No training examples are emitted."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

import train_char_identity_tools as trainer
from audit_chat_matrix_regression import BASE,EXPR,category,hashfile
from freeze_char_tool_supplement import canonical


ROOT=Path(__file__).resolve().parents[1];DATA=ROOT/"data"
CURRENT=DATA/"multihop-six-replay/v2-public-info-proof/replay.jsonl"
PREVIOUS=DATA/"multihop-six-replay/v1/replay.jsonl"
FULL=DATA/"mixed-7m/v1/train.jsonl"
HELD=DATA/"generalization-7m/v1"
CHAR=DATA/"reasoning-diagnostics/char-identity-course-v1"
OLD=DATA/"reasoning-diagnostics/entity-binding-curriculum-v1"
BONUS=DATA/"multihop-six-replay/tool-supplement-v1/supplement.jsonl"
NEW=[*(CHAR/f"train-{s}.jsonl" for s in ("echo","copy","identity","index")),OLD/"train-binding.jsonl",
     DATA/"reasoning-diagnostics/name-partner-binding-v1/train.jsonl",OLD/"train-hops1.jsonl",OLD/"train-hops2.jsonl"]


def native_features(row):
    msg=row["messages"];turns=Counter()
    for i in range(1,len(msg),2):
        gold=msg[i]["content"];q=msg[i-1]["content"].removeprefix("【对话】")
        turns["all-assistant-turns"]+=1
        m=EXPR.fullmatch(gold)
        if not m:continue
        kind=category(q,gold).split("/")[-1];prefix,x,op,y,z,unit=m.groups()
        for k in ("native-equation",kind,kind+"/"+op):turns[k]+=1
        if kind=="previous-turn-operand" and len(x.lstrip("-"))>=3:turns["history-operand-at-least-three-digits"]+=1
        if kind=="previous-turn-operand" and i>=5:turns["history-operand-third-or-later-assistant"]+=1
    return turns


class Totals:
    def __init__(self):
        self.rows=Counter();self.turns=Counter()

    def add(self,tally,weight=1):
        self.rows.update({k:weight for k in tally});self.turns.update({k:v*weight for k,v in tally.items()})

    def result(self):
        return {"trajectories_with_at_least_one":dict(self.rows),"assistant_turns":dict(self.turns)}


def reconstruct(snapshots):
    final=snapshots[10000]
    if hashfile(Path(trainer.__file__))!=final["inputs"]["trainer"]["sha256"]:
        raise ValueError("C trainer changed")
    paths=[*NEW,CURRENT,BONUS];tags=[*(f"new{i}" for i in range(8)),"replay","tool_supplement"]
    corp=[]
    for i,(p,tag) in enumerate(zip(paths,tags,strict=True)):
        if hashfile(p)!=final["inputs"][tag]["sha256"]:raise ValueError("C input changed "+str(p))
        corp.append(trainer.Corpus(p,None,"",lambda *unused:([0,1],[False,True]),8,replay=tag=="replay"))
    old,bonus=corp[-2:];chat=set(old.by_cap["chat"])
    supp=trainer.SupplementSampler(BONUS,final["seed"]);rng=random.Random(final["seed"])
    used=[0]*8;draws=Counter();states={}
    for step in range(1,10001):
        selected,counts,_=trainer.sample_update(rng,corp[:8],final["source_weights"],old,bonus,supp)
        cs=[i for src,i in selected if src is old and i in chat]
        if len(cs)!=8:raise ValueError("incorrect chat count")
        used=[x+y for x,y in zip(used,counts)];draws.update(cs)
        if step in snapshots:
            if snapshots[step]["new_rows_consumed"]!=used:raise ValueError("actual source counts differ")
            states[step]=draws.copy()
    return states


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    sidecars={6000:BASE/"char-6k-roles-rewire/C6k/meta.json",10000:BASE/"char-c-10k-final/train/candidate.json.meta.json"}
    meta={k:json.loads(p.read_bytes()) for k,p in sidecars.items()};draws=reconstruct(meta)
    inputs={str(k.relative_to(ROOT)):hashfile(k) for k in (*sidecars.values(),CURRENT,PREVIOUS)}
    report={};old_keys=set();old_chat={};new_chat={}
    for path,by_id in ((PREVIOUS,old_chat),(CURRENT,new_chat)):
        with path.open("rb") as f:
            for row in map(json.loads,f):
                key=canonical(row["messages"]);old_keys.add(key)
                if row["capability"]=="chat":by_id[row["id"]]=key
    if new_chat!=old_chat or len(old_chat)!=4000:raise ValueError("original chat pool changed")
    replay=Totals();by_step={k:Totals() for k in draws};tasks=Counter();task_eqs=Counter()
    with CURRENT.open("rb") as f:
        for i,row in enumerate(map(json.loads,f)):
            if row["capability"]!="chat":continue
            ft=native_features(row);replay.add(ft);tasks[row["task"]]+=1
            if "native-equation" in ft:task_eqs[row["task"]]+=1
            for k,z in by_step.items():z.add(ft,draws[k][i])
    report["current_chat_pool"]=replay.result();report["chat_pool_by_source_task"]=dict(tasks)
    report["chat_native_equation_rows_by_source_task"]=dict(task_eqs)
    report["actual_chat_draws"]={k:{"distinct_chat_rows":len(draws[k]),"draw_range":[min(draws[k].values()),max(draws[k].values())],
        **z.result()} for k,z in by_step.items()}
    exclusions=set()
    for path in sorted(HELD.glob("*.generalization.jsonl")):
        with path.open("rb") as f:exclusions.update(canonical(r["messages"]) for r in map(json.loads,f))
        inputs[str(path.relative_to(ROOT))]=hashfile(path)
    matrix=BASE/"matrix/cases.jsonl";samples=Totals()
    for row in map(json.loads,matrix.read_bytes().splitlines()):
        if canonical(row["messages"]) not in exclusions:raise ValueError("frozen matrix differs from full generalization files")
        if row["ability"]=="chat":samples.add(native_features(row))
    inputs[str(matrix.relative_to(ROOT))]=hashfile(matrix);report["matrix_chat"]=samples.result()
    unique=set();available=Totals();allchat=Totals();h=hashlib.sha256();ex=Counter()
    with FULL.open("rb") as f:
        for line in f:
            h.update(line)
            if b'"chat"' not in line:continue
            row=json.loads(line)
            if row["capability"]!="chat":continue
            ft=native_features(row);allchat.add(ft)
            key=canonical(row["messages"])
            if key in exclusions:ex["normalized-evaluation-trajectory"]+=1;continue
            if key in old_keys:ex["normalized-old-replay-trajectory"]+=1;continue
            if key in unique:ex["duplicate-source-trajectory"]+=1;continue
            unique.add(key);available.add(ft)
    if h.hexdigest()!="1e71908497e5bd3f88c33c22dcf8d27f42a009434a356067c1003eaf19aea94c" or allchat.rows["all-assistant-turns"]!=200000:
        raise ValueError("unexpected source")
    inputs[str(FULL.relative_to(ROOT))]=h.hexdigest();report.update(mixed_training_chat=allchat.result(),
        eligible_unselected_unique_training_chat=available.result(),excluded_occurrences=dict(ex),inputs=inputs,
        no_training_output=True,metric_scope="exact native Chinese equation answer templates only; reports row support and assistant-turn counts")
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/"replay-audit.json").write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+"\n").encode())
    print(json.dumps({"old":replay.rows,"available":available.rows},ensure_ascii=False))


if __name__=="__main__":main()
