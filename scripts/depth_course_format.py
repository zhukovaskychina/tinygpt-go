"""Deterministic compact-scene rendering for the opened 3–9-hop curriculum."""
import gzip
import json
from collections import Counter

from prepare_open_rewire import CELLS, ANS

WORLDS=("base","cut","sham","rewrite")
ARMS=("base","rename")
INTRO="请根据已知信息回答。"


def read_plans(path):
    with gzip.open(path,"rt",encoding="utf8") as f:
        yield from map(json.loads,f)


def graphs(p):
    h=p["h"]; width=h+1
    lanes=[list(range(i*width,(i+1)*width)) for i in range(3)]
    a,b,c=lanes
    core=[pair for path in lanes for pair in zip(path,path[1:])]
    if p["mixed"]:
        for i,path in enumerate(lanes):
            core.extend(((3*width+2*i,path[0]),(path[-1],3*width+2*i+1)))
    k=p["cut"]; offset=k+1
    cut=core.copy()
    cut[k],cut[h+k]=(a[k],b[offset]),(b[k],a[offset])
    perm={a[offset]:b[offset],b[offset]:a[offset]}
    sham=[(perm.get(u,u),perm.get(v,v)) for u,v in core]
    qs=((a[0],a[-1]),(a[-1],a[0]),(a[0],b[-1]),(b[-1],a[0]),(c[0],c[-1]),(c[-1],c[0]))
    return {"base":core,"cut":cut,"sham":sham,"rewrite":core},qs


def rows(p,cohort):
    worlds,qs=graphs(p)
    intro=("【推理】" if p["tag"] else "")+INTRO
    for arm,ns in zip(ARMS,p["names"][cohort],strict=True):
        for world in WORLDS:
            reverse=world=="rewrite"
            order=p["order"][::-1] if reverse else p["order"]
            clauses=[]
            for i in order:
                u,v=worlds[world][i]
                small=bool(p["signs"][i])^reverse
                s,t=(v,u) if small else (u,v)
                clauses.append(ns[s]+"比"+ns[t]+("小。" if small else "大。"))
            prefix=intro+"".join(clauses)
            counts=Counter()
            for ci,((u,v),cell) in enumerate(zip(qs,CELLS,strict=True)):
                s,t=(v,u) if p["small_query"] else (u,v)
                question=prefix+ns[s]+"比"+ns[t]+("小吗？" if p["small_query"] else "大吗？")
                ans=ANS[ci][world=="cut"]
                gid=f"{p['id']}/{cohort}/{arm}"
                if world in ("base","cut") and ci<4:
                    pair=gid+"/same-query/"+cell
                elif world in ("base","cut"):
                    pair=gid+"/"+world+"/stable"
                else:
                    pair=gid+"/"+world+"/triad"+str(counts[ans])
                    counts[ans]+=1
                yield {"id":f"{gid}/{world}/{cell}","group":gid+"/"+world,"counterfactual_group":pair,"scene":p["id"],
                       "split":p["split"],"task":"depth-course","hops":p["h"],"cohort":cohort,"arm":arm,"world":world,
                       "cell":cell,"profile":p["profile"],"mixed":p["mixed"],"tagged":p["tag"],"answer":ans,"question":question,
                       "messages":[{"role":"user","content":question},{"role":"assistant","content":f"答案：{ans}。"}]}
