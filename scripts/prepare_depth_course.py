"""Freeze per-depth training dialogs and matched, compact open evaluation scenes."""
import argparse
import gzip
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

from depth_course_format import graphs,rows
from depth_name_isolation import possible_reserved

PROFILES=("ordinary","same_first","same_last","ordinary","nested","same_first","same_last","ordinary")
SHAPES=((2,3),(2,4),(3,4))


def sha(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()


def raw(value):
    return (json.dumps(value,ensure_ascii=False,separators=(",",":"))+"\n").encode()


class Pool:
    def __init__(self,ns):
        self.names=set(ns)
        self.by_len=defaultdict(list)
        self.pairs=defaultdict(list)
        first,last=defaultdict(list),defaultdict(list)
        for name in sorted(self.names):
            if possible_reserved(name): raise ValueError("possible reserved stem in selected pool")
            L=len(name)
            self.by_len[L].append(name)
            first[L,name[0]].append(name);last[L,name[-1]].append(name)
            for i in range(2,L):
                if name[:i] in self.names: self.pairs[i,L].append((name[:i],name))
        self.grouped={}
        for mode,src in (("same_first",first),("same_last",last)):
            self.grouped[mode]={L:[opts for (length,ch),opts in src.items() if length==L and len(opts)>1] for L in (2,3,4)}

    def take(self,rng,p,arm,avoid):
        kind=p["profile"]; L=p["length"]
        filler_forbid=set(avoid)
        if kind=="nested" and arm==0 and len(self.pairs[tuple(p["shapes"][1])])==1:
            filler_forbid.update(self.pairs[tuple(p["shapes"][1])][0])
        for _ in range(1000):
            if kind=="nested":
                pair=list(rng.choice(self.pairs[tuple(p["shapes"][arm])]))
            elif kind in self.grouped:
                pair=rng.sample(rng.choice(self.grouped[kind][L]),2)
            else:
                pair=rng.sample(self.by_len[L],2)
                if set(pair[0])&set(pair[1]):continue
            if avoid&set(pair): continue
            if p["reverse_focus"]:pair.reverse()
            others=rng.sample(self.by_len[L],p["n"]+min(len(avoid),p["n"]))
            others=[v for v in others if v not in filler_forbid and v not in pair]
            if len(others)<p["n"]-2:continue
            result=place(p,pair,others)
            if all(not any(n in name for n in pair) for j,name in enumerate(result) if j not in p["focus"]):
                return result
        raise ValueError("could not draw a disjoint lexical profile")


def place(p,pair,rest):
    result=[None]*p["n"]
    for idx,name in zip(p["focus"],pair):result[idx]=name
    it=iter(rest)
    return [n if n is not None else next(it) for n in result]


def plan(h,idx,split,rng,supp=False):
    # Within each collision condition both endpoint-degree and prompt styles vary.
    cell=idx if supp else idx//8
    mixed=bool(cell%2)
    edges=3*h+6*mixed
    order=list(range(edges)); signs=[(j+idx)%2 for j in order]
    rng.shuffle(order);rng.shuffle(signs)
    sh=list(SHAPES);rng.shuffle(sh)
    shape=SHAPES[idx%3] if supp else sh[0]
    return {"id":f"h{h}-{split}{'-extra' if supp else ''}-{idx:05d}","split":split,"h":h,"mixed":mixed,
            "profile":"nested" if supp else PROFILES[idx%8],"tag":bool((cell//2)%2),"small_query":bool((cell//4)%2),
            "n":3*(h+1)+6*mixed,"cut":rng.randint(1,h-2),"length":2+idx%3,
            "focus":[0,h if cell%3 else h+1],"reverse_focus":bool((cell//8)%2),
            "shapes":[shape,shape if supp or split=="train" else sh[1]],"order":order,"signs":signs,"names":{}}


def put(p,cohort,pool,rng):
    first=pool.take(rng,p,0,set())
    second=pool.take(rng,p,1,set(first))
    p["names"][cohort]=[first,second]


def paired_synthetic(p,visible,nested,fill,rng,used):
    shape=tuple(p["shapes"][0])
    fam,nov=[],[]
    blocked=set()
    for _ in range(2):
        for _attempt in range(len(nested[shape])):
            x,y,u,v=nested[shape].pop()
            if {x,y}<=visible and not {x,y}&blocked:
                break
            nested[shape].insert(0,[x,y,u,v])
        else: raise ValueError("not enough distinct matched synthetic families")
        blocked.update((x,y))
        if used&{u,v}: raise ValueError("synthetic focal family repeated")
        used.update((u,v))
        a,b=[x,y],[u,v]
        if p["reverse_focus"]:a.reverse();b.reverse()
        fam.append(a);nov.append(b)
    focals=[n for v in fam for n in v]
    novel_focals=[n for v in nov for n in v]
    pop=[(x,y) for x,y in fill[p["length"]] if x in visible and x not in blocked
         and not any(n in x for n in focals) and not any(n in y for n in novel_focals)]
    rng.shuffle(pop)
    seenx=set(blocked); chosen=[]
    for x,y in pop:
        if x not in seenx:
            chosen.append((x,y));seenx.add(x)
            if len(chosen)==2*(p["n"]-2):break
    if len(chosen)!=2*(p["n"]-2):raise ValueError("insufficient matched filler")
    p["names"]["familiar_nested_control"]=[]
    p["names"]["synthetic_nested"]=[]
    for arm in range(2):
        part=chosen[arm*(p["n"]-2):(arm+1)*(p["n"]-2)]
        p["names"]["familiar_nested_control"].append(place(p,fam[arm],[x for x,y in part]))
        p["names"]["synthetic_nested"].append(place(p,nov[arm],[y for x,y in part]))


def compact(path,seq):
    with path.open("xb") as file,gzip.GzipFile(filename="",mode="wb",fileobj=file,compresslevel=6,mtime=0) as f:
        for p in seq:f.write(raw(p))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ("names","synthetic","out"):ap.add_argument("--"+k,type=Path,required=True)
    ap.add_argument("--train-scenes",type=int,default=256)
    ap.add_argument("--eval-scenes",type=int,default=2000)
    ap.add_argument("--extra-scenes",type=int,default=250)
    ap.add_argument("--seed",type=int,default=2026120333)
    a=ap.parse_args()
    if min(a.train_scenes,a.eval_scenes,a.extra_scenes)<1:ap.error("positive scene counts required")
    src=json.loads(a.names.read_bytes()); synthetic=json.loads(a.synthetic.read_bytes())
    pool=Pool(n for n in src["familiar"] if not possible_reserved(n))
    novel=Pool(n for n in src["public_novel"] if not possible_reserved(n))
    nested,fill=defaultdict(list),defaultdict(list)
    for r in synthetic["nested_families"]:nested[len(r[0]),len(r[1])].append(r)
    for x,y in synthetic["fillers"]:fill[len(x)].append((x,y))
    rng=random.Random(a.seed)
    for v in nested.values():rng.shuffle(v)
    a.out.mkdir(parents=True,exist_ok=False)
    files,used={},set()
    for h in range(3,10):
        train=a.out/f"h{h}-train.jsonl"; controls=a.out/f"h{h}-fit.jsonl.gz"; dev=a.out/f"h{h}-open.jsonl.gz"
        rng=random.Random(f"{a.seed}/train/{h}")
        want=set(random.Random(f"{a.seed}/fit/{h}").sample(range(a.train_scenes),min(100,a.train_scenes)))
        fit=[];visible=set();count=0
        with train.open("xb") as f:
            for i in range(a.train_scenes):
                p=plan(h,i,"train",rng);put(p,"training",pool,rng)
                for ns in p["names"]["training"]:visible.update(ns)
                for r in rows(p,"training"):f.write(raw(r));count+=1
                if i in want:fit.append(p)
        compact(controls,fit)
        familiar=Pool(visible)
        def opened():
            r=random.Random(f"{a.seed}/open/{h}")
            for i in range(a.eval_scenes):
                p=plan(h,i,"open",r);put(p,"familiar",familiar,r);put(p,"public_novel",novel,r)
                yield p
            for i in range(a.extra_scenes):
                p=plan(h,i,"open",r,True);paired_synthetic(p,visible,nested,fill,r,used)
                yield p
        compact(dev,opened())
        files[str(h)]={"train":{"file":train.name,"scenes":a.train_scenes,"rows":count,"sha256":sha(train)},
            "fit":{"file":controls.name,"scenes":len(fit),"sha256":sha(controls)},"actual_training_names":len(visible),
            "open":{"file":dev.name,"existing_names_scenes_per_cohort":a.eval_scenes,"extra_synthetic_scenes":a.extra_scenes,
                    "rows_per_cohort_scene":48,"sha256":sha(dev)}}
        print(h,count,a.eval_scenes,a.extra_scenes,flush=True)
    spec={"schema":"opened-depth-course-v1","deployment":False,"seed":a.seed,"depths":files,"name_inventory_sha256":sha(a.names),
          "synthetic_inventory_sha256":sha(a.synthetic),"generator_sha256":sha(Path(__file__)),
          "renderer_sha256":sha(Path(__file__).with_name("depth_course_format.py")),
          "handoff_gates":{"max_updates_per_depth":10000,"minimum_familiar_strict_rate":0.8,"max_familiar_novel_absolute_gap":0.05},
          "fit_budget":"fresh stage via same ordinary GPT checkpoint and prior capabilities replay; 100 preselected train-source controls",
          "supplemental_distinct_synthetic_focus_names":len(used),"model_results":None}
    (a.out/"manifest.json").write_bytes(json.dumps(spec,ensure_ascii=False,indent=2).encode()+b"\n")


if __name__=="__main__":
    main()
