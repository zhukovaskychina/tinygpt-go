"""Independently read the printed small worlds, validate graph changes and measure finite-panel shortcuts."""
import argparse
from collections import Counter, defaultdict, deque
from itertools import product
import json
from pathlib import Path
import re
import subprocess
import sys

from audit_entity_bridge import inspect_question
from audit_held_name_exposure import NameMatcher
from audit_k_twohop_printed_worlds import parse as old_k_parse
from depth_name_isolation import possible_reserved
from prepare_char_identity_course import read_checkpoint_vocab
from seal_name_corpus import screen
from verify_role_expansion import DIAG, ROOT, old_data, public_names, read, records, require, sha

PREFIX = "请根据已知信息回答。"
REPS = ("base","augmented")
WORLDS = ("positive","negative","unknown")
CELLS = ("forward","reverse")
STAGES = ("direct","turn","rewire")
LABELS = {"是","否","无法确定"}
PAIR = re.compile(r"([^比大小。？]+)比([^比大小。？]+)([大小])")


def distance(edges, start, end):
    adj = defaultdict(list)
    for u,v in edges:
        adj[u].append(v)
    queue = deque([(start,0)])
    seen = {start}
    while queue:
        item,depth = queue.popleft()
        if item == end:
            return depth
        for n in adj[item]:
            if n not in seen:
                seen.add(n)
                queue.append((n,depth+1))
    return None


def signed(clause):
    l,r,sign = clause
    return (l,r) if sign=="大" else (r,l)


def parse(text):
    require(text.startswith(PREFIX) and text.endswith("吗？"),"prompt contract changed")
    *facts,last = text[len(PREFIX):-2].split("。")
    items = [PAIR.fullmatch(s) for s in (*facts,last)]
    require(facts and all(items),"unparsed fact or question")
    *printed,question = [m.groups() for m in items]
    edges = frozenset(map(signed,printed))
    named = {v for e in edges for v in e}
    require(len(edges)==len(printed) and set(question[:2])<=named and
            all(2<=len(n)<=4 and not any(n in m for m in named-{n}) for n in named),"invalid or absent entity")
    require(all(distance(edges,v,u) is None for u,v in edges),"cycle/self edge")
    a,b = signed(question)
    fwd,back = distance(edges,a,b),distance(edges,b,a)
    shortest = fwd if fwd is not None else back
    gold = "是" if fwd is not None else "否" if back is not None else "无法确定"
    return tuple(printed),question,edges,frozenset(named),gold,shortest


def degrees(edges):
    names = {n for e in edges for n in e}
    return {n:(sum(b==n for a,b in edges),sum(a==n for a,b in edges)) for n in names}


def key(edges,question):
    return frozenset(edges),tuple(question)


def prior(new_keys,new_strings):
    report = {}
    for split,stage in product(("train","dev"),("one","two")):
        p = DIAG/"entity-bridge-course-v2"/f"{split}-{stage}.jsonl"
        counts = Counter()
        labels = defaultdict(set)
        for r in records(p):
            if r["facet"] not in ("yes","no","unknown","probe_a","probe_b") and not r["facet"].startswith("probe_"):
                continue
            old = inspect_question(r["question"])
            if len(old.anchors)!=2:
                continue
            a,b = old.anchors
            query = (b,a) if old.query.endswith("小吗？") else (a,b)
            require(key(old.facts,query) not in new_keys and r["question"] not in new_strings,"old bridge question reused")
            labels[r["scene"],r["view"],old.query].add(old.gold)
            if r["facet"] in ("yes","no","unknown"):
                names = {n for e in old.facts for n in e}
                proof = distance(old.facts,*query) or distance(old.facts,*query[::-1])
                tag = f"proof-{proof}" if proof else ("both-present" if {a,b}<=names else "missing-in-facts")
                counts[old.gold+"/"+tag] += 1
        report[p.name] = dict(sha256=sha(p), explicit_label_rows=dict(sorted(counts.items())),
                               worlds_per_identical_query=dict(Counter(map(len,labels.values()))))
    for version,split in product(("v1","v2"),("train","open")):
        p=DIAG/("twohop-paired-structure-k-"+version)/(split+".jsonl")
        labels=defaultdict(set)
        for r in records(p):
            k=old_k_parse(r["question"])
            require(key(k.edges,signed(k.query)) not in new_keys and r["question"] not in new_strings,"old K question reused")
            labels[r["scene"],r["representation"],k.query].add(k.gold)
        report[version+"/"+split] = dict(sha256=sha(p),worlds_per_identical_query=dict(Counter(map(len,labels.values()))))
    return report


def audit_scene(rows,reg,features):
    require(len(rows)==12 and len({r["id"] for r in rows})==12,"wrong twelve-row scene")
    one=rows[0]
    scene,stage,layout=one["scene"],one["stage"],one["layout"]
    groups={}
    for r in rows:
        facts,q,edges,ns,gold,hops=parse(r["question"])
        require(r["scene"]==scene and r["answer"]==gold and
                r["messages"]==[dict(role="user",content=r["question"]),dict(role="assistant",content="答案："+gold+"。")],
                "printed evidence disagrees with supervised target")
        require(hops==(None if gold=="无法确定" else 1 if stage=="direct" else 2),"wrong proof length or direct shortcut")
        require(2<=len(edges)<=6 and 3<=len(ns)<=6,"size contract")
        require(not any(possible_reserved(m["content"]) for m in r["messages"]),"reserved grammar in text")
        s = r["representation"],r["world"],r["cell"]
        require(s not in groups and all(r[k]==one[k] for k in ("cohort","stage","layout","blocker","width")),"metadata changed")
        require(r["group"]==scene+"/"+s[0] and r["counterfactual_group"]==r["group"]+"/"+s[2],"group contract")
        groups[s]=facts,q,edges,ns
        weak = frozenset(tuple(sorted(e)) for e in edges)
        deg = degrees(edges)
        endpoint = tuple(deg[n] for n in signed(q))
        ds = tuple(sorted(deg.values()))
        comps = tuple(c for _,_,c in facts)
        indices = tuple((l==q[0],l==q[1],rr==q[0],rr==q[1]) for l,rr,_ in facts)
        sig = {"literal_query":q,"query_unsigned_edges":(q,weak),"weak_distance":(q,distance(edges|{(b,a) for a,b in edges},*q[:2])),
               "query_endpoint_degrees_global_hist_sign_count":(q,endpoint,ds,comps.count("大")),
               "query_endpoint_fact_slots":(q,indices),"fact_sign_order_only":(q,comps)}
        for method,value in sig.items():
            features[stage,layout,method][scene,r["representation"],value][gold]+=1
    require(set(groups)==set(product(REPS,WORLDS,CELLS)),"incomplete crossed design")
    for rep in REPS:
        for cell in CELLS:
            require(len({groups[rep,w,cell][1] for w in WORLDS})==1,"changed literal query")
            require({r["answer"] for r in rows if r["representation"]==rep and r["cell"]==cell}==LABELS,"unbalanced query triad")
        for w in WORLDS:
            f,q,ed,ns=groups[rep,w,"forward"]
            f2,q2,_,_=groups[rep,w,"reverse"]
            require(f==f2 and q[:2]==q2[:2][::-1] and q[2]==q2[2],"reverse is not opposite query")
        p,q,pedge,nodes=groups[rep,"positive","forward"]
        neg=groups[rep,"negative","forward"][2]
        u,_,unknown,uns=groups[rep,"unknown","forward"]
        require(all(v[3]==nodes for k,v in groups.items() if k[0]==rep),"name changed across worlds")
        a,b=q[:2]
        weak = lambda edges: {tuple(sorted(e)) for e in edges}
        un=unknown|{(y,x) for x,y in unknown}
        if stage=="rewire":
            ref=groups[rep,one["reference_world"],"forward"]
            require(distance(un,a,b) is None and len(weak(unknown)^weak(ref[2]))==4 and
                    degrees(ref[2])==degrees(unknown),"tail swap or degree contract failed")
            require([c for _,_,c in ref[0]]==[c for _,_,c in u],"cut changed comparison word")
            for name in (a,b):
                spans=lambda facts: [m.span() for m in re.finditer(name,"。".join(x+"比"+y+c for x,y,c in facts))]
                require(spans(ref[0])==spans(u),"tail changed query-name evidence offsets")
        else:
            require(distance(un,a,b)==2,"blocked anchors must share a middle")
            middle = [m for m in uns-{a,b} if ((m,a) in unknown and (m,b) in unknown if one["blocker"]=="fork"
                                                else (a,m) in unknown and (b,m) in unknown)]
            require(len(middle)==1,"wrong printed fork/collider")
        if stage=="turn":
            require(weak(pedge)==weak(neg)==weak(unknown),"changed undirected turn graph")
        if layout=="turn-six":
            ee=[groups[rep,w,"forward"][2] for w in WORLDS]
            require(len({tuple(sorted(degrees(e).values())) for e in ee})==1 and
                    all(degrees(e)[a]==degrees(e)[b]==(1,1) for e in ee),"strong degree imbalance")
        if layout in ("turn-six","tail-six"):
            require(len({sum(t[2]=="大" for t in groups[rep,w,"forward"][0]) for w in WORLDS})==1,"sign imbalance")
    names=reg["names"]
    alias=dict(zip(names["base"],names["augmented"],strict=True))
    require(not set(alias)&set(alias.values()) and all(len(k)==len(v) for k,v in alias.items()),"rename not fresh/width preserving")
    for w,cell in product(WORLDS,CELLS):
        f,q,ed,ns=groups["base",w,cell]
        g,t,_,other=groups["augmented",w,cell]
        renamed=tuple((alias[x],alias[y],c) for x,y,c in f)
        require(set(alias)==ns and set(alias.values())==other and sorted(renamed)==sorted(g) and renamed!=g and
                (alias[q[0]],alias[q[1]],q[2])==t,"renamed/reordered view changed graph semantics")


def audit(pack):
    manifest=read(pack/"manifest.json")
    for name,spec in manifest["files"].items():
        require(sha(pack/name)==spec["sha256"],"frozen file drifted")
    registry={r["scene"]:r for r in read(pack/"scenes.json")}
    allnames=defaultdict(set)
    keys,strings={},{}
    report={}
    trainbytes=set((pack/"train.jsonl").read_bytes().splitlines())
    require(len(trainbytes)==4320 and len(set((pack/"fit.jsonl").read_bytes().splitlines())&trainbytes)==1440,"fit not exact subset")
    for split in ("train","fit","open"):
        cases=list(records(pack/(split+".jsonl")))
        features=defaultdict(lambda:defaultdict(Counter))
        group=defaultdict(list)
        keys[split]=set()
        strings[split]=set()
        counts=Counter()
        for r in cases:
            group[r["scene"]].append(r)
            facts,q,ed,names,_,_=parse(r["question"])
            keys[split].add(key(ed,signed(q)))
            strings[split].add(r["question"])
            allnames[split,r["stage"],r["cohort"]].update(names)
        for scene,rs in group.items():
            audit_scene(rs,registry[scene],features)
            r=rs[0]
            counts[(r["stage"],r["cohort"])]+=1
        require(len(strings[split])==len(cases)==len(keys[split]),"duplicate literal or normalized question")
        require(len(group)==(360 if split=="train" else 120),"wrong panel count")
        for stage in STAGES:
            if split=="open":
                require(counts[stage,"public_novel"]==counts[stage,"familiar"]==20,"unbalanced open stage")
            else:
                require(counts[stage,"train_source"]==(120 if split=="train" else 40),"wrong source stratum")
        bounds={}
        for (stage,layout,method),data in features.items():
            total=sum(sum(bin.values()) for bin in data.values())
            max_rows=sum(max(bin.values()) for bin in data.values())
            contradictions={k[0] for k,bin in data.items() if len(bin)>1}
            nscenes=len({k[0] for k in data})
            bounds.setdefault(layout,{})[method]=dict(max_rows=max_rows,rows=total,max_all12=nscenes-len(contradictions),scenes=nscenes)
        report[split]=dict(scenes=len(group),rows=len(cases),cohorts={"/".join(k):v for k,v in counts.items()},
                           answer_counts=dict(Counter(r["answer"] for r in cases)),oracle_ceilings=bounds)
    require(not keys["train"]&keys["open"] and not strings["train"]&strings["open"],"open repeats source question")
    train=set.union(*(allnames["train",s,"train_source"] for s in STAGES))
    novel=set.union(*(allnames["open",s,"public_novel"] for s in STAGES))
    require(novel==set(read(pack/"opened-novel-names.json")) and not novel&train,"new novel inventory drift/overlap")
    for s in STAGES:
        require(allnames["open",s,"familiar"]<=allnames["train",s,"train_source"],"familiar cohort not actually in stage source")
    require(sum(len(ns) for p in registry.values() if p["cohort"]=="public_novel" for ns in p["names"].values())==len(novel),
            "novel spelling reused in another open scene/view")
    guards,_=public_names(old_data()[0])
    for p in manifest["source_names"]["additional_protected_names"]:
        guards[p]={n for r in records(ROOT/p) for n in r["pair"]}
    for version in ("v1","v2"):
        p=DIAG/f"twohop-paired-structure-k-{version}"/"open.jsonl"
        guards["K-"+version]={n for r in records(p) for n in old_k_parse(r["question"]).nodes if len(n)>1}
    guards["direction-open"]=set((ROOT/"out/depth-course-direction-20261202-v1/opened-novel-names.txt").read_text(encoding="utf8").split())
    allguard=set.union(*guards.values())
    guardmatcher=NameMatcher(sorted(allguard))
    trainmatcher=NameMatcher(sorted(train))
    require(not any(any(guardmatcher.hits(m["content"])) for r in records(pack/"train.jsonl") for m in r["messages"])
            and not any(any(trainmatcher.hits(n)) for n in allguard),"protected complete name or nested substring in source")
    earlier=manifest["source_names"]
    paths={ROOT/p for p in (*earlier["earlier_training_sources"],*earlier["extra_training_sources"],*earlier["additional_training_sources"])}
    paths.add(pack/"train.jsonl")
    require(not screen(novel,sorted(paths)),"public-novel literal found in source history")
    seal=subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck","train.jsonl","open.jsonl"],cwd=pack,
                        capture_output=True,encoding="utf8",check=True)
    opaque=json.loads(seal.stdout)
    require(opaque["matched_reserved_names"]==0 and opaque["files"]==2,"anonymous reservation hit")
    model=ROOT/"out/reasoning-expansion/clean-goal-20261201/weights/mixed-2026-12-02-011457-bridge-ce-replay-2k.json"
    vocab=set(read_checkpoint_vocab(model))
    require(all(set(m["content"])<=vocab for split in ("train","open") for r in records(pack/(split+".jsonl")) for m in r["messages"]),
            "token outside ordinary checkpoint vocabulary")
    ix=read(pack/"train-index.json")
    tr=list(records(pack/"train.jsonl"))
    require(len(ix)==360 and all(z["first_row_0based"]==12*i and z["rows"]==12 and
            all(r["scene"]==z["scene"] and r["stage"]==z["stage"] for r in tr[12*i:12*i+12]) for i,z in enumerate(ix)),"wrong physical indices")
    return dict(panels=report,old_contracts=prior(keys["train"]|keys["open"],strings["train"]|strings["open"]),
                names=dict(train=len(train),opened_novel=len(novel),older_source_files_including_current=len(paths),
                           historical_literal_hits=0,protectors={k:len(v) for k,v in guards.items()},protected_hits=0,
                           vocab_checkpoint_sha256=sha(model),reservation_receipt=opaque),
                canonical_train_open_overlap=0,canonical_new_vs_old_bridge_and_K_overlap=0,
                manifest_sha256=sha(pack/"manifest.json"),auditor_sha256=sha(Path(__file__)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack",type=Path,default=DIAG/"small-query-triad-v1")
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    result=audit(args.pack.resolve())
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:v["rows"] for k,v in result["panels"].items()}))
