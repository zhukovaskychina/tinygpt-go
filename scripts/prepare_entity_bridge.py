"""Generate jointly supervised, counterfactual entity binding from one fact to short paths."""
import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REAL=ROOT/"data/reasoning-diagnostics/name-pool-scaling-v2/real-name-source.jsonl"
VOCAB=ROOT/"data/vocab/unified-v1/vocabulary.txt"
STAGES=("one","two","distractor","broken")
VIEWS=("base","rewrite","rename","counter")
EASY="山水田木石云风雨日月星光金玉竹松梅兰菊荷莲雪泉江河海湖林柳桃梨柏枫杨桂桐沙青白红蓝绿黄紫田春夏秋冬晨明亮平安东南西北中左右向田果花草牛羊马虎鹿兔鹤燕鹰龙凤舟帆桥"
ORD="一二三四五六七八"
POLICY="只按题中的比较回答，不能确定就答无法确定。"
SHAPE={
    "one":([(0,1)],[(1,0)],3),
    "two":([(0,1),(1,2)],[(0,1),(2,1)],4),
    "distractor":([(0,1),(1,2),(3,4)],[(0,1),(2,1),(3,4)],5),
    "broken":([(0,1),(1,2),(3,4),(4,5)],[(0,1),(1,5),(3,4),(4,2)],6),
}


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def name_pools():
    vocab=set(VOCAB.read_text(encoding="utf8"))
    real=sorted({r["name"] for l in REAL.open(encoding="utf8") if (r:=json.loads(l))
                 and 2<=len(r["name"])<=4 and set(r["name"])<=vocab and "比" not in r["name"]})
    easy=sorted(set(EASY)&vocab)
    result={}
    for kind,names in (("simple",easy),("attested",real)):
        random.Random("entity-bridge/names/"+kind).shuffle(names)
        split=len(names)//4
        result[kind]={"train":names[split:],"dev_rename":names[:split]}
    return result,vocab


def names_for(pools,n,kind,source,rng,avoid,locked):
    population=[v for v in pools[kind][source] if v not in avoid]
    for _ in range(5000):
        names=rng.sample(population,n)
        key=tuple(sorted(names))
        if key not in locked:
            locked.add(key)
            return names
    raise ValueError("unique roster population exhausted, enlarge the name pool")


def scene(stage,split,idx,pools,rng,locked):
    base,changed,n=SHAPE[stage]
    sham=None
    rewire_class="none"
    if stage=="broken":
        # Swap both internal nodes. This rewires all four core edges while
        # preserving A→C, opposite to the counterfactual tail swap.
        sham=[(0,4),(4,2),(3,1),(1,5)]
        rewire_class="mixed_endpoints" if (idx//2)%2 else "terminal_endpoints"
        if rewire_class=="mixed_endpoints":
            ends=[(6,0),(2,7),(8,3),(5,9)]
            base,changed,sham=(e+ends for e in (base,changed,sham))
            n=10
    kind=("simple","attested")[idx%2]
    orig=names_for(pools,n,kind,"train",rng,(),locked)
    fresh=names_for(pools,n,kind,"train" if split=="train" else "dev_rename",rng,orig,locked)
    order=list(range(len(base)))
    roster=list(range(n))
    rng.shuffle(order)
    rng.shuffle(roster)
    forms=[rng.randrange(2) for _ in base]
    style=rng.randrange(2)
    tag=bool(rng.randrange(2))
    query_small=bool(rng.randrange(2))
    anchor_reverse=bool(rng.randrange(2))
    # Track a physically named edge in all views, even if its ordinal changes.
    cross=1 if stage=="two" or rng.randrange(2) else 2
    scene_id=f"{split}-{stage}-{idx:05d}"
    for v in (*VIEWS,"sham") if sham else VIEWS:
        ids=fresh if v=="rename" else orig
        edges=changed if v=="counter" else sham if v=="sham" else base
        printed=order[::-1] if v=="rewrite" else order
        body=POLICY+"名单："+"、".join(ids[i] for i in roster)+"。"
        mentions=[]
        fact_spans=[]
        for i in printed:
            a,b=edges[i]
            swap=bool(forms[i])^(v=="rewrite")
            left,right=(b,a) if swap else (a,b)
            start=len(body)
            end=start+len(ids[left])
            fact_spans.extend(((start,end),(end+1,end+1+len(ids[right]))))
            body+=f"{ids[left]}比{ids[right]}{'小' if swap else '大'}。"
            mentions.append((left,right))
        group=scene_id+"/"+v
        def row(facet,q,ans,label=False):
            prefix=("【推理】" if label else "【抽取】") if tag else ""
            prompt=prefix+body+q
            answer=ans if isinstance(ans,str) else ids[ans]
            evidence=[[len(prefix)+a,len(prefix)+b] for a,b in fact_spans]
            if facet.startswith("copy_"):
                start=len(prefix)+len(body)+len(("请照抄名字：","请原样写出")[style])
                evidence.append([start,start+len(answer)])
            gold=[] if label or answer=="无法确定" else [[a,b] for a,b in evidence if prompt[a:b]==answer]
            if not (label or answer=="无法确定" or gold):
                raise ValueError("missing complete gold name in evidence")
            if facet.startswith("probe_") or facet.startswith("twohop_"):
                contrast=(scene_id+"/base-counter/"+facet if v in ("base","counter")
                          else group+"/"+facet.split("_")[0])
            else:
                families={"subject":"role","object":"role","copy_a":"copy","copy_b":"copy",
                          "direct_up":"direct","direct_down":"direct","middle":"middle","local_partner":"middle",
                          "yes":"triad","no":"triad","unknown":"triad"}
                contrast=group+"/"+families[facet]
            return {"id":group+"/"+facet,"group":group,"counterfactual_group":contrast,"scene":scene_id,
                    "split":split,"task":"entity-bridge","stage":stage,"view":v,"facet":facet,
                    "name_style":kind,"tagged":tag,"rewire_class":rewire_class,"question":prompt,"answer":answer,
                    "evidence_name_spans":evidence,"gold_name_spans":gold,
                    "messages":[{"role":"user","content":prompt},{"role":"assistant","content":f"答案：{answer}。"}]}
        at=printed.index(0)
        a,b=mentions[at]
        ord_=ORD[at]
        for suffix,name in (("a",a),("b",b)):
            q=(f"请照抄名字：{ids[name]}。",f"请原样写出{ids[name]}这个名字。")[style]
            yield row("copy_"+suffix,q,name)
        for role,where,semantic in (("subject","左",a),("object","右",b)):
            loc="前" if where=="左" else "后"
            q=(f"第{ord_}条比较的{where}边是谁？",f"第{ord_}条比较里，比字{loc}面是谁？")[style]
            yield row(role,q,semantic)

        def destinations(start,up,steps):
            reach={start}
            for _ in range(steps):
                reach={target for hi,lo in edges for origin,target in [(lo,hi) if up else (hi,lo)] if origin in reach}
            return reach
        hi,lo=edges[0]
        for up,anchor in ((True,lo),(False,hi)):
            word="大" if up else "小"
            peers=destinations(anchor,up,1)
            q=(f"谁直接比{ids[anchor]}{word}？",f"直接比{ids[anchor]}{word}的对象是谁？")[style]
            yield row("direct_"+("up" if up else "down"),q,next(iter(peers)) if len(peers)==1 else "无法确定")
        if stage!="one":
            j=printed.index(cross)
            mid=set(mentions[at])&set(mentions[j])
            q=(f"第{ord_}条和第{ORD[j]}条比较共同提到谁？",f"哪一个名字同时出现在第{ord_}条和第{ORD[j]}条比较中？")[style]
            yield row("middle",q,next(iter(mid)) if len(mid)==1 else "无法确定")
            partner,anchor=(b,a) if b not in mid else (a,b)
            q=(f"只看第{ord_}条，与{ids[anchor]}比较的是谁？",f"在第{ord_}条中，{ids[anchor]}与谁比较？")[style]
            yield row("local_partner",q,partner)
            for up,anchor in ((True,2),(False,0)):
                word="大" if up else "小"
                peers=destinations(anchor,up,2)
                q=(f"从{ids[anchor]}出发，连续两次找直接比它{word}的对象，最后是谁？",
                   f"先找直接比{ids[anchor]}{word}的对象，再找直接比那个对象{word}的对象，最后得到谁？")[style]
                yield row("twohop_"+("up" if up else "down"),q,next(iter(peers)) if len(peers)==1 else "无法确定")
        def ask(x,y,small,probe=False):
            word="小" if small else "大"
            return (f"由这些比较可知，{ids[x]}比{ids[y]}{word}吗？" if probe else
                    (f"{ids[x]}比{ids[y]}{word}吗？",f"根据上面的事实，{ids[x]}比{ids[y]}{word}吗？")[style])
        def truth(x,y,small):
            def reachable(a,b):
                return any(b in destinations(a,False,d) for d in range(1,n))
            if small: x,y=y,x
            return "是" if reachable(x,y) else "否" if reachable(y,x) else "无法确定"
        far=1 if stage=="one" else 2
        x,y=(far,0) if anchor_reverse else (0,far)
        for facet,l,r in (("probe_forward",x,y),("probe_reverse",y,x)):
            yield row(facet,ask(l,r,query_small,True),truth(l,r,query_small),True)
        # All three labels appear with exactly the same literal evidence, template,
        # name count, fact count and polarity. Use both mentioned endpoints when possible.
        present={n for edge in edges for n in edge}
        possible=defaultdict(list)
        for i in range(n):
            for j in range(n):
                if i!=j:
                    possible[truth(i,j,query_small)].append((i,j))
        rng_local=random.Random(f"{scene_id}/"+("counter" if v=="counter" else "base"))
        positives=possible["是"]
        longest=[(i,j) for i,j in positives if j in destinations(i,query_small,2)]
        yq=rng_local.choice(longest or positives)
        unknown=possible["无法确定"]
        present_unknown=[p for p in unknown if set(p)<=present]
        uq=rng_local.choice(present_unknown or unknown)
        for facet,(i,j),answer in (("yes",yq,"是"),("no",yq[::-1],"否"),("unknown",uq,"无法确定")):
            yield row(facet,ask(i,j,query_small),answer,True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--train-scenes",type=int,default=512)
    p.add_argument("--control-scenes",type=int,default=100)
    p.add_argument("--seed",type=int,default=2026120227)
    a=p.parse_args()
    if not 0<a.control_scenes<=a.train_scenes:
        p.error("require 0 < control scenes <= training scenes")
    a.out.mkdir(parents=True,exist_ok=False)
    pools,vocab=name_pools()
    locked=set()
    stages={}
    for stage in STAGES:
        for split,count in (("train",a.train_scenes),("dev",a.control_scenes)):
            rng=random.Random(f"{a.seed}/{stage}/{split}")
            select=set(random.Random(f"{a.seed}/{stage}/fit").sample(range(count),a.control_scenes)) if split=="train" else set()
            target=a.out/f"{split}-{stage}.jsonl"
            fit=a.out/f"fit-{stage}.jsonl"
            stats=Counter()
            selections=[]
            degree=[]
            with target.open("xb") as out:
                for idx in range(count):
                    rows=list(scene(stage,split,idx,pools,rng,locked))
                    for row in rows:
                        chars=set(row["question"]+row["messages"][1]["content"])
                        if chars-vocab:
                            raise ValueError(f"out of vocab: {chars-vocab}")
                        raw=(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n").encode()
                        out.write(raw)
                        if idx in select:
                            selections.append(raw)
                        if (stage=="broken" and (idx in select or split=="dev") and row["view"] in ("base","counter","sham")
                            and row["facet"] in ("probe_forward","probe_reverse")):
                            degree.append(raw)
                        stats[row["facet"]]+=1
            stages[target.name]={"rows":sum(stats.values()),"scenes":count,"sha256":sha(target),"facets":dict(stats)}
            if split=="train":
                with fit.open("xb") as out:
                    out.writelines(selections)
                stages[fit.name]={"rows":len(selections),"scenes":a.control_scenes,"sha256":sha(fit)}
            if degree:
                f=a.out/f"degree-control-{'fit' if split=='train' else 'dev'}.jsonl"
                with f.open("xb") as out:
                    out.writelines(degree)
                stages[f.name]={"rows":len(degree),"scenes":a.control_scenes,"sha256":sha(f)}
            print(target.name,sum(stats.values()),flush=True)
    info={"schema":"entity-bridge-v2","deployment":False,"seed":a.seed,"train_scenes_per_stage":a.train_scenes,
          "controls_per_stage":a.control_scenes,"stages":list(STAGES),"files":stages,"names":pools,
          "fit_status":"original training-file rows; selection independent of gradient draws",
          "dev_status":"opened new roster; rename names reserved from this curriculum only",
          "source_sha256":{p.name:sha(p) for p in (REAL,VOCAB,Path(__file__))}}
    (a.out/"manifest.json").write_text(json.dumps(info,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
