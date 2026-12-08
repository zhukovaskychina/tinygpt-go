"""Training-only small triads and a registered transition to the original K stream."""
from collections import Counter,defaultdict
from itertools import product
import json
import random

import train_anchored_graph as old
import train_k_paired_structures as k

STAGES=("direct","turn","rewire")
PLANS=("triad-only","triad-1000-then-k")
SOURCE_ORDER=(*old.QUOTAS,"triad")
WORLDS=("positive","negative","unknown")
DIRECTIONS=("forward","reverse")
GOLD={"positive":("是","否"),"negative":("否","是"),"unknown":("无法确定","无法确定")}


def load_triads(root):
    source=root/"train.jsonl"
    with source.open("rb") as f:rows=[json.loads(s) for s in f]
    result=defaultdict(list);used=set()
    for item in k.load(root/"train-index.json"):
        name,stage,first=item["scene"],item["stage"],item["first_row_0based"]
        k.check(name.startswith("triad-train-") and stage in STAGES and item["rows"]==12,"non-training or incomplete triad")
        idxs=list(range(first,first+12));r0=[rows[i] for i in idxs]
        k.check(not used.intersection(idxs),"two small triads share training indices")
        used.update(idxs)
        expected=list(product(k.REPS,WORLDS,DIRECTIONS))
        for r,(rep,world,cell) in zip(r0,expected,strict=True):
            k.check(r["scene"]==name and r["stage"]==stage and r["cohort"]=="train_source" and
                    (r["representation"],r["world"],r["cell"])==(rep,world,cell) and r["answer"]==GOLD[world][DIRECTIONS.index(cell)]
                    and r["messages"]==[{"role":"user","content":r["question"]},{"role":"assistant","content":"答案："+r["answer"]+"。"}],
                    "small training row disagrees with its registered scene/target")
        result[stage].append({"scene":name,"stage":stage,"representations":{"base":idxs[:6],"augmented":idxs[6:]}})
    k.check(used==set(range(len(rows))) and {z:len(v) for z,v in result.items()}==dict.fromkeys(STAGES,120),"wrong small training population")
    return result


def source_at(step,plan):
    k.check(plan in PLANS and step>=1,"unknown graph plan or step")
    return "graph" if plan==PLANS[1] and step>1000 else "triad"


class Stream:
    def __init__(self,triads,k_graph,seed,plan):
        self.triads=triads;self.plan=plan;self.original=k.Stream(k_graph,seed)
        self.random={stage:random.Random(f"{seed}/small-S-K/{stage}") for stage in STAGES}
        self.bags={stage:[] for stage in STAGES}

    def draw(self,step):
        source=source_at(step,self.plan)
        if source=="graph":return source,self.original.draw()
        pair=[]
        for stage in ("direct","turn" if step%2 else "rewire"):
            bag=self.bags[stage]
            if not bag:
                bag.extend(self.triads[stage]);self.random[stage].shuffle(bag)
            pair.append(bag.pop())
        return source,pair


def draw(step,sources,eligible,chat,tool,rng,extra,stream):
    original,bonus=old.s.sample(step,sources,sources["replay"],sources["supplement"],eligible,chat,tool,rng,extra)
    source,scenes=stream.draw(step)
    picks=original+[(source,i,None) for sc in scenes for rep in k.REPS for i in sc["representations"][rep]]
    k.check(len(picks)==144 and Counter(x[0] for x in picks)=={**old.s.QUOTAS,**old.s.OLD,source:24},"wrong combined source quotas")
    return picks,scenes,bonus


class DrawHashes(old.DrawHashes):
    def __init__(self):
        super().__init__();self.source_ids={n:i for i,n in enumerate(SOURCE_ORDER)}


def setup_graphs(a,sources,original,enc,eos):
    graphs={"graph":k.load_graph(a.graph),"triad":load_triads(a.triad)}
    targets={}
    for name,by_kind in graphs.items():
        groups=[{"rows":sc["representations"][rep]} for items in by_kind.values() for sc in items for rep in k.REPS]
        targets[name]=original.positions(sources[name],groups,enc,eos)
    return Stream(graphs["triad"],graphs["graph"],a.seed,a.graph_plan),targets
