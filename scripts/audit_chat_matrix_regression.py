"""Compare the same chat trajectories and teacher-forced history turns across frozen matrix outputs."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re


EXPR=re.compile(r"(抱歉，)?(-?\d+)(加|减|乘)(-?\d+)等于(-?\d+)(个?)。")
BASE=Path(__file__).resolve().parents[1]/"out/reasoning-expansion/clean-goal-20261201"
RAW={"run1":BASE/"initial/raw/matrix-run1/raw.jsonl","A":BASE/"foundation-10k-final/raw/binding-foundation/final-matrix/raw.jsonl"}


def hashfile(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def text(s):
    return "".join(s.split())


def category(q,t):
    if EXPR.fullmatch(t):
        if q.startswith("不对"):return "arithmetic/current-turn-explicit-correction"
        if q.startswith(("再","那如果","如果又")):return "arithmetic/previous-turn-operand"
        return "arithmetic/current-turn-both-operands"
    if "乌拉尔的野兔" in t or "zhukovasky" in t:return "persona/name"
    if "上海" in t:return "persona/city"
    if "三年级" in t:return "persona/grade"
    return "ordinary-chat"


def arithmetic_error(gold,pred):
    x,y=EXPR.fullmatch(gold),EXPR.fullmatch(pred)
    if not x:return "non-arithmetic-text"
    if not y:return "equation-format-mismatch"
    prefix,a,op,b,target,unit=x.groups();pref2,c,op2,d,ans,unit2=y.groups()
    if (prefix,op,unit)!=(pref2,op2,unit2):return "equation-format-or-operator"
    if (a,b)!=(c,d):return "operand-and-result" if target!=ans else "operand-only"
    return "result-only" if target!=ans else "exact"


def read_matrix(path,cases):
    indexed={}
    with path.open("rb") as f:
        for r in map(json.loads,f):
            if r["ability"]!="chat":continue
            key=r["line"],r["turn"]
            good=text(r["predicted"])==text(r["target"])
            if key not in cases or key in indexed or cases[key]["target"]!=r["target"] or good!=r["ok"] or good!=r["exact"] or r["kind"]!="text":
                raise ValueError(f"raw matrix mismatch: {path} {key}")
            indexed[key]=r
    if set(indexed)!=set(cases):raise ValueError("incomplete chat raw")
    return indexed


def stats(items):
    return {"n":len(items),**{m:sum(r[m] for r in items) for m in ("run1","A","candidate")},
            "A_correct_to_candidate_wrong":sum(r["A"] and not r["candidate"] for r in items),
            "A_wrong_to_candidate_correct":sum(not r["A"] and r["candidate"] for r in items)}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    source=BASE/"matrix/cases.jsonl"
    if hashfile(source)!="ca9f444c2066c97991b9349d0d66238a1747e0d09ab51ad7c9b3afb4ff4497a5":raise ValueError("cases changed")
    cases={}
    for row in map(json.loads,source.read_bytes().splitlines()):
        if row["ability"]!="chat":continue
        msgs=row["messages"]
        for t in range(1,len(msgs),2):
            cases[row["line"],t]={"target":msgs[t]["content"],"question":msgs[t-1]["content"],"total_turns":len(msgs)//2}
    sources={**RAW,"candidate":a.candidate}
    all_raw={k:read_matrix(v,cases) for k,v in sources.items()}
    turns=[];by=defaultdict(list)
    for (line,t),item in sorted(cases.items()):
        correct={k:v[line,t]["ok"] for k,v in all_raw.items()};pred=all_raw["candidate"][line,t]["predicted"]
        kind=category(item["question"].removeprefix("【对话】"),item["target"])
        r={"line":line,"turn_index":t,"assistant_turn":(t+1)//2,"total_turns":item["total_turns"],
           "category":kind,**correct,"candidate_error":None if correct["candidate"] else arithmetic_error(item["target"],pred)}
        if correct["A"]!=correct["candidate"]:
            r["trace"]={k:v[line,t]["predicted"] for k,v in all_raw.items()};r["gold"]=item["target"]
        turns.append(r);by[line].append(r)
    trajectories=[{"line":line,"total_turns":len(items),**{m:all(r[m] for r in items) for m in all_raw}}
                  for line,items in by.items()]
    if len(trajectories)!=100:raise ValueError("expected exactly 100 dialogues")
    switches={r["line"]:("lost" if r["A"] and not r["candidate"] else "gained" if not r["A"] and r["candidate"] else "stable")
              for r in trajectories}
    for r in turns:r["trajectory_transition"]=switches[r["line"]]
    for k,v in sources.items():
        official=json.loads(v.with_name("summary.json").read_bytes())["chat"]
        if (stats(turns)[k]!=official["turns_correct"] or stats(trajectories)[k]!=official["cases_correct"] or
                len(turns)!=official["turns"] or len(trajectories)!=official["cases"]):raise ValueError("official score mismatch")
    losses=[r for r in turns if r["A"] and not r["candidate"]]
    clipped=[r for r in losses if r["trajectory_transition"]=="lost"]
    ds={k:sum(r["category"]==k for r in clipped) for k in sorted(set(r["category"] for r in clipped))}
    summary={"denominator":"all assistant turns conditioned on gold history; complete dialogue requires every assistant turn exact",
           "inputs":{str(v):hashfile(v) for v in [source,*sources.values()]},"turns":stats(turns),"trajectories":stats(trajectories),
           "by_category":{k:stats([r for r in turns if r["category"]==k]) for k in sorted({r["category"] for r in turns})},
           "by_assistant_turn":{k:stats([r for r in turns if r["assistant_turn"]==k]) for k in sorted({r["assistant_turn"] for r in turns})},
           "A_wins_candidate_losses_by_error":dict(Counter(r["candidate_error"] for r in losses)),
           "whole_dialog_lost_by_error":dict(Counter(r["candidate_error"] for r in clipped)),
           "whole_dialog_lost_by_category":ds,"whole_dialog_lost_ids":sorted(n for n,v in switches.items() if v=="lost"),
           "whole_dialog_gained_ids":sorted(n for n,v in switches.items() if v=="gained")}
    a.out.mkdir(parents=True,exist_ok=False)
    for name,data in (("trajectories",trajectories),("turns",turns)):
        (a.out/(name+".jsonl")).write_bytes("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in data).encode())
    (a.out/"summary.json").write_bytes((json.dumps(summary,ensure_ascii=False,indent=2)+"\n").encode());print(summary["trajectories"],summary["turns"])


if __name__=="__main__":main()
