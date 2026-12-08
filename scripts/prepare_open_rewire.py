"""Build opened, degree- and endpoint-position-matched graph counterfactuals."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import re


SEED=20261202791
PREFIX="【推理】请根据已知信息回答。"
CELLS=("forward-loss","reverse-loss","forward-gain","reverse-gain","stable-forward","stable-reverse")
ANS=(("是","无法确定"),("否","无法确定"),("无法确定","是"),("无法确定","否"),("是","是"),("否","否"))
COHORTS=("familiar","public_novel")
WORLDS=("original","rewired")
COUNTS={2:120,3:16,4:16,5:16,6:16}


def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def parse(question):
    if not question.startswith(PREFIX): raise ValueError("bad question")
    *facts,query=question[len(PREFIX):].split("。")
    def pair(s,end):
        m=re.fullmatch(r"([^比大小。]+)比([^比大小。]+)([大小])"+end,s)
        if not m:raise ValueError("malformed comparison "+s)
        a,b,sense=m.groups()
        return ((a,b) if sense=="大" else (b,a)),sense
    return [pair(s,"")[0] for s in facts],pair(query,"吗？")[0],facts,query


def dist(edges,a,b):
    reached={a};front={a}
    for n in range(1,len(edges)+1):
        front={v for u,v in edges if u in front}-reached
        if b in front:return n
        reached.update(front)
        if not front:return None


def verify(scene):
    if len(scene)!=24 or len({r["id"] for r in scene})!=24:raise ValueError("incomplete scene")
    rendered={}
    h=scene[0]["hops"]
    for r in scene:
        k=(r["view"],r["world"],r["test"])
        if k in rendered:raise ValueError("duplicate cell")
        edges,(l,rr),facts,q=parse(r["question"])
        fwd,back=dist(edges,l,rr),dist(edges,rr,l)
        if fwd and back:raise ValueError("cycle")
        gold="是" if fwd else "否" if back else "无法确定"
        if gold!=r["answer"] or (fwd or back) not in (None,h):raise ValueError("wrong semantic target or shortcut")
        if len(edges)!=3*h or len(set(edges))!=len(edges):raise ValueError("duplicate or missing facts")
        if {l,rr}-{n for e in edges for n in e}:raise ValueError("missing endpoint")
        rendered[k]=(r,edges,(l,rr),facts,q)
    for v in COHORTS:
        for world in WORLDS:
            if Counter(rendered[v,world,t][0]["answer"] for t in CELLS)!={"是":2,"否":2,"无法确定":2}:
                raise ValueError("world unbalanced")
            if len({tuple(rendered[v,world,t][3]) for t in CELLS})!=1:raise ValueError("varying evidence in world")
        for i,t in enumerate(CELLS):
            x,y=[rendered[v,w,t] for w in WORLDS]
            if (x[0]["answer"],y[0]["answer"])!=ANS[i] or x[2]!=y[2] or x[4]!=y[4]:raise ValueError("wrong intervention")
            e,f=x[1],y[1]
            if len(set(e)-set(f))!=2 or len(set(f)-set(e))!=2:raise ValueError("wrong edge count")
            if sum(i!=j for i,j in zip(e,f,strict=True))!=2:raise ValueError("unaligned intervention")
            if any(Counter(n[side] for n in e)!=Counter(n[side] for n in f) for side in (0,1)):
                raise ValueError("endpoint degrees changed")
            ta,tb="。".join(x[3]),"。".join(y[3])
            for n in x[2]:
                if [m.span() for m in re.finditer(n,ta)]!=[m.span() for m in re.finditer(n,tb)]:
                    raise ValueError("query name position moved")
    def abstract(z):
        r,edges,q,facts,_=z
        labels={n:i for i,n in enumerate(dict.fromkeys([n for e in edges for n in e]))}
        return ([(labels[a],labels[b]) for a,b in edges],tuple(labels[n] for n in q),
                [s[-1] for s in facts],r["question"][-3])
    for world in WORLDS:
        for t in CELLS:
            if abstract(rendered["familiar",world,t])!=abstract(rendered["public_novel",world,t]):
                raise ValueError("renamed evidence or query structure changed")
    return rendered


def generate(names,out):
    document=json.loads(names.read_bytes())
    rng=random.Random(SEED);pool={};registry={}
    for c in COHORTS:
        for length in (2,3,4):
            values=sorted(n for n in document[c] if len(n)==length)
            rng.shuffle(values);pool[c,length]=values
    out.mkdir(parents=True,exist_ok=False)
    seen={v:set() for v in COHORTS};stats=Counter()
    with (out/"cases.jsonl").open("xb") as fh:
        for h,num in COUNTS.items():
            # Half the scenes ask each textual comparison form, independently of every gold label.
            policies=[(i%3+2,i%2,(i//2)%2) for i in range(num)]
            rng.shuffle(policies)
            for idx,(length,surface,side) in enumerate(policies):
                gid=f"open-rewire-{h}-{idx:03d}"
                count=3*(h+1)
                identity={}
                for c in COHORTS:
                    bucket=pool[c,length]
                    if len(bucket)<count:raise ValueError(f"insufficient unshared {c} names length {length}")
                    identity[c]=[bucket.pop() for j in range(count)]
                    if seen[c].intersection(identity[c]):raise ValueError("names reused across scenes")
                    seen[c].update(identity[c])
                cuts=list(range(h))
                cut=cuts[idx%h]
                nodes=[list(range(k*(h+1),(k+1)*(h+1))) for k in range(3)]
                a,b,c=nodes
                chain=[(p[i],p[i+1]) for p in nodes for i in range(h)]
                changed=chain.copy()
                i,j=cut,h+cut
                if cut==h-1 or (cut!=0 and side):
                    changed[i],changed[j]=(chain[j][0],chain[i][1]),(chain[i][0],chain[j][1])
                else:
                    changed[i],changed[j]=(chain[i][0],chain[j][1]),(chain[j][0],chain[i][1])
                order=list(range(len(chain)));rng.shuffle(order)
                # Alternating relator choices guarantee that both fact forms occur in each scene.
                small=[(u+idx)%2 for u in range(len(chain))];rng.shuffle(small)
                queries=[(a[0],a[-1]),(a[-1],a[0]),(a[0],b[-1]),(b[-1],a[0]),(c[0],c[-1]),(c[-1],c[0])]
                rows=[]
                for coh,ns in identity.items():
                    def comp(u,v,flip):
                        return ns[v]+"比"+ns[u]+"小" if flip else ns[u]+"比"+ns[v]+"大"
                    for wi,edges in enumerate((chain,changed)):
                        facts="".join(comp(*edges[k],small[k])+"。" for k in order)
                        for qi,(u,v) in enumerate(queries):
                            q=PREFIX+facts+comp(u,v,surface)+"吗？"
                            test=CELLS[qi];world=WORLDS[wi];ans=ANS[qi][wi]
                            rows.append(dict(id="/".join((gid,coh,world,test)),group=gid,view=coh,
                                slot="label",test=test,world=world,hops=h,style="小" if surface else "大",
                                question=q,answer=ans,messages=[{"role":"user","content":q},{"role":"assistant","content":"答案："+ans+"。"}]))
                verify(rows)
                for r in rows:fh.write((json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n").encode())
                registry[gid]={k:{"names":ns,"min_A_binding_draws":min(document["familiar"][n] for n in ns)
                             if k=="familiar" else 0} for k,ns in identity.items()}
                stats[(h,"小" if surface else "大")]+=1
    manifest={"opened":True,"deployment":False,"seed":SEED,"scenes_per_depth":COUNTS,
              "rows":sum(COUNTS.values())*24,"names_per_cohort":{c:len(ns) for c,ns in seen.items()},
              "surfaces":{str(k):v for k,v in stats.items()},"name_registry_sha256":sha(names),"generator_sha256":sha(Path(__file__)),
              "cases_sha256":sha(out/"cases.jsonl"),"scope":"open diagnostic; public_novel screened through C-v2; D exposure depends on its final data"}
    for name,doc in (("manifest",manifest),("names-by-scene",registry)):
        (out/(name+".json")).write_bytes((json.dumps(doc,ensure_ascii=False,indent=2)+"\n").encode())
    print(json.dumps(manifest,ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--names",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();generate(a.names,a.out)
