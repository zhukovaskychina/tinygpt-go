"""Render equal-distance interior-direction counterfactuals for the existing 48-question scorer."""
import gzip
import json
from collections import Counter
from prepare_open_rewire import ANS, CELLS

ARMS=("base","rename")
WORLDS=("base","cut","sham","rewrite")
INTRO="请根据已知信息回答。"
BLOCKED={"base":{1,3},"cut":{0,3},"sham":{1,4},"rewrite":{1,3}}


def read_plans(path):
    with gzip.open(path,"rt",encoding="utf8") as f:
        yield from map(json.loads,f)


def slots(plan):
    h=plan["h"]
    pad=int(plan["mixed"])
    width=h+1+2*pad
    pairs=[];queries=[]
    for lane in range(5):
        head=lane*width
        for j in range(width-1):
            pairs.append((lane,j-pad,head+j,head+j+1))
        if lane<3:
            u,v=head+pad,head+pad+h
            if plan["reverse"]:u,v=v,u
            queries.extend(((u,v),(v,u)))
    return pairs,queries


def rows(p,cohort):
    edges,queries=slots(p)
    for arm,names in zip(ARMS,p["names"][cohort],strict=True):
        gid=f"{p['id']}/{cohort}/{arm}"
        for world in WORLDS:
            rewrite=world=="rewrite"
            order=reversed(p["order"]) if rewrite else p["order"]
            clauses=[]
            for i in order:
                lane,j,u,v=edges[i]
                flipped=lane in BLOCKED[world] and p["flip_first"]<=j<=p["flip_last"]
                swap=bool(p["swaps"][i])^rewrite
                if swap:u,v=v,u
                small=bool(flipped)^p["reverse"]^swap
                clauses.append(names[u]+"比"+names[v]+("小。" if small else "大。"))
            body=("【推理】" if p["tag"] else "")+INTRO+"".join(clauses)
            bins=Counter()
            for ci,((x,y),cell) in enumerate(zip(queries,CELLS,strict=True)):
                if p["small_query"]:x,y=y,x
                q=body+names[x]+"比"+names[y]+("小吗？" if p["small_query"] else "大吗？")
                ans=ANS[ci][world=="cut"]
                if world in ("base","cut"):
                    group=gid+("/same-query/"+cell if ci<4 else "/"+world+"/stable")
                else:
                    group=gid+"/"+world+"/triad"+str(bins[ans])
                    bins[ans]+=1
                yield {"id":f"{gid}/{world}/{cell}","group":gid+"/"+world,"counterfactual_group":group,
                       "scene":p["id"],"split":p["split"],"task":"depth-interior-direction","hops":p["h"],
                       "cohort":cohort,"arm":arm,"world":world,"cell":cell,"mixed":p["mixed"],
                       "profile":p["profile"],"tagged":p["tag"],"answer":ans,"question":q,
                       "messages":[{"role":"user","content":q},{"role":"assistant","content":"答案："+ans+"。"}]}
