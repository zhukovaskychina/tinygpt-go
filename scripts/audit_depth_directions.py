"""Check printed direction panels and compare their observable features across all four worlds."""
import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import groupby
import hashlib
import json
from pathlib import Path

from depth_direction_format import read_plans, rows
from depth_name_isolation import possible_reserved
from prepare_depth_course import raw
from prepare_open_rewire import CELLS
from verify_role_expansion import DIAG, ROOT, read, require, sha

OLD=DIAG/"depth-course-3to9-v2"
ANSWERS={"是","否","无法确定"}


def roster_id(names):
    return hashlib.sha256("\n".join(sorted(names)).encode()).digest()


def clause(line):
    left,right=line[:-1].split("比")
    require(left and right and line[-1] in "大小","invalid printed fact")
    return left,right,line[-1]


@lru_cache(maxsize=24)
def parse_prefix(text):
    intro=text.removeprefix("【推理】")
    header="请根据已知信息回答。"
    require(intro.startswith(header),"bad instruction")
    parsed=[clause(s) for s in intro[len(header):].split("。")]
    slots=tuple((a,b) for a,b,_ in parsed)
    signs="".join(w for a,b,w in parsed)
    directed=frozenset((a,b) if w=="大" else (b,a) for a,b,w in parsed)
    adjacency=defaultdict(set)
    incident=defaultdict(set)
    for a,b in directed:
        adjacency[a].add(b);adjacency[b].add(a)
        incident[a].add((a,b));incident[b].add((a,b))
    require(len(directed)==len(slots) and all(len(s)<=2 for s in adjacency.values()),"bad forest")
    require(sum(len(s)==1 for s in adjacency.values())==10,"five paths required")
    degree=tuple(sorted((len(es),sum(a==k for a,b in es)) for k,es in incident.items()))
    return slots,signs,directed,adjacency,incident,degree


def path(adj,x,y):
    queue=deque([x]);parents={x:None}
    while queue:
        n=queue.popleft()
        if n==y:break
        for v in adj[n]:
            if v not in parents:parents[v]=n;queue.append(v)
    require(y in parents,"weak disconnect in direction control")
    out=[y]
    while out[-1]!=x:out.append(parents[out[-1]])
    return out[::-1]


def best(bins):
    return sum(max(counts.values()) for counts in bins.values())


def check_scene(rs,h):
    require(len(rs)==len({r["id"] for r in rs})==48,"partial or duplicate scene")
    stats=Counter();masks=defaultdict(lambda:defaultdict(Counter));old={};anchors={};names={}
    cells=Counter();grouped=defaultdict(list);evidence={};longest=0
    for r in rs:
        a,w,c=r["arm"],r["world"],r["cell"]
        q=r["question"];prefix,query=q.rsplit("。",1)
        require(query.endswith("吗？"),"bad printed query")
        l,t,cmp=clause(query[:-2]);x,y=(l,t) if cmp=="大" else (t,l)
        slots,signs,edges,adj,local,degree=parse_prefix(prefix)
        track=path(adj,x,y)
        require(len(track)==h+1,"incorrect weak shortest distance")
        bits=[(u,v) in edges for u,v in zip(track,track[1:])]
        ans="是" if all(bits) else "否" if not any(bits) else "无法确定"
        changes=sum(u!=v for u,v in zip(bits,bits[1:]))
        require((changes==2 if ans=="无法确定" else changes==0) and bits[0]==bits[-1],"wrong interior blocker")
        require(ans==r["answer"] and r["messages"]==[{"role":"user","content":q},{"role":"assistant","content":"答案："+ans+"。"}],"gold drift")
        if w=="base":old[a,c]=(slots,signs,edges,local[x],local[y],degree,query)
        else:
            os,ov,oe,ox,oy,od,oq=old[a,c]
            require(query==oq and ox==local[x] and oy==local[y] and degree==od,"query or endpoint incident directions changed")
            if w=="rewrite":
                require(slots==tuple((v,u) for u,v in reversed(os)) and oe==edges,"rewrite not equivalent")
            else:
                require(slots==os and signs.count("大")==ov.count("大") and edges!=oe,"world moved names, changed counts or repeated graph")
        if c==CELLS[0]:
            evidence[a,w]=edges
            names[a]=set(adj)
        anchors[a,w,c]=(query,ans)
        cells[a,w,ans]+=1;grouped[r["counterfactual_group"]].append(ans)
        stats["rows"]+=1;stats["unknown_same_weak_distance"]+=ans=="无法确定"
        stats["proved_exact_directed_depth"]+=ans!="无法确定"
        longest=max(longest,len(q))
        # Give each hypothetical lookup the true identity of the query inside this scene.
        # Identical keys may choose their best label after seeing the gold.
        feat={"weak_distance":h,"ordered_unsigned_and_query":(slots,query),
              "ordered_unsigned_query_local_arrows_counts":(slots,query,frozenset(local[x]),frozenset(local[y]),degree,signs.count("大")),
              "ordered_comparator_words_and_query":(signs,query)}
        for typ,key in feat.items():
            masks[typ][key][ans]+=1
            if w in ("base","cut") and c in CELLS[:4]:
                masks[typ+"/core"][key][ans]+=1
    require(len(names)==2 and not names["base"]&names["rename"],"incomplete rename")
    require(len(cells)==24 and set(cells.values())=={2},"unbalanced triad")
    require(all(len(v)==len(set(v)) and len(v) in (2,3) for v in grouped.values()),"invalid optimizer group")
    for a in names:
        require(len({evidence[a,w] for w in ("base","cut","sham")})==3,"missing counterfactual")
        for c in CELLS:
            q,b=anchors[a,"base",c]
            require(anchors[a,"sham",c]==anchors[a,"rewrite",c]==(q,b),"stable worlds changed gold")
            require((b!=anchors[a,"cut",c][1])==(c in CELLS[:4]),"change/stability cell not genuine")
    for typ,bins in masks.items():
        total=16 if typ.endswith("/core") else 48
        val=best(bins);stats["best/"+typ]+=val;stats["all/"+typ]+=val==total
    require(stats["best/ordered_unsigned_and_query/core"]==stats["best/ordered_unsigned_query_local_arrows_counts/core"]==8,
            "endpoint or unsigned shortcut solves core")
    return stats,longest,names


def old_rosters(h):
    out=set()
    for p in read_plans(OLD/f"h{h}-open.jsonl.gz"):
        for arms in p["names"].values():out.update(roster_id(ns) for ns in arms)
    with (OLD/f"h{h}-train.jsonl").open("rb") as f:
        for r in map(json.loads,f):
            if r["world"]=="base" and r["cell"]==CELLS[0]:
                graph=parse_prefix_old(r["question"])
                out.add(roster_id(graph))
    return out


def parse_prefix_old(q):
    text=q.removeprefix("【推理】").removeprefix("请根据已知信息回答。")
    return {n for s in text.split("。")[:-1] for n in clause(s)[:2]}


def one_depth(args):
    folder,h=args
    mf=read(folder/"manifest.json")["depths"][str(h)]
    for obj in mf.values():
        if isinstance(obj,dict):require(sha(folder/obj["file"])==obj["sha256"],"file drift")
    train={};seen=set();stats=defaultdict(Counter);longest=0;total=Counter()
    visible=set();novel=set(); all_rosters=set()
    def inspect(rs,key):
        nonlocal longest
        s,maximum,names=check_scene(rs,h);longest=max(longest,maximum);stats[key].update(s)
        if key!="fit":
            for ns in names.values():
                sig=roster_id(ns)
                require(sig not in all_rosters,"duplicate roster")
                all_rosters.add(sig)
                require(all(not possible_reserved(n) for n in ns),"reserved grammar")
                if key=="train":visible.update(ns)
                if key=="familiar":require(ns<=visible,"familiar name missing in actual training")
                if key=="public_novel":novel.update(ns)
        total[key]+=1
    with (folder/mf["train"]["file"]).open("rb") as f:
        for sid,group in groupby(map(json.loads,f),lambda r:r["scene"]):
            rs=list(group);inspect(rs,"train");train[sid]=hashlib.sha256(b"".join(map(raw,rs))).digest()
    for p in read_plans(folder/mf["fit"]["file"]):
        rs=list(rows(p,"training"));inspect(rs,"fit")
        require(p["id"] not in seen and hashlib.sha256(b"".join(map(raw,rs))).digest()==train[p["id"]],"non-byte-identical fit")
        seen.add(p["id"])
    for p in read_plans(folder/mf["open"]["file"]):
        require(len(p["names"])==2 and p["id"] not in seen,"duplicate opened scene");seen.add(p["id"])
        fam,pub=p["names"]["familiar"],p["names"]["public_novel"]
        for arms in (fam,pub):
            for ns in arms:
                require(len(ns)==len(set(ns))==p["n"],"duplicate entities")
        require([[len(n) for n in v] for v in fam]==[[len(n) for n in v] for v in pub],"unmatched name lengths")
        control=None
        for k in ("familiar","public_novel"):
            rs=list(rows(p,k));inspect(rs,k)
            # Require exact comparisons/queries to differ only by the registered lexical bijection.
            def signature(batch,rosters):
                ids=[{n:i for i,n in enumerate(ns)} for ns in rosters]
                for r in batch:
                    prefix,query=r["question"].rsplit("。",1);ss,signs,*_=parse_prefix(prefix)
                    a,b,cmp=clause(query[:-2]);idx=ids[int(r["arm"]=="rename")]
                    yield (r["world"],r["cell"],tuple((idx[u],idx[v]) for u,v in ss),signs,idx[a],idx[b],cmp,r["answer"])
            if k=="familiar":
                control=list(signature(rs,fam))
            else:
                require(control==list(signature(rs,pub)),"unmatched familiar/novel worlds")
    require(dict(total)=={"train":256,"fit":100,"familiar":2000,"public_novel":2000},"size mismatch")
    require(not novel&visible and longest+128<1024,"name overlap or context overflow")
    print("audited printed depth",h,total,flush=True)
    return h,{"scenes":dict(total),"metrics":dict(stats),"max_question_characters":longest,
              "distinct_training_names":len(visible),"distinct_open_novel_names":len(novel)},all_rosters,old_rosters(h),visible,novel


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--workers",type=int,default=4);a=p.parse_args()
    require(not a.out.exists(),"audit output exists")
    union=set();original=set();training=set();opened=set();stages={}
    with ProcessPoolExecutor(max_workers=a.workers) as workers:
        for h,stats,rosters,old,seen,nov in workers.map(one_depth,((a.pack,h) for h in range(3,10))):
            require(not union&rosters,"duplicate roster across depths");union.update(rosters)
            original.update(old);training.update(seen);opened.update(nov);stages[h]=stats
    require(not union&original and not training&opened,"old/new named graph or public name overlap")
    require(opened<=set(read(ROOT/"out/depth-course-open-20261202-v1/name-inventory.json")["public_novel"]),
            "open words outside screened historical public inventory")
    report={"status":"passed","pack_sha256":sha(a.pack/"manifest.json"),"audit_sha256":sha(Path(__file__)),
            "depths":stages,"unique_new_rosters":len(union),"unique_old_rosters":len(original),
            "old_new_roster_overlap":0,"training_open_novel_identity_overlap":0,
            "distinct_training_names":len(training),"distinct_open_novel_names":len(opened)}
    with a.out.open("x",encoding="utf8",newline="\n") as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write("\n")


if __name__=="__main__":
    main()
