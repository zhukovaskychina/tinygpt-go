"""Read only the four opened A graph diagnostics and reconstruct the A course sampler without inference."""
import argparse
from collections import Counter, defaultdict, deque
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import tarfile
import tempfile

from audit_held_name_exposure import NameMatcher
from audit_multihop_answer import parse_question
from eval_binding_multihop import LABELS, sha


ROOT=Path(__file__).resolve().parents[1]
A=ROOT/"out/reasoning-expansion/clean-goal-20261201"
MODEL="680a14536608ccec7b19dd346351e3ea6964f42509d16e69436a7de05e02eac4"
FINAL=A/"foundation-10k-final/raw/binding-foundation"
CLEAN=ROOT/"data/reasoning-multihop-2hop-big/v2-clean"
HARD=ROOT/"data/reasoning-diagnostics/name-binding-multihop-v1"
PACKS={"paired-held":CLEAN/"eval-holdout.jsonl","paired-pool":CLEAN/"eval-seen.jsonl",
       "hard-held":HARD/"holdout-pool.jsonl","hard-trainpool":HARD/"train-pool.jsonl"}
SRC=ROOT/"data/reasoning-diagnostics/entity-binding-curriculum-v1"
SOURCES=[SRC/"train-binding.jsonl",ROOT/"data/reasoning-diagnostics/name-partner-binding-v1/train.jsonl",
         SRC/"train-hops1.jsonl",SRC/"train-hops2.jsonl",ROOT/"data/multihop-six-replay/v1/replay.jsonl"]


def read(p):
    return json.loads(p.read_bytes())


def write(p,obj):
    p.write_bytes((json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode())


def distance(edges,a,b):
    queue=deque([(a,0)]);used={a}
    while queue:
        cur,n=queue.popleft()
        if cur==b:return n
        for src,dst in edges:
            if src==cur and dst not in used:
                used.add(dst);queue.append((dst,n+1))
    return None


def describe(facts,l,r):
    names={n for e in facts for n in e}
    fwd,rev=distance(facts,l,r),distance(facts,r,l)
    und=distance([*facts,*(e[::-1] for e in facts)],l,r)
    if l==r or (fwd and rev):raise ValueError("cyclic or reflexive query")
    gold="是" if fwd else "否" if rev else "无法确定"
    ins=Counter(v for _,v in facts);outs=Counter(v for v,_ in facts)
    endpoints=(ins[l],outs[l],ins[r],outs[r])
    # Deliberately ignores edge connectivity. This offline baseline quantifies dataset shortcuts.
    role_guess=("是" if endpoints==(0,1,1,0) else "否" if endpoints==(1,0,0,1) else "无法确定")
    proof=fwd or rev
    ty=(f"provable-{proof}" if proof else "missing-left" if l not in names else "missing-right" if r not in names
        else "separate-components" if und is None else "connected-incomparable")
    positions=tuple([(i+1,j+1) for i,e in enumerate(facts) for j,n in enumerate(e) if n==q] for q in (l,r))
    return dict(gold=gold,forward=fwd,reverse=rev,undirected=und,presence=int(l in names)+int(r in names),
                structure=ty,endpoint_degrees=list(endpoints),role_guess=role_guess,positions=positions)


def equivalent(a,b):
    def signature(x):
        seq=[n for e in x["edges"] for n in e]+x["query"]
        ranks={n:i for i,n in enumerate(dict.fromkeys(seq))}
        return [ranks[n] for n in seq]
    return signature(a)==signature(b) and set(a["names"]).isdisjoint(b["names"])


def load(pack,source):
    folder=FINAL/("final-"+pack)
    locks=read(folder/"inputs.json")["sha256"]
    if locks["model"]!=MODEL or sha(source)!=locks["cases"] or sha(folder/"raw.jsonl")!=read(folder/"summary.json")["raw_sha256"]:
        raise ValueError("raw output or input SHA changed: "+pack)
    with source.open("rb") as f:srows={r["id"]:r for r in map(json.loads,f)}
    rows=[];seen=set()
    with (folder/"raw.jsonl").open("rb") as f:
        for r in map(json.loads,f):
            s=srows[r["id"]]
            if r["id"] in seen or any(s[k]!=r[k] for k in ("question","answer","group")):raise ValueError("row mismatch")
            seen.add(r["id"])
            if r["slot"] not in ("label","yes","no","unknown","flip"):continue
            edges,l,rr=parse_question(s["question"])
            d=describe(edges,l,rr)
            strict=next((x for x in LABELS if r["raw"]=="答案："+x+"。" and r["format_ok"] and r["finish_reason"]!="length"),"invalid")
            if d["gold"]!=s["answer"] or (strict==s["answer"])!=r["correct"]:raise ValueError("score disagreement")
            names=sorted({l,rr}|{n for e in edges for n in e})
            slot=r["slot"];h=2 if pack.startswith("paired") else s["hops"]
            rows.append(dict(id=s["id"],group=s["group"],view=r["view"],slot=slot,hops=h,
                        names=names,edges=edges,query=[l,rr],style=r["style"],pred=strict,correct=r["correct"],
                        stop=r["finish_reason"],format_ok=r["format_ok"],ce=r["three_class_ce"],
                        choice=r["three_class_pred"],**d))
    if seen!=set(srows):raise ValueError("incomplete raw evaluation")
    return rows,{"source":sha(source),"raw":sha(folder/"raw.jsonl"),"input_lock":sha(folder/"inputs.json")}


def exposure(names):
    sidecar=A/"foundation-10k-final/out/binding-foundation-v1/candidate.json.meta.json"
    m=read(sidecar);matcher=NameMatcher(sorted(names))
    if m["checkpoint_sha256"]!=MODEL:raise ValueError("wrong A run")
    archive=A/"course-tools-v1.tar.xz"
    with tempfile.TemporaryDirectory() as td:
        script=Path(td)/"frozen_a.py"
        with tarfile.open(archive,"r:xz") as tf:script.write_bytes(tf.extractfile("course/scripts/train_binding_course.py").read())
        if sha(script)!=m["inputs"]["trainer"]["sha256"]:raise ValueError("trainer changed")
        spec=importlib.util.spec_from_file_location("frozen_course",script)
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        # Encoding is deterministic and consumes no RNG. The sampler consults only group IDs and bucket membership.
        corpora=[mod.Corpus(p,None,"",lambda *unused:([0,1],[False,True]),10,replay=i==4) for i,p in enumerate(SOURCES)]
        indexes={s:i for i,s in enumerate(corpora)}; used=[set() for _ in corpora]; totals=[0]*5
        rng=random.Random(m["seed"]);trace=hashlib.sha256()
        for _ in range(m["steps_done"]):
            selected,_counts=mod.sample_update(rng,corpora[:-1],m["source_weights"],corpora[-1],m["batch"])
            for src,num in selected:
                i=indexes[src];used[i].add(num);totals[i]+=1
                trace.update(bytes([i])+num.to_bytes(4,"little"))
    if totals!=m["new_rows_consumed"]+[m["steps_done"]*48]:raise ValueError("exposure sample counts differ from sidecar")
    actual=set();catalog={}
    for i,p in enumerate(SOURCES):
        expected=m["inputs"][f"new{i}" if i<4 else "replay"]["sha256"]
        if sha(p)!=expected:raise ValueError("A corpus differs: "+str(p))
        with p.open("rb") as f:
            for idx,line in enumerate(f):
                if idx in used[i]:
                    for turn in json.loads(line)["messages"]:actual.update(matcher.hits(turn["content"]))
        catalog[p.name+str(i)]={"sha256":expected,"exposures":totals[i],"distinct_rows":len(used[i])}
    whole=set();src=ROOT/"data/mixed-7m/v1/train.jsonl";source_hash=hashlib.sha256()
    with src.open("rb") as f:
        for line in f:
            source_hash.update(line)
            for turn in json.loads(line)["messages"]:whole.update(matcher.hits(turn["content"]))
    if source_hash.hexdigest()!="1e71908497e5bd3f88c33c22dcf8d27f42a009434a356067c1003eaf19aea94c":
        raise ValueError("run1 source changed")
    persona=ROOT/"data/babi-zh-stage12/v5-counterfactual/persona.json"
    if sha(persona)!=m["inputs"]["persona"]["sha256"]:raise ValueError("A persona changed")
    p=read(persona)
    text="角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n".format(**p)
    persona_hits=set(matcher.hits(text))
    return actual|persona_hits,whole|persona_hits,{"A":catalog,"run1_train_sha":source_hash.hexdigest(),
        "A_step_sidecar_sha":sha(sidecar),"A_trainer_sha":m["inputs"]["trainer"]["sha256"],
        "ordered_A_source_index_trace_sha":trace.hexdigest(),"possible_run1_names":len(whole),
        "A_message_names":len(actual),"persona_literal_names":sorted(persona_hits)}


def cell(rows):
    return {"n":len(rows),"strict":sum(r["correct"] for r in rows),
        "stopped_strict_format":sum(r["format_ok"] and r["stop"]!="length" for r in rows),
        "confusion":dict(Counter(r["gold"]+" / "+r["pred"] for r in rows)),
        "forced_choice_correct":sum(r["choice"]==r["gold"] for r in rows),
        "mean_conditional_ce":sum(r["ce"] for r in rows)/len(rows) if rows else None,
        "degree_rule_correct":sum(r["role_guess"]==r["gold"] for r in rows)}


def summarize(rows,paired):
    buckets=defaultdict(list);groups=defaultdict(dict)
    def pooled(key,r):buckets[key].append(r)
    for r in rows:
        h=r["hops"];s=r["slot"];g=r["gold"]
        for key in ("all",f"h{h}",f"h{h}/{s}/{g}",f"h{h}/structure/{r['structure']}",
                    f"h{h}/endpoint-degree/{r['endpoint_degrees']}/{g}",
                    f"h{h}/seen/{r['query_exposure']}/{g}",f"h{h}/style/{r['style']}/{s}"):
            pooled(key,r)
        groups[r["group"]][r["view"],s]=r
    pairs=defaultdict(list);group_exact=defaultdict(list)
    for gid,idx in groups.items():
        first=next(iter(idx.values()));h=first["hops"]
        def pair(name,a,b):
            p=(a["pred"],b["pred"],a["correct"],b["correct"])
            for k in (name+"/all",name+f"/h{h}"):pairs[k].append(p)
        for slot in (("label",) if paired else ("yes","no","unknown","flip")):
            a,b=idx["base",slot],idx["rename",slot]
            if not equivalent(a,b) or a["gold"]!=b["gold"]:raise ValueError("nonisomorphic rename")
            pair("rename/"+(a["gold"] if paired else slot),a,b)
            pair("rename-pooled",a,b)
        if paired:continue
        for view in ("base","rename"):
            y,n,u,f=[idx[view,s] for s in ("yes","no","unknown","flip")]
            changed=[(a,b) for a,b in zip(y["edges"],f["edges"],strict=True) if a!=b]
            if (len(changed)!=1 or changed[0][0]!=changed[0][1][::-1] or y["query"]!=f["query"] or
                    y["edges"]!=n["edges"] or y["query"]!=n["query"][::-1] or y["edges"]!=u["edges"]):
                raise ValueError("counterfactual mismatch")
            pair("same-facts-reverse-query",y,n);pair("same-query-flip-one-edge",y,f)
            for k in ("whole-yes-no-unknown/all",f"whole-yes-no-unknown/h{h}"):
                group_exact[k].append(all(t["correct"] for t in (y,n,u)))
        for k in ("six-renamed-triad/all",f"six-renamed-triad/h{h}"):
            group_exact[k].append(all(idx[v,s]["correct"] for v in ("base","rename") for s in ("yes","no","unknown")))
    ps={}
    for k,vs in pairs.items():
        ps[k]={"n":len(vs),"both_strict":sum(x and y for a,b,x,y in vs),
               "changed_output":sum(a!=b for a,b,x,y in vs),"same_valid_output":sum(a==b and a!="invalid" for a,b,x,y in vs),
               "predicted_transitions":dict(Counter(a+" / "+b for a,b,x,y in vs))}
    return {"cells":{k:cell(v) for k,v in buckets.items()},"pairs":ps,
            "whole_groups":{k:[sum(v),len(v)] for k,v in group_exact.items()}}


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--out",type=Path,required=True);args=ap.parse_args()
    if args.out.exists():raise FileExistsError(args.out)
    cases={};inputs={}
    for k,p in PACKS.items():cases[k],inputs[k]=load(k,p)
    names={n for rows in cases.values() for r in rows for n in r["names"]}
    print(f"reconstructing A sampler and literal exposure for {len(names)} names",flush=True)
    actual,possible,trace=exposure(names)
    args.out.mkdir(parents=True,exist_ok=False)
    for k,rs in cases.items():
        with (args.out/(k+".jsonl")).open("x",encoding="utf-8",newline="\n") as f:
            for r in rs:
                known=sum(n in actual for n in r["query"])
                union=sum(n in actual|possible for n in r["query"]) if not known else None
                r["query_exposure"]="both-A" if known==2 else "one-A" if known else "both-absent-all" if union==0 else "possible-run1-only"
                r["A_visible_query"]=[n in actual for n in r["query"]];r["run1_file_query"]=[n in possible for n in r["query"]]
                r["all_entities_absent_both"]=all(n not in actual and n not in possible for n in r["names"])
                f.write(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n")
        result=summarize(rs,k.startswith("paired"));result["all_entities_absent_both"]=summarize_cohort(rs,k.startswith("paired"))
        write(args.out/(k+".json"),result)
    write(args.out/"registry.json",dict(model=MODEL,inputs=inputs,exposure=trace,script=sha(Path(__file__))))
    print("finished",args.out,flush=True)


def summarize_cohort(rows,paired):
    by=defaultdict(list)
    for r in rows:by[r["group"]].append(r)
    good=[r for vs in by.values() if all(r["all_entities_absent_both"] for r in vs) for r in vs]
    return summarize(good,paired)


if __name__=="__main__": main()
