"""Independently audit the printed K comparisons, world interventions and shortcut ceilings."""
import argparse
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from itertools import permutations
import json
from pathlib import Path
import re
import subprocess
import sys

from audit_held_name_exposure import NameMatcher
from verify_role_expansion import old_data, public_names, read, records, require, sha


ROOT=Path(__file__).resolve().parents[1]
DIAG=ROOT/"data/reasoning-diagnostics"
PACK=DIAG/"twohop-paired-structure-k-v1"
I=ROOT/"out/single-fact-role-expansion-verified-20261202-v1/extracted"
MIX=DIAG/"one-fact-mixed-length-v1"
H=ROOT/"out/twohop-whole-scene-h-20261202-v2/degree"
PREFIX_SHORT="请根据已知信息回答。"
PREFIX_LONG="只按题中的比较回答，不能确定就答无法确定。名单："
PATTERN=re.compile(r"([\u3400-\u9fff]+?)比([\u3400-\u9fff]+?)([大小])")
LABELS=("是","否","无法确定")


def neighbors(edges):
    out=defaultdict(set)
    for x,y in edges:out[x].add(y)
    return out


def shortest(edges,start,end):
    adj=neighbors(edges);queue=deque([(start,())]);seen={start}
    while queue:
        node, path=queue.popleft()
        if node==end:return (*path,node)
        for child in adj[node]-seen:
            seen.add(child);queue.append((child,(*path,node)))
    return ()


def relocate(triple,mapping):
    left,right,comp=triple
    return mapping[left],mapping[right],comp


@dataclass
class Printed:
    question:str
    roster:tuple
    clauses:tuple
    query:tuple
    nodes:frozenset
    edges:frozenset
    path:tuple
    gold:str
    spans:tuple
    incidence:tuple


def parse(text):
    body=text.removeprefix("【推理】")
    roster=()
    if body.startswith(PREFIX_LONG):
        names,body=body[len(PREFIX_LONG):].split("。",1)
        roster=tuple(names.split("、"))
        require(len(set(roster))==len(roster) and body.count("由这些比较可知，")==1,"bad roster or prompt")
        body=body.replace("由这些比较可知，","")
    else:
        require(body.startswith(PREFIX_SHORT),"unrecognized question preamble")
        body=body[len(PREFIX_SHORT):]
    *sentences,last=body.split("。")
    require(last.endswith("吗？") and sentences,"missing terminal query/facts")
    tokens=[]
    for part in (*sentences,last[:-2]):
        match=PATTERN.fullmatch(part)
        require(match is not None,"unparsed printed relation")
        l,r,c=match.groups()
        require(l!=r and all(1<=len(n)<=4 and not set(n)&set("比大小") for n in (l,r)),"ambiguous name or self edge")
        tokens.append((l,r,c))
    *facts,query=tokens
    edges=frozenset((l,r) if c=="大" else (r,l) for l,r,c in facts)
    nodes=frozenset(n for edge in edges for n in edge)
    require(len(edges)==len(facts) and (not roster or set(roster)==nodes) and len(set(query[:2]) & nodes)==2,
            "invalid graph or missing anchor")
    require(all(n not in other for n in nodes for other in nodes if n!=other),"ambiguous within-scene entity substring")
    l,r,c=query
    x,y=(l,r) if c=="大" else (r,l)
    p1,p2=shortest(edges,x,y),shortest(edges,y,x)
    require(not(p1 and p2) and all(len(p) in (0,3) for p in (p1,p2)), "cycle, direct shortcut or non-two-hop path")
    spans=tuple(tuple(m.span() for m in re.finditer(re.escape(n),text)) for n in (l,r))
    inc=tuple((len(a),len(b),cmp, (a==l,a==r,b==l,b==r)) for a,b,cmp in facts)
    return Printed(text,roster,tuple(facts),query,nodes,edges,p1 or p2,"是" if p1 else "否" if p2 else "无法确定",spans,inc)


def paths(p):
    indeg=Counter(y for _,y in p.edges);outdeg=Counter(x for x,_ in p.edges)
    require(all(indeg[n]<=1 and outdeg[n]<=1 for n in p.nodes),"branched graph")
    nxt=dict(p.edges);parts=[]
    for head in sorted(n for n in p.nodes if not indeg[n]):
        chain=[head]
        while chain[-1] in nxt:
            child=nxt[chain[-1]]
            require(child not in chain,"cycle");chain.append(child)
        parts.append(tuple(chain))
    require(len(parts) in (2,3) and sum(map(len,parts))==len(p.nodes) and len(set(map(len,parts)))==1
            and len(parts[0]) in (3,5),"unexpected chain silhouette")
    return parts


def signatures(p):
    indeg=Counter(y for _,y in p.edges);outdeg=Counter(x for x,_ in p.edges)
    return {n:(indeg[n],outdeg[n]) for n in p.nodes}


def iso(rows,worlds,cells,edit):
    a=rows["base","base",cells[0]];b=rows["augmented","base",cells[0]]
    source=paths(a);target=paths(b)
    for order in permutations(target):
        if any(len(l)!=len(r) for l,r in zip(source,order)):continue
        m={x:y for path,other in zip(source,order) for x,y in zip(path,other)}
        if any(len(x)!=len(y) for x,y in m.items()):continue
        if edit=="reverse-facts" and any(x!=y for x,y in m.items()):continue
        if edit=="rename-within" and (set(m)!=set(m.values()) or any(x==y for x,y in m.items())):continue
        if edit in ("rename-disjoint","rename-and-shuffle") and set(m)&set(m.values()):continue
        seq_a=[relocate(t,m) for t in a.clauses]
        if set(seq_a)!=set(b.clauses):continue
        order=[seq_a.index(t) for t in b.clauses];ident=list(range(len(order)))
        if (edit in ("rename-within","rename-disjoint") and order!=ident or edit=="reverse-facts" and order!=ident[::-1]
                or edit=="rename-and-shuffle" and order==ident):continue
        valid=True
        for w in worlds:
            for c in cells:
                x=rows["base",w,c];y=rows["augmented",w,c]
                if not(x.gold==y.gold and relocate(x.query,m)==y.query and tuple(m[n] for n in x.roster)==y.roster
                       and tuple(relocate(x.clauses[i],m) for i in order)==y.clauses):
                    valid=False;break
            if not valid:break
        if valid:return True
    return False


def ceilings(cases):
    by_feature=defaultdict(lambda:defaultdict(Counter))
    for p in cases:
        l,r,cmp=p.query
        adj=neighbors([*p.edges,*[(y,x) for x,y in p.edges]])
        undirected_middle=bool(adj[l]&adj[r])
        first_order=p.spans[0][0]<p.spans[1][0]
        feats={"gold_prior":(),"literal_query_only":p.query,"first_name_order_and_lengths":(first_order,len(l),len(r),cmp),
               "complete_facts_but_no_query":(p.roster,p.clauses),
               "complete_query_with_full_endpoint_positions_and_all_fact_order_polarities":(
                    p.query,p.spans,p.incidence,tuple(map(len,p.roster)),tuple(signatures(p)[n] for n in (l,r))),
               "shares_undirected_middle_only":undirected_middle,
               "literal_query_plus_shares_undirected_middle":(p.query,undirected_middle)}
        for key,value in feats.items():by_feature[key][value][p.gold]+=1
    return {k:(sum(max(d.values()) for d in table.values()),all(len(d)==1 for d in table.values())) for k,table in by_feature.items()}


def audit_scene(group):
    first=group[0];kind=first["kind"];edit=first["edit"]
    require(kind in ("gain-loss","path-sham") and edit in ("reverse-facts","rename-within","rename-disjoint","rename-and-shuffle"),
            "unknown intervention")
    worlds=("base","cut","sham") if kind=="path-sham" else ("base","cut")
    cells=("forward","reverse") if kind=="path-sham" else ("loss","gain","stable")
    xs={}
    for r in group:
        key=(r["representation"],r["world"],r["cell"])
        p=parse(r["messages"][0]["content"])
        require(key not in xs and r["kind"]==kind and edit==r["edit"] and p.question==r["question"] and
                r["answer"]==p.gold and r["messages"]==[{"role":"user","content":p.question},{"role":"assistant","content":"答案："+p.gold+"。"}],
                "gold/message or metadata collision")
        require(bool(p.roster)==r["long_form"] and p.question.startswith("【推理】")==r["tagged"],"style drift")
        widths={len(n) for n in p.nodes}
        require(widths==({2,3,4} if r["width"]=="mixed" else {int(r["width"])}),"width metadata drift")
        xs[key]=p
    require(set(xs)=={(rep,w,c) for rep in ("base","augmented") for w in worlds for c in cells},"missing scene cell")
    for rep in ("base","augmented"):
        require(Counter(xs[rep,w,c].gold for w in worlds for c in cells)==dict.fromkeys(LABELS,2),"unbalanced six")
        for w in worlds:
            require(len({xs[rep,w,c].clauses for c in cells})==1,"world differs between simultaneous queries")
        for c in cells:
            a=xs[rep,"base",c];b=xs[rep,"cut",c]
            reference=signatures(a)
            for w in worlds[1:]:
                v=xs[rep,w,c]
                require(a.query==v.query and a.roster==v.roster and reference==signatures(v) and a.spans==v.spans and
                        a.incidence==v.incidence,"query, occurrence, layout or directed node degree changed")
                require(sorted(map(len,paths(a)))==sorted(map(len,paths(v))),"component silhouette drift")
            require(len(a.edges-b.edges)==len(b.edges-a.edges)==2,"cut does not use a two-edge switch")
            if kind=="path-sham":
                stable=xs[rep,"sham",c]
                require(a.path and not b.path and stable.gold==a.gold and stable.path and stable.path[1]!=a.path[1] and
                        len(a.edges-stable.edges)==len(stable.edges-a.edges)==4,"sham is trivial or altered truth")
            elif c=="loss":require(a.path and not b.path,"false loss")
            elif c=="gain":require(not a.path and b.path,"false gain")
            else:require(a.path==b.path and len(a.path)==3,"stable query lacks an unchanged proof")
        if kind=="path-sham":
            require(all(xs[rep,w,"forward"].query[:2]==xs[rep,w,"reverse"].query[:2][::-1] for w in worlds),"reverse query drift")
    require(iso(xs,worlds,cells,edit),"no single node/fact permutation explains both representations in all worlds")
    return xs,ceilings(list(xs.values()))


def key(q):return "".join(q.removeprefix("【推理】").split())


def run(out):
    require(not out.exists(),"output exists")
    old,_=old_data();protected,_=public_names(old)
    for f in (I/"eval/train.jsonl",I/"eval/dev-known.jsonl",MIX/"dev-known.jsonl",MIX/"dev-novel.jsonl"):
        protected[f.as_posix()]={n for r in records(f) for n in r["pair"]}
    forbidden=set.union(*protected.values());matcher=NameMatcher(sorted(forbidden))
    manifest=read(PACK/"manifest.json"); scenes=read(PACK/"scenes.json")
    require(sha(PACK/"scenes.json")==manifest["scenes_sha256"],"source index SHA drift")
    all_prompts={};registered={};shortcuts={};names={};stats={};scene_sets={}
    for split in ("train","fit","open"):
        p=PACK/(split+".jsonl");groups=defaultdict(list);pool=set();qs=set();ids=set();source_rows=[]
        counter=Counter();summary=defaultdict(lambda: defaultdict(Counter))
        scene_signatures=set()
        require(sha(p)==manifest["files"][p.name]["sha256"],"changed K source " + split)
        for r in records(p):
            require(r["id"] not in ids and r["question"] not in qs and not any(matcher.hits(r["question"])) and
                    not any(matcher.hits(r["messages"][1]["content"])),"duplicate or protected spelling")
            ids.add(r["id"]);qs.add(r["question"]);groups[r["scene"]].append(r);source_rows.append(r)
        for gid,group in groups.items():
            xs,ceil=audit_scene(group)
            r=group[0];kind=r["kind"];counter[kind]+=1;counter["edit/"+r["edit"]]+=1;counter["width/"+r["width"]]+=1
            ps=list(xs.values());pool.update(n for p in ps for n in p.nodes)
            counter["no_path_rows"]+=sum(not p.path for p in ps);counter["exact_two_hop_rows"]+=sum(bool(p.path) for p in ps)
            for name,(correct,pure) in ceil.items():
                for level in ("all",kind):
                    v=summary[level][name]
                    v.update(best_rows=correct,total_rows=12,possible_all12=int(pure),scenes=1)
            scene_signatures.add(tuple(sorted(q.question for q in ps)))
        spec=manifest["files"][p.name]
        require((len(groups),len(ids))==(spec["scenes"],spec["rows"]),"incorrect split size")
        shortcuts[split]=summary;stats[split]=dict(counter);names[split]=pool;scene_sets[split]=set(groups)
        registered[split]={r["id"]:r for r in source_rows};all_prompts[split]=qs
        if split=="train":
            for i,entry in enumerate(scenes):
                actual={rep:[source_rows[j]["id"] for j in indexes] for rep,indexes in entry["representations"].items()}
                require(all(len(seq)==6 and all(ident.split("/")[:2]==[entry["scene"],rep] for ident in seq)
                    for rep,seq in actual.items()) and set(actual)=={"base","augmented"}, "scene-index and actual row mismatch")
            flat=[i for entry in scenes for indices in entry["representations"].values() for i in indices]
            require(sorted(flat)==list(range(len(ids))),"scene index does not partition training rows")
    require(scene_sets["fit"]==set(manifest["fit_scene_ids"]) and all(registered["train"][id]==r for id,r in registered["fit"].items()),
            "fit is not an exact source subset")
    require(not scene_sets["open"]&scene_sets["train"] and not all_prompts["open"]&all_prompts["train"],"open prompt leaked")
    norm={s:{key(t) for t in v} for s,v in all_prompts.items()}
    require(not norm["open"]&norm["train"],"open/training duplicate after stripping tag")
    prior_spec=read(MIX/"manifest.json")["historical_inputs_sha256"]
    sources={ROOT/p:h for p,h in prior_spec.items() if not p.endswith(".txt")}
    sources[MIX/"train.jsonl"]=sha(MIX/"train.jsonl")
    for split in ("fit","open"):
        baseline=H/"tiny-fit/degree-control-fit.jsonl" if split=="fit" else DIAG/"entity-bridge-course-v2/degree-control-dev.jsonl"
        if baseline.is_file():sources[baseline]=sha(baseline)
    old_counts={};targets=norm["train"]|norm["open"]
    for path,expected in sources.items():
        require(sha(path)==expected,"historical source mismatch")
        hit=0
        for r in records(path):
            hit+=sum(key(m["content"]) in targets for m in r["messages"] if m["role"]=="user")
        old_counts[path.relative_to(ROOT).as_posix()]={"sha256":expected,"normalized_previous_user_query_hits":hit}
        require(hit==0,"previous exact training/evaluation prompt reused")
    seal=json.loads(subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck","train.jsonl","open.jsonl"],
        cwd=PACK,check=True,capture_output=True,encoding="utf8").stdout)
    require(seal==read(PACK/"reservation-recheck.json") and seal["matched_reserved_names"]==0,"reservation mismatch")
    I_names={n for row in records(I/"scene-pairs.jsonl") for n in row["pair"]}
    easy_names={n for row in records(H/"tiny-fit/degree-control-fit.jsonl") if row["name_style"]=="simple"
                for n in re.search(r"名单：([^。]+)。",row["question"])[1].split("、")}
    require((names["train"]|names["open"])<=I_names|easy_names,"unregistered K name")
    report={"verified":True,"scope":"open diagnostics only; no training/model calls","files_sha256":{
            p.name:sha(p) for p in PACK.iterdir() if p.is_file()},
            "audit_script_sha256":sha(Path(__file__)),"stats":stats,"feature_ceiling":shortcuts,"source_crosscheck":old_counts,
            "same_open_vs_training_exact_prompt_count":len(norm["open"]&norm["train"]),"fit_exact_train_rows":len(registered["fit"]),
            "registered_name_count":{k:len(v) for k,v in names.items()},"open_names_not_in_actual_K_train":len(names["open"]-names["train"]),
            "open_name_source":{"I_registered":len(names["open"]&I_names),"H_simple":len(names["open"]&easy_names)},
            "protected_open_full_spellings":len(forbidden),"protected_spelling_visible_hits":0,"anonymous_reservation":seal,
            "meaning":"For each named projection, best_rows permits a separate hindsight lookup within each scene. possible_all12 counts scenes where a lookup could get all twelve rows.",
            "geometry":"all worlds are 2 or 3 disjoint directed paths of 3 or 5 nodes; no in/out branching; undirected common-neighbor presence separates known from unknown. No known sign changes for a fixed query."}
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf8",newline="\n") as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write("\n")
    print("verified",sha(out))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--out",type=Path,required=True)
    run(parser.parse_args().out)
