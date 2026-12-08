"""Independent full printed-graph check for K-v2. No imports from its graph generators."""
import argparse
from collections import Counter, defaultdict, deque
import json
from pathlib import Path
import re
import subprocess
import sys

from audit_held_name_exposure import NameMatcher
from audit_k_twohop_printed_worlds import (DIAG,H,I,LABELS,MIX,PACK as V1,ROOT,audit_scene,ceilings,neighbors,
                                         parse,relocate,signatures)
from check_k_graph_overlap import norm
from prepare_char_identity_course import read_checkpoint_vocab
from verify_role_expansion import old_data,public_names,read,records,require,sha


def unordered(edges):
    return frozenset(tuple(sorted(edge)) for edge in edges)


def acyclic(p):
    deg=Counter(b for a,b in p.edges);adj=neighbors(p.edges);ready=deque(n for n in p.nodes if not deg[n]);removed=0
    while ready:
        n=ready.pop();removed+=1
        for other in adj[n]:
            deg[other]-=1
            if not deg[other]:ready.append(other)
    return removed==len(p.nodes)


def joint_mapping(xs,worlds,cells,edit):
    a,b=[xs[rep,"base",cells[0]] for rep in ("base","augmented")]
    def accepts(m):
        first=[relocate(t,m) for t in a.clauses]
        if set(first)!=set(b.clauses):return False
        permutation=[first.index(v) for v in b.clauses];identity=list(range(len(permutation)))
        if (edit in ("rename-within","rename-disjoint") and permutation!=identity or edit=="reverse-facts" and
                permutation!=identity[::-1] or edit=="rename-and-shuffle" and permutation==identity):return False
        for w in worlds:
            for c in cells:
                src,dst=xs["base",w,c],xs["augmented",w,c]
                if not(src.gold==dst.gold and tuple(m[n] for n in src.roster)==dst.roster and relocate(src.query,m)==dst.query
                       and tuple(relocate(src.clauses[i],m) for i in permutation)==dst.clauses):return False
        return True
    if edit=="reverse-facts":return a.nodes==b.nodes and accepts({n:n for n in a.nodes})
    require(a.nodes==b.nodes if edit=="rename-within" else not a.nodes & b.nodes,"wrong rename population")
    def links(rep,p):
        # A matrix of directed and printed-left incidence across all worlds. Derive everything from native questions.
        relation=defaultdict(dict)
        for w in worlds:
            for l,r,comp in xs[rep,w,cells[0]].clauses:
                relation[l].setdefault(r,[]).append((w,"L",comp))
                relation[r].setdefault(l,[]).append((w,"R",comp))
        anchors=[n for w in worlds for c in cells for n in xs[rep,w,c].query[:2]]
        fixed={n:(len(n),p.roster.index(n) if p.roster else None,tuple(i for i,anchor in enumerate(anchors) if anchor==n),
                  tuple(sorted(tuple(z) for z in relation[n].values()))) for n in p.nodes}
        return relation,fixed
    left,colors=links("base",a);right,targets=links("augmented",b)
    choices={n:[v for v in b.nodes if colors[n]==targets[v] and n!=v] for n in a.nodes}
    seen=set();m={}
    def search():
        if len(m)==len(choices):return accepts(m)
        best=None;opts=None
        for n,possible in choices.items():
            if n in m:continue
            pool=[v for v in possible if v not in seen and all(left[n].get(x)==right[v].get(y) for x,y in m.items())]
            if not pool:return False
            if opts is None or len(pool)<len(opts):best,opts=n,pool
        for val in opts:
            m[best]=val;seen.add(val)
            if search():return True
            del m[best];seen.remove(val)
        return False
    return search()


def check_direction(group):
    first=group[0];kind=first["kind"];block=first["blocker"]
    worlds=("base","cut","sham") if kind=="path-sham" else ("base","cut")
    cells=("forward","reverse") if kind=="path-sham" else ("loss","gain","stable")
    xs={}
    for r in group:
        require(r["direction_control"] is True and r["kind"]==kind and r["blocker"]==block and block in ("fork","collider"),
                "mixed orientation control")
        p=parse(r["messages"][0]["content"]);k=r["representation"],r["world"],r["cell"]
        require(k not in xs and r["question"]==p.question and r["answer"]==p.gold and
                r["messages"]==[{"role":"user","content":p.question},{"role":"assistant","content":"答案："+p.gold+"。"}],
                "printed answer mismatch")
        require(acyclic(p) and len(p.edges)==16 and len(p.nodes)==(18 if kind=="path-sham" else 20),"ambiguous or cyclic evidence")
        namesizes={len(n) for n in p.nodes}
        require(namesizes==({2,3,4} if r["width"]=="mixed" else {int(r["width"])}),"width drift")
        xs[k]=p
    require(set(xs)=={(rep,w,c) for rep in ("base","augmented") for w in worlds for c in cells},"incomplete scene")
    for rep in ("base","augmented"):
        require(Counter(xs[rep,w,c].gold for w in worlds for c in cells)==dict.fromkeys(LABELS,2),"unbalanced six")
        for w in worlds:
            require(len({xs[rep,w,c].clauses for c in cells})==1,"multiple facts in same world")
        for cell in cells:
            ref=xs[rep,"base",cell]
            reference_sign=signatures(ref)
            mask=ref.question.replace("大","*").replace("小","*")
            for w in worlds:
                p=xs[rep,w,cell]
                require(p.query==ref.query and p.nodes==ref.nodes and p.roster==ref.roster and unordered(p.edges)==unordered(ref.edges)
                        and p.question.replace("大","*").replace("小","*")==mask and p.spans==ref.spans,
                        "name offsets, query, or undirected graph changed")
                require(Counter((c for l,r,c in p.clauses))==Counter(c for l,r,c in ref.clauses) and
                        Counter(signatures(p).values())==Counter(reference_sign.values()) and
                        all(signatures(p)[n]==reference_sign[n] for n in p.query[:2]),"comparator/degree imbalance")
                if w!="base":require(p.edges!=ref.edges,"ineffective counterfactual")
                x,y=p.query[:2];adj=neighbors(p.edges);und=neighbors([*p.edges,*((b,a) for a,b in p.edges)])
                mids=und[x]&und[y]
                require(len(mids)==(2 if kind=="path-sham" else 1) and y not in und[x],"missing fixed undirected middle")
                directed=[z for z in mids if (z in adj[x] and y in adj[z]) or (z in adj[y] and x in adj[z])]
                require(len(directed)==int(bool(p.path)),"multiple or reversed proof")
                if not p.path:
                    require(all(({x,y}<=adj[z] if block=="fork" else z in adj[x] and z in adj[y]) for z in mids),
                            "unknown does not match printed blocker")
            cut=xs[rep,"cut",cell]
            if kind=="path-sham":
                sham=xs[rep,"sham",cell]
                require(ref.path and not cut.path and ref.gold==sham.gold and ref.path[1]!=sham.path[1],"not a real sham")
            elif cell=="gain":require(not ref.path and cut.path,"no true gain")
            elif cell=="loss":require(ref.path and not cut.path,"no true loss")
            else:require(ref.path==cut.path and len(ref.path)==3,"stable proof changed")
    require(joint_mapping(xs,worlds,cells,first["edit"]),"no consistent joint isomorphism")
    return xs


def run(pack,out):
    m=read(pack/"manifest.json");old,_=old_data();protected,_=public_names(old)
    for p in (I/"eval/train.jsonl",I/"eval/dev-known.jsonl",MIX/"dev-known.jsonl",MIX/"dev-novel.jsonl"):
        protected[str(p)]={n for r in records(p) for n in r["pair"]}
    public=set.union(*protected.values())
    v1_names={n for r in records(V1/"open.jsonl") for n in parse(r["question"]).nodes}
    old_multi={n for n in v1_names if len(n)>1}
    matcher=NameMatcher(sorted(public|old_multi))
    vocab=read_checkpoint_vocab(ROOT/"out/elementary-20m/run1-full.json")
    raw_sigs={};canonical={};meta={};inputs={};pools={};cases_all={};stats={};signature_sets={}
    for split,ns in (("train",2048),("fit",128),("open",128)):
        groups=defaultdict(list);path=pack/(split+".jsonl");inputs[split]=sha(path)
        require(inputs[split]==m["files"][path.name]["sha256"],"case packet SHA mismatch")
        lines=list(records(path))
        source=set();sigs=set();texts=set();bins=Counter();seen=set();rank=defaultdict(lambda:defaultdict(Counter))
        names=set()
        for r in lines:
            q=r["messages"][0]["content"]
            require(not any(matcher.hits(q)) and not any(matcher.hits(r["messages"][1]["content"])) and not(set(q+r["messages"][1]["content"])-vocab),
                    "protected spelling or OOV")
            require(r["id"] not in seen and q not in texts,"duplicate-case/prompt")
            groups[r["scene"]].append(r);texts.add(q);seen.add(r["id"])
        for gid,group in groups.items():
            f=group[0];is_direction=f["direction_control"]
            for r in group:require(all(r[k]==f[k] for k in ("kind","direction_control","edit","blocker","width","tagged","long_form")),
                                    "nonconstant scene metadata")
            if is_direction:xs=check_direction(group)
            else:
                require(is_direction is False and f["blocker"]=="none","incorrect old edge intervention")
                xs,_=audit_scene(group)
            measure=ceilings(list(xs.values()))
            # Strip inequality words throughout the printed evidence. The exact query wording is retained.
            stripped=defaultdict(Counter)
            for x in xs.values():
                body,_,last=x.question.rpartition("。")
                stripped[body.replace("大","*").replace("小","*"),last][x.gold]+=1
                source.add(norm(x.question))
                l,r,c=x.query;sigs.add((x.clauses,x.query));names.update(x.nodes)
            measure["entire_ordered_named_undirected_facts_with_literal_query"]=(
                sum(max(v.values()) for v in stripped.values()),all(len(v)==1 for v in stripped.values()))
            arm="direction" if is_direction else "rewire"
            for s,(items,possible) in measure.items():
                rank[arm][s].update(rows=12,correct=items,scenes=1,possible_all12=int(possible))
            bins[(f["kind"],f["edit"],f["blocker"])]+=1
        require(len(seen)==ns*12 and len(groups)==ns,"wrong split size")
        for kind in ("path-sham","gain-loss"):
            for ed in ("rename-within","rename-disjoint","reverse-facts","rename-and-shuffle"):
                for block in ("none","fork","collider"):
                    require(bins[kind,ed,block]==ns//(16 if block=="none" else 32),"wrong balanced fit/open/train stratum")
        raw_sigs[split]=texts;canonical[split]=source;pools[split]=names;stats[split]=rank;cases_all[split]=lines
        meta[split]={"/".join(k):v for k,v in bins.items()}
    old_queries={norm(r["question"]) for s in ("train","open") for r in records(V1/(s+".jsonl"))}
    old_open={r["question"] for r in records(V1/"open.jsonl")}
    require(not canonical["train"]&canonical["open"] and not (canonical["train"]|canonical["open"])&old_queries,
            "v2 duplicate named directed graph/query from v1 or between v2 train and open")
    require(not raw_sigs["train"]&old_open and (pools["train"]|pools["open"])&v1_names<=v1_names-old_multi,"old open leakage")
    index=read(pack/"scenes.json");require(sha(pack/"scenes.json")==m["scenes_sha256"],"index SHA")
    all_indices=[]
    for sc in index:
        for rep,indices in sc["representations"].items():
            require(len(indices)==6 and all(all(cases_all["train"][i][k]==sc[k] for k in ("scene","kind","direction_control","blocker"))
                 and cases_all["train"][i]["representation"]==rep for i in indices),"training registry misalignment")
            all_indices.extend(indices)
    require(sorted(all_indices)==list(range(24576)),"index does not partition source")
    fit_ids=set(m["fit_scene_ids"])
    require([v for v in cases_all["train"] if v["scene"] in fit_ids]==cases_all["fit"],"fit differs from frozen full training rows")
    seal=json.loads(subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck","train.jsonl","open.jsonl"],
        cwd=pack,check=True,capture_output=True,encoding="utf8").stdout)
    require(seal==read(pack/"reservation-recheck.json") and not seal["matched_reserved_names"],"anonymous reserve hit")
    historical=read(ROOT/"out/twohop-paired-K-graph-independent-20261202-v1/audit.json")["source_crosscheck"]
    prior_hits={};target_set={q.removeprefix("【推理】") for q in raw_sigs["train"]|raw_sigs["open"]}
    for path,lock in historical.items():
        p=ROOT/path;require(sha(p)==lock["sha256"],"changed old source")
        n=sum(m["content"].removeprefix("【推理】") in target_set for r in records(p) for m in r["messages"] if m["role"]=="user")
        require(n==0,"actual old source prompt overlap");prior_hits[path]=n
    report={"verified":True,"files":inputs,"manifest_sha256":sha(pack/"manifest.json"),"registry_sha256":sha(pack/"scenes.json"),
            "independent_checker":sha(Path(__file__)),"strata":meta,"per_scene_feature_ceiling":stats,"protected_base_count":len(public),
            "old_K_open_multichar_protected":len(old_multi),"old_K_open_simple_reused":len(pools["train"]&v1_names),
            "open_distinct_names":len(pools["open"]),"open_names_missing_actual_K2_train":len(pools["open"]-pools["train"]),
            "raw_old_training_question_hits":prior_hits,"old_K1_or_new_train_open_named_graph_query_overlap":0,
            "fit_exact_train_rows":1536,"reservation":seal,
            "direction_result":"Every world keeps every undirected edge and every printed name position; all query-node in/out degrees and the full graph degree histogram and comparison-token counts match. Each unknown has the same common middles as its provable counterpart."}
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf8",newline="\n") as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write("\n")
    print("audited",sha(out),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--pack",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.pack.resolve(),a.out)
