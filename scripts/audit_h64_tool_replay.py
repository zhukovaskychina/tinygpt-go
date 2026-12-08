"""Offline tool-family scoring and H64 draw audit; emits case identifiers and error kinds, never training data."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import struct
import sys

from freeze_char_tool_supplement import FAMILY
from twohop_tool_slot_plan import ToolSampler, bucket, sha


ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"out/reasoning-expansion/clean-goal-20261201"
H=BASE/"twohop-H-training-audit-20261202/64"
G=ROOT/"out/twohop-whole-scene-h-20261202-v2/engine/g-role-v2"
REPLAY=ROOT/"data/multihop-six-replay/v2-public-info-proof/replay.jsonl"
SUPP=ROOT/"data/multihop-six-replay/tool-supplement-v1/supplement.jsonl"


def require(ok,msg):
    if not ok:raise ValueError(msg)


def read(p):
    return json.loads(p.read_bytes())


def rows(p):
    with p.open("rb") as f:yield from map(json.loads,f)


def family(row):
    if row.get("task") and row["task"]!="unspecified":
        return row["task"]
    m=row["messages"]
    tags=tuple(json.loads(v["content"][3:])["name"] for v in m[1::2] if v["content"].startswith("调用："))
    if not tags:return "tools-no-call"
    if tags==("get_weather",):return "rain-advice" if len(m)>4 else "tools-error" if "错误" in m[2]["content"] else "tools-weather"
    if tags==("get_weather","get_weather"):return "error-recover" if "错误" in m[2]["content"] else "weather-followup"
    if tags==("multiply","add"):return "threshold-math" if "按规则" in m[4]["content"] else "math-chain"
    mapping={("get_temperature","get_temperature","get_weather"):"temp-hotter-weather",
             ("get_temperature","get_temperature"):"temp-compare",("multiply","add","multiply"):"three-math",
             ("get_temperature","get_weather","get_time"):"fact-gather",("get_temperature","get_temperature","add"):"temp-sum",
             ("multiply","multiply"):"threshold-math",("get_weather","get_temperature"):"rain-advice",
             ("get_weather","get_weather","get_weather"):"error-recover-two",("get_temperature",):"temp-advice",
             ("add",):"tools-add",("multiply",):"tools-mul",("get_time",):"tools-time"}
    return mapping[tags]


def error_kind(row, original):
    text=row["predicted"];gold=row["target"]
    if gold.startswith("调用："):
        try:
            a=json.loads(text.removeprefix("调用："));b=json.loads(gold[3:])
        except (json.JSONDecodeError,TypeError):
            return "malformed-tool-call"
        if not isinstance(a,dict) or a.get("name")!=b["name"]:return "wrong-tool-or-call-structure"
        arg=a.get("arguments")
        if not isinstance(arg,dict):return "malformed-arguments"
        if "city" in b["arguments"] and arg.get("city")!=b["arguments"]["city"]:return "wrong-city-argument"
        return "wrong-call-arguments"
    calls=[json.loads(m["content"][3:]) for m in original["messages"] if m["content"].startswith("调用：")]
    cities={c["arguments"]["city"] for c in calls if "city" in c["arguments"]}
    if any(c in gold and c not in text for c in cities) and any(c in text and c not in gold for c in cities):
        return "different-city-in-final-text"
    if re.findall(r"-?\d+",text)!=re.findall(r"-?\d+",gold):
        return "numeric-result-or-operand-copy"
    return "free-text-content-or-format"


def run(dest):
    require(not dest.exists(),"output exists")
    sys.path.insert(0,str(G))
    from g_role_trainer import SupplementSampler
    s=read(H/"train/candidate.step64.json.meta.json")
    prefix=H/"ordered-prefix.bin"
    require(sha(prefix)==s["draw_sha256"]=="bd0fb5f76ea0409c0af3acc5fb115f72a672f40a8445e8af8a743e4e93fd261c","actual H64 draw identity")
    tool_source=list(rows(SUPP)); replay=list(rows(REPLAY))
    require(sha(REPLAY)==s["source_rows_sha256"]["replay"] and sha(SUPP)==s["source_rows_sha256"]["tool_supplement"],
            "actual replay identity")
    cases=BASE/"matrix/cases.jsonl"
    official=read(G/"g-lock.json")
    require(sha(cases)==official["external"]["a"]["matrix/cases.jsonl"],"official cases changed")
    matrix={"run1":BASE/"initial/raw/matrix-run1/raw.jsonl",
            "G6k":BASE/"single-fact-role-G-audit-20261202/step-6000/evaluations/step-6000/matrix/attempt-1/raw.jsonl",
            "H64":H/"evaluations/step-64/matrix/attempt-1/raw.jsonl"}
    require(sha(matrix["run1"])==official["six_references"]["run1"]["raw"],"baseline raw changed")
    prompts={r["line"]:r for r in rows(cases) if r["ability"]=="tools"}
    outcomes={label:defaultdict(list) for label in matrix}
    for label, path in matrix.items():
        for v in rows(path):
            if v["ability"]!="tools":continue
            native=prompts[v["line"]]
            require(v["target"]==native["messages"][v["turn"]]["content"] and v["ok"]==(v["predicted"]==v["target"]),
                    "tool reference or strict correctness differs")
            outcomes[label][v["line"]].append(v)
    classes=defaultdict(Counter);errors=[];transitions=Counter()
    for line,r in prompts.items():
        default=family(r)
        classes[default]["n"]+=1;fs={}
        for key in matrix:
            turns=sorted(outcomes[key][line],key=lambda x:x["turn"])
            require([t["turn"] for t in turns]==list(range(1,len(r["messages"]),2)),"partial replayed matrix case")
            first=next((t for t in turns if not t["ok"]),None)
            fs[key]=None if first is None else {"message_index":first["turn"],"assistant_ordinal":(first["turn"]+1)//2,
                                                "kind":error_kind(first,r),"all_wrong_message_indices":[t["turn"] for t in turns if not t["ok"]]}
            classes[default][key]+=first is None
        transitions["".join("1" if fs[k] is None else "0" for k in matrix)]+=1
        if any(fs.values()):errors.append({"line":line,"task":default,"family":FAMILY[default],"first_errors":fs})
    counts={k:sum(v[k] for v in classes.values()) for k in matrix}
    require(counts=={"run1":98,"G6k":93,"H64":92} and len(prompts)==100,"official tool totals changed")
    train=Counter(family(r) for r in replay if r["capability"]=="tools")
    eligible=Counter(r["task"] for r in tool_source)
    ordinary=Counter();control=Counter();priority=Counter();ordinary_inds=set();base_ids=set();new_ids=set()
    draws=list(struct.iter_unpack("<BI",prefix.read_bytes()));require(len(draws)==64*120,"short actual prefix")
    baseline=SupplementSampler(SUPP,42); repaired=ToolSampler(SUPP,42)
    all_first=Counter();all_after=Counter();paired_sha=__import__("hashlib").sha256()
    for step in range(1,65):
        batch=draws[(step-1)*120:step*120]
        require(all(k==13 for k,_ in batch[66:114]) and all(k==14 for k,_ in batch[114:]),"H source slots changed")
        for k,i in batch[66:114]:
            if replay[i]["capability"]=="tools":ordinary[family(replay[i])]+=1;ordinary_inds.add(i)
        old=baseline.draw();new=repaired.draw()
        require(repaired.last_control==old and [i for _,i in old]==[i for _,i in batch[114:]],"replayed supplement failed exact H64 match")
        require(all(o==n or tool_source[o[1]]["task"] in ("tools-add","tools-mul","tools-time") for o,n in zip(old,new)),
                "unspecified donor changed")
        for (k,i),(k2,j) in zip(old,new):
            control[tool_source[i]["task"]]+=1;priority[tool_source[j]["task"]]+=1;base_ids.add(i);new_ids.add(j)
            for ct,idx in ((all_first,i),(all_after,j)):
                b=bucket(tool_source[idx])
                if b:ct["/".join(b)]+=1
        paired_sha.update(b"".join(struct.pack("<BI",sidx,idx) for sidx,idx in [*batch[:114],*((14,i) for k,i in new)]))
    require(sum(ordinary.values())==512 and sum(control.values())==sum(priority.values())==384,"14-tool quota changed")
    return {"model_sha256":{"run1":official["six_references"]["run1"]["weight"],"G6k":s["init_sha256"],"H64":s["checkpoint_sha256"]},
        "case_file_sha256":sha(cases),"matrix_raw_sha256":{k:sha(v) for k,v in matrix.items()},"case_count":100,"strict_cases":counts,
        "transition_bits_run1_G6k_H64":transitions,"cases_by_native_task":classes,"first_errors":errors,
        "original_H64_prefix_sha256":sha(prefix),"same_steps_priority_full_trace_sha256":paired_sha.hexdigest(),
        "eligibility_ordinary":train,"eligibility_supplement":eligible,"ordinary_tool_draws":ordinary,
        "baseline_supplement_draws":control,"proposed_same_budget_draws":priority,
        "baseline_target_cells":all_first,"proposed_target_cells":all_after,"supplement_positions_replaced":repaired.plan.replaced,
        "baseline_uniform_replay_tool_distinct_rows":len(ordinary_inds),"baseline_supplement_distinct_rows":len(base_ids),
        "proposed_supplement_distinct_rows":len(new_ids),"no_inference_or_training":True}


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("--out",type=Path,required=True);args=a.parse_args()
    value=run(args.out)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf-8",newline="\n") as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write("\n")
