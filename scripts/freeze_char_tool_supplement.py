"""Select original tool training trajectories for six fixed replay slots, independent of model predictions."""
import argparse
from collections import Counter, defaultdict
import hashlib
import heapq
import json
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

from run_char_identity_continuation import digest


ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"data/mixed-7m/v1/train.jsonl"
REPLAYS=[ROOT/"data/multihop-six-replay"/s/"replay.jsonl" for s in ("v1","v2-public-info-proof")]
MATRIX=ROOT/"out/reasoning-expansion/clean-goal-20261201/matrix/cases.jsonl"
FAMILIES={
    "math-follow": ("math-chain","threshold-math"),
    "math-three": ("three-math",),
    "weather-follow": ("weather-followup","error-recover","error-recover-two"),
    "city-choice": ("temp-hotter-weather","fact-gather"),
    "temperature": ("temp-sum","temp-compare","temp-advice"),
    "other-tool": ("rain-advice","tools-add","tools-mul","tools-weather","tools-time","tools-error","tools-no-call")}
FAMILY={kind:k for k,kinds in FAMILIES.items() for kind in kinds}


def canonical(messages):
    turns=[]
    for m in messages:
        text=unicodedata.normalize("NFKC",re.sub(r"^(?:【[^】]*】)+","",m["content"].strip()))
        text="".join(text.split())
        if text.startswith("调用:"):
            obj=json.loads(text[len("调用:"):])
            text="调用:"+json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"))
        turns.append([m["role"],text])
    return hashlib.sha256(json.dumps(turns,ensure_ascii=False,separators=(",",":")).encode()).digest()


def signature(r):
    kind=r.get("kind") or r["task"]
    msgs=r["messages"]
    calls=[json.loads(m["content"][len("调用："):]) for m in msgs
           if m["role"]=="assistant" and m["content"].startswith("调用：")]
    branch=""
    if kind=="temp-hotter-weather":
        branch="first-city" if calls[-1]["arguments"]["city"]==calls[0]["arguments"]["city"] else "second-city"
    elif kind=="temp-compare":
        branch=next((str(i+1) for i,c in enumerate(calls) if c["arguments"]["city"] in msgs[-1]["content"]),"tie")
    elif kind in ("three-math","math-chain","threshold-math"):
        carry=abs(calls[1]["arguments"]["a"])
        branch="carry-"+str(len(str(carry)))+"d"
    elif kind=="temp-advice":
        branch=msgs[-1]["content"]
    cell="/".join(x for x in (kind,str(len(msgs)),"+".join(c["name"] for c in calls) or "no-call",branch) if x)
    return FAMILY[kind],cell


def write(path,obj):
    path.write_bytes((json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    files=sorted((ROOT/"data/generalization-7m/v1").glob("*.generalization.jsonl"))
    previous=json.loads(REPLAYS[0].with_name("manifest.json").read_bytes())
    if {p.name for p in files} < set(previous["eval_files_sha256"]):
        raise ValueError("incomplete six-capability generalization exclusions")
    locks={}
    def keys(path):
        locks[path.relative_to(ROOT).as_posix()]=digest(path)
        with path.open("rb") as f:
            return {canonical(json.loads(l)["messages"]) for l in f}
    eval_keys=set().union(*(keys(p) for p in files))
    if not keys(MATRIX)<=eval_keys:
        raise ValueError("official matrix differs from full generalization files")
    old=set().union(*(keys(p) for p in REPLAYS))
    for p in files:
        if p.name in previous["eval_files_sha256"] and digest(p)!=previous["eval_files_sha256"][p.name]:
            raise ValueError("changed official eval file "+p.name)
    if digest(REPLAYS[0])!=previous["replay_sha256"] or digest(REPLAYS[1])!="fe7ffdded550c4fce87f3212bb23d9182d4cab5e6ad92cc29c601e2d635b2358":
        raise ValueError("unexpected reference replay")
    seen=set();excluded=Counter();counts=Counter();buckets=defaultdict(list);scanned=Counter()
    h=hashlib.sha256()
    with SOURCE.open("rb") as f:
        for n,line in enumerate(f,1):
            h.update(line)
            if b'"tools"' not in line:
                continue
            r=json.loads(line)
            if r["capability"]!="tools":
                continue
            family,cell=signature(r);scanned[cell]+=1
            key=canonical(r["messages"])
            reason="eval" if key in eval_keys else "old-replay" if key in old else "duplicate" if key in seen else ""
            if reason:
                excluded[reason]+=1
                continue
            seen.add(key);counts[cell]+=1
            # Bounded bottom-hash sample per native task, turn count, call signature and result branch.
            row=(-int.from_bytes(key[:16],"big"),n,cell,family)
            bucket=buckets[cell]
            if len(bucket)<64:
                heapq.heappush(bucket,row)
            elif row[0]>bucket[0][0]:
                heapq.heapreplace(bucket,row)
    if h.hexdigest()!=previous["source_sha256"] or sum(scanned.values())!=300000:
        raise ValueError("mixed training provenance changed")
    locks[SOURCE.relative_to(ROOT).as_posix()]=h.hexdigest()
    chosen={row[1]:row[2:] for bucket in buckets.values() for row in bucket}
    selected=Counter();slot=Counter();messages=Counter();selected_hashes=set()
    args.out.mkdir(parents=True,exist_ok=False)
    path=args.out/"supplement.jsonl"
    with SOURCE.open("rb") as f,path.open("xb") as out:
        for n,line in enumerate(f,1):
            if n not in chosen:continue
            r=json.loads(line);cell,family=chosen[n]
            if signature(r)!=(family,cell):raise ValueError("selection lookup changed")
            key=canonical(r["messages"])
            if key in eval_keys or key in old or key in selected_hashes:raise ValueError("overlapping selection")
            selected_hashes.add(key);selected[cell]+=1;slot[family]+=1;messages[len(r["messages"])]+=1
            item={"id":f"run1:{n}","capability":"tools","tool_family":family,"tool_cell":cell,
                  "task":r.get("kind") or r["task"],"messages":r["messages"]}
            out.write((json.dumps(item,ensure_ascii=False,separators=(",",":"))+"\n").encode())
    if set(slot)!=set(FAMILIES):raise ValueError("missing replay slot family")
    # The reservation tool returns only counts and input hashes.
    response=subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck",str(path)],
                            check=True,capture_output=True,text=True,encoding="utf-8")
    seal=json.loads(response.stdout)
    if seal["matched_reserved_names"]!=0 or list(seal["sources"].values())!=[digest(path)]:
        raise ValueError("reservation check failed")
    report={"source_rows":sum(scanned.values()),"source_files":locks,"generator_sha256":digest(Path(__file__)),
        "selection":"up to 64 smallest normalized dialog hashes per native cell, uniformly rotating cells per slot",
        "evaluation_used_only_for_dialog_exclusion":True,"normalized_eval_hashes":len(eval_keys),
        "excluded_occurrences":excluded,"scanned_by_cell":scanned,"eligible_unique_by_cell":counts,
        "exhausted_cells":sorted(set(scanned)-set(counts)),"selected_by_cell":selected,
        "selected_by_slot":slot,"messages_per_dialog":messages,"selected_rows":len(chosen),
        "overlap_with_old_or_eval":0,"rows_identical_to_source_messages":len(chosen),"reservation":seal,
        "supplement_sha256":digest(path)}
    write(args.out/"audit.json",report)
    print(json.dumps({k:report[k] for k in ("selected_rows","selected_by_slot","messages_per_dialog","exhausted_cells","supplement_sha256")},ensure_ascii=False))


if __name__=="__main__":
    main()
