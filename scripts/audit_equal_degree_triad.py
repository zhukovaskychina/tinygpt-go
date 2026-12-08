"""Reconstruct each equal-degree intervention and order-only sham from visible dialogs."""
import argparse
from collections import Counter,defaultdict
from itertools import permutations, product
import json
from pathlib import Path
import subprocess
import sys

from audit_held_name_exposure import NameMatcher
from audit_k_twohop_printed_worlds import parse as old_k_parse
from audit_small_query_triad import REPS,WORLDS,CELLS,degrees,distance,key,parse,prior,signed
from depth_name_isolation import possible_reserved
from prepare_char_identity_course import read_checkpoint_vocab
from seal_name_corpus import screen
from verify_role_expansion import DIAG,ROOT,read,records,require,sha,old_data,public_names

STAGES=("direct5","two6")


def graph_shape(edges):
    # One source, one sink, and exactly two disjoint directed branches with fixed but different lengths.
    deg=degrees(edges)
    source,=[n for n,v in deg.items() if v==(0,2)]
    sink,=[n for n,v in deg.items() if v==(2,0)]
    rest=set(deg)-{source,sink}
    require(all(deg[n]==(1,1) for n in rest),"internal degree")
    lanes=[]
    covered=set()
    for start in [b for a,b in edges if a==source]:
        lane=[start]
        while lane[-1]!=sink:
            nxt,=[b for a,b in edges if a==lane[-1]]
            require(nxt not in lane,"cycle")
            lane.append(nxt)
        require(not covered&set(lane[:-1]),"branches join early")
        covered.update(lane[:-1])
        lanes.append(len(lane))
    require(covered==rest,"missing internal vertex")
    return sorted(lanes)


def signatures(q,facts,edges):
    a,b=signed(q)
    deg=degrees(edges)
    weak=edges|{(y,x) for x,y in edges}
    return {
        "queried_name_degrees":(deg[a],deg[b]),
        "all_actual_name_degrees_global_comparators":(tuple(sorted(deg.items())),deg[a],deg[b],sum(c=="大" for l,r,c in facts)),
        "undirected_shortest":distance(weak,a,b),
        "undirected_named_edges_literal_query":(tuple(sorted(tuple(sorted(e)) for e in edges)),q),
        "cooccurrence":any({a,b}=={l,r} for l,r in edges),
        "full_comparator_sequence":tuple(c for _,_,c in facts),
        "both_anchor_positions_ignore_neighbours":tuple((l==a,l==b,r==a,r==b) for l,r,c in facts)}


def audit(pack):
    mf=read(pack/"manifest.json")
    require(all(sha(pack/file)==spec["sha256"] for file,spec in mf["files"].items()),"source hash changed")
    reg={p["scene"]:p for p in read(pack/"scenes.json")}
    known=defaultdict(set)
    signatures_open=defaultdict(lambda:defaultdict(Counter))
    by_split={}
    new_keys={}
    new_strings={}
    train_table=defaultdict(Counter)
    fit_bytes=set((pack/"fit.jsonl").read_bytes().splitlines())
    tr_bytes=set((pack/"train.jsonl").read_bytes().splitlines())
    require(len(fit_bytes)==960 and len(tr_bytes)==2880 and fit_bytes<=tr_bytes,"fit not exact subset")
    sham_literal_checks={}
    open_scores=Counter()
    golds=Counter()
    for split in ("train","fit","open"):
        paths=[pack/(split+".jsonl")]
        if split!="train":
            paths.append(pack/(split+"-sham.jsonl"))
        rows=[r for p in paths for r in records(p)]
        keys=set()
        strings=set()
        scenes=defaultdict(dict)
        cohort=Counter()
        counts=Counter()
        sw=set()
        for r in rows:
            facts,q,edges,ns,gold,h=parse(r["question"])
            stage=r["stage"]
            require(stage in STAGES and r["answer"]==gold and r["messages"]==
                    [dict(role="user",content=r["question"]),dict(role="assistant",content="答案："+gold+"。")],"printed gold mismatch")
            require(all(not possible_reserved(m["content"]) for m in r["messages"]),"reserved grammar")
            require((len(ns),len(edges))==((5,5) if stage=="direct5" else (6,6)) and
                    h==(None if gold=="无法确定" else (1 if stage=="direct5" else 2)),"wrong size or proof length")
            require(graph_shape(edges)==([2,3] if stage=="direct5" else [2,4]),"wrong directed skeleton")
            a,b=signed(q)
            require(degrees(edges)[a]==degrees(edges)[b]==(1,1),"query endpoint local shortcut")
            g=scenes[r["scene"]]
            cell=r["representation"],r["world"],r["cell"]
            require(cell not in g,"duplicate scene cell")
            g[cell]=(r,facts,q,edges)
            require(r["question"] not in strings,"duplicated printed question")
            strings.add(r["question"])
            canonical=key(edges,(a,b))
            if cell[0]=="sham":
                require(canonical in keys,"order-only pair changes semantics")
                sw.add(r["question"])
            else:
                require(canonical not in keys,"duplicated primary normalized question")
                keys.add(canonical)
                known[split,stage,r["cohort"]].update(ns)
                if split=="train":
                    train_table[stage,degrees(edges)[a],degrees(edges)[b]][gold]+=1
                if split=="open":
                    freq=train_table[stage,degrees(edges)[a],degrees(edges)[b]]
                    # Deterministic tie choice fitted on train only.
                    pred=max(("否","是","无法确定"),key=lambda label:freq[label])
                    open_scores[stage]+=int(pred==gold)
                    golds[stage]+=1
                    for k,sig in signatures(q,facts,edges).items():
                        signatures_open[stage,k][r["scene"],r["representation"],r["cell"],sig][gold]+=1
        new_keys[split]=keys
        new_strings[split]=strings
        for sid,cells in scenes.items():
            r0=next(iter(cells.values()))[0]
            stage=r0["stage"]
            reps=REPS if split=="train" else (*REPS,"sham")
            require(set(cells)==set(product(reps,WORLDS,CELLS)),"missing panel members")
            cohort[stage,r0["cohort"]]+=1
            for rep in reps:
                for cell in CELLS:
                    tri=[cells[rep,w,cell] for w in WORLDS]
                    require(len({r[2] for r in tri})==1 and {r[0]["answer"] for r in tri}=={"是","否","无法确定"},"fixed query drift")
                    require(len({tuple(sorted(degrees(r[3]).items())) for r in tri})==1,"actual named joint degrees changed")
                    require(len({tuple(c for l,rr,c in r[1]) for r in tri})==1,"world intervention changes comparison sequence")
                    unk=tri[2]
                    _,q,edges=unk[1:]
                    a,b=q[:2]
                    require(distance(edges|{(y,x) for x,y in edges},a,b)==2,"unknown must have undirected two-edge path")
                    signs={(n,a) in edges and (n,b) in edges for n in degrees(edges)}
                    require((True in signs)==(r0["blocker"]=="fork"),"wrong blocked direction")
                for w in WORLDS:
                    _,f,q,e=cells[rep,w,"forward"]
                    _,f2,q2,e2=cells[rep,w,"reverse"]
                    require(f==f2 and q[:2]==q2[:2][::-1] and q[2]==q2[2],"wrong reverse query")
            alias=dict(zip(reg[sid]["names"]["base"],reg[sid]["names"]["augmented"],strict=True))
            require(not set(alias)&set(alias.values()) and all(len(x)==len(y) for x,y in alias.items()),"rename loss")
            for w,c in product(WORLDS,CELLS):
                _,f,q,e=cells["base",w,c]
                _,g,t,_=cells["augmented",w,c]
                renamed=tuple((alias[a],alias[b],word) for a,b,word in f)
                require(set(renamed)==set(g) and renamed!=g and (alias[q[0]],alias[q[1]],q[2])==t,"mismatched renamed world")
                if "sham" in reps:
                    _,z,t2,_=cells["sham",w,c]
                    require(t2==q and set(z)==set(f) and z!=f,"sham changes more than fact order")
            counts[stage]+=1
        require(counts=={s:(120 if split=="train" else 40) for s in STAGES},"wrong group count")
        require(all(cohort[s,grp]==(120 if split=="train" else 40 if split=="fit" else 20)
                    for s in STAGES for grp in (("train_source",) if split!="open" else ("familiar","public_novel"))),"bad cohort")
        by_split[split]=dict(scenes=len(scenes),main_rows=len(keys),sham_rows=len(sw),cohort={"/".join(k):v for k,v in cohort.items()})
        sham_literal_checks[split]=sw
    require(not new_keys["train"]&new_keys["open"] and not new_strings["train"]&new_strings["open"]
            and not sham_literal_checks["fit"]&new_strings["train"],"source contamination")
    prior_dir=DIAG/"small-query-triad-v1"
    lookup=new_keys["train"]|new_keys["open"]
    for split in ("train","open"):
        for r in records(prior_dir/(split+".jsonl")):
            _,q,edges,_,_,_=parse(r["question"])
            require(key(edges,signed(q)) not in lookup,"reused earlier small triad")
    novel=set(read(pack/"opened-novel-names.json"))
    require(novel==set.union(*(known["open",s,"public_novel"] for s in STAGES)) and
            len(novel)==sum(len(v) for p in reg.values() if p["cohort"]=="public_novel" for v in p["names"].values()),
            "novel public name repeats across scenes/views")
    train=set.union(*(known["train",s,"train_source"] for s in STAGES))
    require(all(known["open",s,"familiar"]<=known["train",s,"train_source"] for s in STAGES),"unseen familiar name")
    guards,_=public_names(old_data()[0])
    for source in mf["source_names"]["additional_protected_names"]:
        guards[source]={n for r in records(ROOT/source) for n in r["pair"]}
    for v in ("v1","v2"):
        guards["K-"+v]={n for r in records(DIAG/f"twohop-paired-structure-k-{v}"/"open.jsonl") for n in old_k_parse(r["question"]).nodes if len(n)>1}
    guards["direction-open"]=set((ROOT/"out/depth-course-direction-20261202-v1/opened-novel-names.txt").read_text(encoding="utf8").split())
    guards["earlier-small-open"]=set(read(prior_dir/"opened-novel-names.json"))
    protected=set.union(*guards.values())
    m=NameMatcher(sorted(protected))
    tr=NameMatcher(sorted(train))
    require(not any(any(m.hits(msg["content"])) for r in records(pack/"train.jsonl") for msg in r["messages"]) and
            not any(any(tr.hits(n)) for n in protected),"protected substring")
    paths={ROOT/path for tag in ("earlier_training_sources","extra_training_sources","additional_training_sources") for path in mf["source_names"][tag]}
    paths.update((prior_dir/"train.jsonl",pack/"train.jsonl"))
    require(not screen(novel,sorted(paths)),"opened novel name in registered training")
    receipt=json.loads(subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck","train.jsonl","fit-sham.jsonl",
          "open.jsonl","open-sham.jsonl"],cwd=pack,capture_output=True,encoding="utf8",check=True).stdout)
    require(receipt["matched_reserved_names"]==0,"opaque reservation hit")
    mpath=ROOT/"out/reasoning-expansion/clean-goal-20261201/weights/mixed-2026-12-02-011457-bridge-ce-replay-2k.json"
    vocab=set(read_checkpoint_vocab(mpath))
    require(all(set(msg["content"])<=vocab for p in pack.glob("*.jsonl") for r in records(p) for msg in r["messages"]),"OOV")
    bounds={}
    for (stage,feature),groups in signatures_open.items():
        counts=list(groups.values())
        impossible={k[0] for k,v in groups.items() if len(v)>1}
        bounds.setdefault(stage,{})[feature]=dict(row_cap=sum(max(c.values()) for c in counts),n=sum(sum(c.values()) for c in counts),
                                                  all12_cap=40-len(impossible),scenes=40)
    for s in STAGES:
        deg=bounds[s]["queried_name_degrees"]
        require((deg["row_cap"],deg["all12_cap"],open_scores[s])==(160,0,160),"degree shortcut survives")
    ix=read(pack/"train-index.json")
    actual=list(records(pack/"train.jsonl"))
    require(len(ix)==240 and all(z["first_row_0based"]==i*12 and z["rows"]==12 and
        all(r["scene"]==z["scene"] and r["stage"]==z["stage"] for r in actual[i*12:i*12+12]) for i,z in enumerate(ix)),"physical index")
    return dict(verified=True,manifest_sha256=sha(pack/"manifest.json"),auditor_sha256=sha(Path(__file__)),counts=by_split,
        lexical=dict(train_names=len(train),public_novel=len(novel),registered_sources=len(paths),historical_literal_hits=0,
                     train_protected_hits=0,anonymous_receipt=receipt,vocab_sha256=sha(mpath)),
        open_feature_upper_bounds=bounds,trained_endpoint_lookup={s:dict(correct=open_scores[s],rows=golds[s],
                  training_labels=dict(train_table[s,(1,1),(1,1)])) for s in STAGES},
        old_named_graph_or_literal_duplicates=0,old_overlap_search=prior(lookup,new_strings["train"]|new_strings["open"]),
        topology_scope="one directed pair-of-branches skeleton per stage plus its isomorphic reversal")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack",type=Path,default=DIAG/"small-query-equal-degree-v1")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    res=audit(a.pack.resolve())
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(res,f,ensure_ascii=False,indent=2)
        f.write("\n")
    print(json.dumps(res["trained_endpoint_lookup"],ensure_ascii=True))
