"""Freeze same-graph controls that separately rename queried and unqueried entities."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import re

from eval_binding_multihop import sha


INTRO="请根据已知信息回答。"
FACT=re.compile(r"([^比。]+)比([^比。]+)([大小])")
MODES=("query","others","both")


def parse(q):
    if not q.startswith(INTRO) or not q.endswith("吗？"):
        raise ValueError("unknown prompt format")
    body=q[len(INTRO):-2].split("。")
    return [FACT.fullmatch(s).groups() for s in body]


def render(parts,mapping):
    return INTRO+"。".join(mapping.get(a,a)+"比"+mapping.get(b,b)+t for a,b,t in parts)+"吗？"


def name_map(old,bank,rng,excluded):
    mapping={}
    for name in sorted(old):
        choices=list(bank[len(name)])
        rng.shuffle(choices)
        for candidate in choices:
            if not any(x in candidate or candidate in x for x in (*excluded,*mapping.values())):
                mapping[name]=candidate
                break
        else:
            raise ValueError("too few alternative names at a fixed width")
    return mapping


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    manifest=json.loads((a.pack/"manifest.json").read_bytes())
    paths={s:a.pack/(s+".jsonl") for s in ("train","open","fit")}
    hashes={s:sha(path) for s,path in paths.items()}
    if any(hashes[s]!=manifest["files"][path.name]["sha256"] for s,path in paths.items()):
        raise ValueError("source pack changed")
    def load(path):
        return list(map(json.loads,path.read_bytes().splitlines()))
    train=load(paths["train"])
    opened=load(paths["open"])
    fit=load(paths["fit"])
    training_prompts={r["question"] for r in train}
    forbidden=training_prompts|{r["question"] for r in opened}
    if not all(r["question"] in training_prompts for r in fit):
        raise ValueError("fit cases must be exact training prompts")
    pools=defaultdict(set)
    for row in train:
        for left,right,_ in parse(row["question"]):
            for name in (left,right):
                pools[len(name)].add(name)
    pools={k:sorted(v) for k,v in pools.items()}
    grouped=defaultdict(list)
    for r in fit:
        grouped[r["scene"]].append(r)
    if len(grouped)!=120 or any(len(rs)!=12 for rs in grouped.values()):
        raise ValueError("incomplete scene registry")
    generated={m:[] for m in MODES}
    mappings=[]
    for scene,rows in grouped.items():
        original={name for r in rows for a,b,_ in parse(r["question"]) for name in (a,b)}
        blocked=set(original)
        for rep in ("base","augmented"):
            sub=[r for r in rows if r["representation"]==rep]
            parsed=[parse(r["question"]) for r in sub]
            names={x for a,b,_ in parsed[0][:-1] for x in (a,b)}
            queries=set(parsed[0][-1][:2])
            if any(set(t[-1][:2])!=queries or {x for a,b,_ in t[:-1] for x in (a,b)}!=names for t in parsed):
                raise ValueError("query pair or source roster changed across worlds")
            rng=random.Random("fit-naming-factorial-v1/"+scene+"/"+rep)
            for attempt in range(30):
                full=name_map(names,pools,rng,blocked)
                choices={"query":{k:v for k,v in full.items() if k in queries},
                         "others":{k:v for k,v in full.items() if k not in queries},
                         "both":full}
                rewritten={m:[render(t,c) for t in parsed] for m,c in choices.items()}
                if all(not (set(strings)&forbidden) for strings in rewritten.values()):
                    break
            else:
                raise ValueError("could not produce disjoint prompt strings")
            for m,strings in rewritten.items():
                inverse={v:k for k,v in choices[m].items()}
                for old,q in zip(sub,strings,strict=True):
                    old_query=old["question"]
                    if len(q)!=len(old_query) or q==old_query or render(parse(q),inverse)!=old_query:
                        raise ValueError("not an invertible, length-preserving renaming")
                    if (q.rsplit("。",1)[-1]==old_query.rsplit("。",1)[-1])!=(m=="others"):
                        raise ValueError("unexpected change of the literal query")
                    generated[m].append({**old,"question":q,"messages":[{"role":"user","content":q},old["messages"][1]]})
            mappings.append({"scene":scene,"representation":rep,"query_entities":sorted(queries),"all":full})
            blocked.update(full.values())
    a.out.mkdir(parents=True,exist_ok=False)
    case_ids=[r["id"] for r in fit]
    files={}
    for mode,rows in generated.items():
        folder=a.out/mode;folder.mkdir()
        by_id={r["id"]:r for r in rows}
        if len(by_id)!=1440 or set(by_id)!=set(case_ids):
            raise ValueError("incomplete paired cases")
        destination=folder/"fit.jsonl"
        with destination.open("x",encoding="utf8",newline="\n") as f:
            for key in case_ids:
                f.write(json.dumps(by_id[key],ensure_ascii=False,separators=(",",":"))+"\n")
        files[mode]=sha(destination)
        (folder/"manifest.json").write_text(json.dumps({"files":{"fit.jsonl":{"sha256":files[mode],"rows":1440}},
            "panel":"counterfactual edit of fit-source cases; rewritten texts not in the registered training corpus",
            "source_sha256":hashes,"mode":mode},ensure_ascii=False,indent=2),encoding="utf8")
    (a.out/"mappings.json").write_text(json.dumps(mappings,ensure_ascii=False,indent=2),encoding="utf8")
    audit={"script":sha(__file__),"source_sha256":hashes,"fit_scenes":len(grouped),"mappings":len(mappings),
           "training_pool_by_width":{k:len(v) for k,v in pools.items()},"cases_sha256":files,"one_to_one_and_invertible":True,
           "exact_rewritten_prompts_in_source_train_or_open":0,"mapping_sha256":sha(a.out/"mappings.json")}
    (a.out/"audit.json").write_text(json.dumps(audit,indent=2),encoding="utf8")
    print(json.dumps(audit,ensure_ascii=False))


if __name__=="__main__":
    main()
