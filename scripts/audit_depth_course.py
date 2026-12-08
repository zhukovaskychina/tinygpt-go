"""Independently verify open depth controls, names, rendered samples, and historical shortcut."""
import argparse
import hashlib
import json
import random
import re
from collections import Counter,defaultdict
from itertools import groupby
from pathlib import Path

from audit_held_name_exposure import NameMatcher
from depth_course_format import ARMS,WORLDS,graphs,read_plans,rows
from depth_name_isolation import possible_reserved
from prepare_open_rewire import dist
from prepare_matched_binding_names import DATA,ROOT


def check(ok,why):
    if not ok:raise ValueError(why)


def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def parse(r):
    q=r["question"].removeprefix("【推理】").removeprefix("请根据已知信息回答。")
    *facts,query=q.split("。")
    def edge(text,query=False):
        m=re.fullmatch(r"([^比大小。]+)比([^比大小。]+)([大小])"+("吗？" if query else ""),text)
        check(m is not None,"malformed surface")
        a,b,s=m.groups()
        return (a,b) if s=="大" else (b,a)
    return [edge(v) for v in facts],edge(query,True),facts,query


def semantics(edges,x,y):
    forward,back=dist(edges,x,y),dist(edges,y,x)
    check(not (forward and back),"cyclic query")
    return ("是" if forward else "否" if back else "无法确定"),(forward or back)


def structure(plan):
    h=plan["h"]; worlds,queries=graphs(plan); es=worlds["base"]
    deg=lambda facts:(Counter(a for a,b in facts),Counter(b for a,b in facts))
    check(len(es)==3*h+6*plan["mixed"] and len(es)==len(set(es)),"fact count")
    check(len({frozenset(worlds[k]) for k in ("base","cut","sham")})==3,"world reused")
    for world in WORLDS:
        g=worlds[world]; da,db=deg(g)
        check(deg(es)==(da,db),"node degree changed")
        expected=(("是","否","无法确定","无法确定","是","否") if world!="cut" else
                  ("无法确定","无法确定","是","否","是","否"))
        for (x,y),want in zip(queries,expected,strict=True):
            label,d=semantics(g,x,y)
            check(label==want and d in (None,h),"label or exact shortest path wrong")
            check(x in da|db and y in da|db,"absent unknown endpoint")
            check(all(bool(da[n] and db[n])==plan["mixed"] for n in (x,y)),"endpoint stratum wrong")


def inspect_rows(plan,cohort):
    original={}
    cf=defaultdict(list)
    ns=plan["names"][cohort]
    for row in rows(plan,cohort):
        edges,(x,y),facts,query=parse(row)
        answer,d=semantics(edges,x,y)
        check(answer==row["answer"] and d in (None,plan["h"]),"wrong rendered label/depth")
        check({x,y}<={n for e in edges for n in e},"rendered absent endpoint")
        check(row["messages"]==[{"role":"user","content":row["question"]},{"role":"assistant","content":f"答案：{answer}。"}],"message drift")
        z=(row["arm"],row["cell"]); world=row["world"]
        if world=="base": original[z]=(edges,query,facts,row["answer"])
        else:
            old,q,fs,a=original[z]
            check(query==q,"query wording changed across worlds")
            if world in ("sham","rewrite"):check(a==answer,"invariance broken")
            if world in ("cut","sham"):
                text="。".join(facts);prev="。".join(fs)
                for n in (x,y):check([m.span() for m in re.finditer(n,text)]==[m.span() for m in re.finditer(n,prev)],"query entity text position moved")
            else:check(set(old)==set(edges) and fs!=facts,"rewriting changed evidence")
        if row["arm"]=="rename" and world=="base":
            m=dict(zip(*ns,strict=True))
            old=original["base",row["cell"]][0]
            check([(m[a],m[b]) for a,b in old]==edges,"full rename not bijective")
        cf[row["counterfactual_group"]].append(answer)
    check(all(len(v) in (2,3) and len(set(v))==len(v) for v in cf.values()),"sampler contrast has identical gold")


def two_names(p,ns):
    a,b=(ns[i] for i in p["focus"])
    return (b,a) if p["reverse_focus"] else (a,b)


def check_names(p,ns):
    check(len(set(ns))==len(ns)==p["n"],"duplicate identities")
    a,b=two_names(p,ns); group=p["profile"]
    if group=="same_first":check(a[0]==b[0],"first-character collision lost")
    if group=="same_last":check(a[-1]==b[-1],"last-character collision lost")
    if group=="nested":check(b.startswith(a) and b!=a,"nested pair lost")
    if group=="ordinary":check(not set(a)&set(b),"broad focal names collide")


def historical():
    from audit_multihop_answer import parse_question
    output={}
    for h in range(3,10):
        path=DATA/f"reasoning-multihop-pool/v1/eval-holdout.hops{h}.jsonl"
        n=good=0
        with path.open(encoding="utf8") as f:
            for r in map(json.loads,f):
                e,x,y=parse_question(r["question"])
                left={a for a,b in e};right={b for a,b in e}
                ans=("是" if x in left-right and y in right-left else
                     "否" if y in left-right and x in right-left else "无法确定")
                n+=1;good+=ans==r["answer"]
        output[str(h)]={"old_opened_file":path.relative_to(ROOT).as_posix(),"sha256":sha(path),"degree_only_correct":good,"n":n}
    return output


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ("pack","names","synthetic","out"):ap.add_argument("--"+k,type=Path,required=True)
    ap.add_argument("--sample-per-stratum",type=int,default=9)
    a=ap.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    m=json.loads((a.pack/"manifest.json").read_bytes()); src=json.loads(a.names.read_bytes()); syn=json.loads(a.synthetic.read_bytes())
    check(sha(a.names)==m["name_inventory_sha256"] and sha(a.synthetic)==m["synthetic_inventory_sha256"],"name inventory mismatch")
    new_names={v for row in syn["nested_families"] for v in row[2:]}|{row[1] for row in syn["fillers"]}
    novel=set(src["public_novel"]); detector=NameMatcher(sorted(new_names|novel))
    rank={c:r["source_quartile"] for c,r in json.loads((DATA/"reasoning-diagnostics/char-identity-course-v1/character-frequencies.json").read_bytes()).items()}
    report={};open_rosters=set();train_rosters=set();used_nested=set()
    originals=Counter()
    for h in range(3,10):
        stage=m["depths"][str(h)];visible=set(); training_by_id={}
        for record in stage.values():
            if isinstance(record,dict) and "file" in record:check(sha(a.pack/record["file"])==record["sha256"],"input hash drift")
        with (a.pack/stage["train"]["file"]).open("rb") as f:
            for sid,g in groupby(f,key=lambda raw:json.loads(raw)["scene"]):
                group=list(g); rr=[json.loads(z) for z in group]
                check(len(rr)==48,"training row count")
                for r in rr:
                    edges,(x,y),_,_=parse(r);gold,d=semantics(edges,x,y)
                    check(gold==r["answer"] and d in (None,h),"training oracle failed")
                    for msg in r["messages"]:
                        check(not next(detector.hits(msg["content"]),None) and not possible_reserved(msg["content"]),"training name contamination")
                    if r["cell"]=="forward-loss" and r["world"]=="base":
                        roster=tuple(sorted({n for pair in edges for n in pair}))
                        check(roster not in train_rosters and roster not in open_rosters,"duplicate training roster")
                        visible.update(roster);train_rosters.add(roster)
                training_by_id[sid]=hashlib.sha256(b"".join(group)).digest()
        for p in read_plans(a.pack/stage["fit"]["file"]):
            want=hashlib.sha256(b"".join((json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n").encode() for r in rows(p,"training"))).digest()
            check(training_by_id[p["id"]]==want,"fit rows differ from actual training file")
        stats=Counter();prefix_pairs=defaultdict(set);maxchars=0; todo=defaultdict(list)
        for p in read_plans(a.pack/stage["open"]["file"]):
            structure(p)
            cohorts=list(p["names"]); control=p["names"][cohorts[0]]
            for cohort,arms in p["names"].items():
                check(not set(arms[0])&set(arms[1]),"names reused across rename arms")
                stats[cohort]+=1;stats[cohort+"/"+p["profile"]]+=1
                for arm,ns in enumerate(arms):
                    check_names(p,ns)
                    check(list(map(len,ns))==list(map(len,control[arm])),"cohort per-node length mismatch")
                    roster=tuple(sorted(ns))
                    check(roster not in train_rosters and roster not in open_rosters,"shared roster across scenes")
                    open_rosters.add(roster)
                    check(all(not possible_reserved(n) for n in ns),"possible sealed-name grammar present")
                    expected=visible if cohort.startswith("familiar") else novel if cohort=="public_novel" else new_names
                    check(set(ns)<=expected,"cross-cohort name")
                    if cohort=="synthetic_nested":
                        for n,fm in zip(ns,control[arm],strict=True):
                            check([rank[ch] for ch in n]==[rank[ch] for ch in fm],"character frequency quartile mismatch")
                        pair=two_names(p,ns);check(not used_nested&set(pair),"synthetic family reused")
                        used_nested.update(pair)
                    if p["profile"]=="nested":prefix_pairs[cohort].add(two_names(p,ns))
                    # Edge counts and each node's incidence are invariant across all worlds.
                    edges,qs=graphs(p);nodes=Counter(n for edge in edges["base"] for n in edge)
                    lens=sum(nodes[i]*len(ns[i]) for i in nodes)+3*len(edges["base"])
                    size=len("请根据已知信息回答。")+len("【推理】")*p["tag"]+lens+max(len(ns[i])+len(ns[j])+4 for i,j in qs)
                    maxchars=max(maxchars,size)
                todo[cohort,p["profile"],p["mixed"]].append(p)
        rng=random.Random(f"2026120334/{h}")
        nchecked=0
        for (c,_,_),group in todo.items():
            for p in rng.sample(group,min(len(group),a.sample_per_stratum)):
                inspect_rows(p,c);nchecked+=48
        check(stats["familiar"]==stats["public_novel"]==stage["open"]["existing_names_scenes_per_cohort"],"primary scene cardinality")
        check(stats["synthetic_nested"]==stats["familiar_nested_control"]==stage["open"]["extra_synthetic_scenes"],"extra scene cardinality")
        check(maxchars+128<=1024,"context budget exceeded")
        report[str(h)]={"scenes":dict(stats),"frozen_training_names":len(visible),"distinct_nested_focal_pairs":{k:len(v) for k,v in prefix_pairs.items()},
                        "full_rendered_rows_independently_checked":nchecked,"maximum_user_prompt_characters":maxchars,"all_training_dialogs_checked":stage["train"]["rows"]}
        print(h,nchecked,maxchars,flush=True)
    check(all(not possible_reserved(s) for s in ("【推理】请根据已知信息回答。","比大小吗？。","答案：是。否。无法确定。")),"reserved template stem")
    check(not open_rosters&train_rosters,"train/open collision")
    out={"status":"passed","depths":report,"historical_degree_shortcut":historical(),"train_open_roster_overlap":0,
         "screened_training_literal_hits":0,"sealed_files_opened":0,"synthetic_distinct_focus_names":len(used_nested),
         "independent_audit_sha256":sha(Path(__file__)),"manifest_sha256":sha(a.pack/"manifest.json")}
    a.out.write_bytes(json.dumps(out,ensure_ascii=False,indent=2).encode()+b"\n")


if __name__=="__main__":
    main()
