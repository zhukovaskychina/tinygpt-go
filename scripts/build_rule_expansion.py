"""Build new, immutable, offline-only mathematics and relation inventories.

No model execution or training. Content count is not model capability evidence.
"""
import argparse
import collections
from datetime import datetime
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import random

from validate_rule_expansion import validate_row


FAMILIES = ("integer-add", "integer-sub", "integer-mul", "integer-div", "remainder",
            "decimal-add", "decimal-sub", "fraction-add", "fraction-sub", "integer-compare",
            "fraction-compare", "two-step-add-sub", "two-step-mul-add", "two-step-sub-mul",
            "word-add", "word-sub", "word-mul", "word-div")
TEMPLATES = ("请计算：{}。", "求出{}的值。", "算式{}等于多少？", "下面算式的结果是多少：{}？",
             "完成计算{}。", "请把{}算出来。", "用准确的数回答：{}=？", "{}的计算结果是什么？")
HEADERS = ("已知：", "有这些大小关系：", "只根据下面的事实判断：", "请阅读这些比较事实：",
           "下面给出几条信息：", "考虑以下条件：", "从给出的关系出发：", "只使用本题提供的条件：")
WORDS = {
    "word-add": ("盒里原有{a}支铅笔，又放入{b}支。桌上另有{z}块橡皮，橡皮不放入盒里。现在盒里有几支铅笔？",
                 "书架原有{a}本书，新添{b}本。旁边有{z}张桌子。书架现在共有多少本书？",
                 "仓库先存{a}箱牛奶，后来运来{b}箱。门口有{z}辆自行车。仓库现有多少箱牛奶？"),
    "word-sub": ("盒里有{a}支铅笔，取走{b}支。桌上另有{z}块橡皮。盒里还剩几支铅笔？",
                 "书架有{a}本书，借出{b}本。教室里有{z}把椅子。书架还剩多少本书？",
                 "仓库有{a}箱牛奶，运走{b}箱。另有{z}只空袋。仓库还存多少箱牛奶？"),
    "word-mul": ("每盒装{a}支铅笔，共有{b}盒。旁边另放{z}块橡皮。这些盒里一共有几支铅笔？",
                 "每排摆{a}盆花，共摆{b}排。花架边有{z}张椅子。花盆总数是多少？",
                 "每袋放{a}颗糖，共有{b}袋。桌面还有{z}本书。袋子中共有多少颗糖？"),
    "word-div": ("把{a}支铅笔平均分给{b}人，正好分完。旁边有{z}块橡皮。每人分到几支铅笔？",
                 "{a}盆花平均放在{b}个架子上，正好放完。另有{z}把椅子。每个架子放几盆花？",
                 "{a}颗糖平均装入{b}个袋子，正好装完。另有{z}本书。每袋装多少颗糖？")}


def number(f):
    f = Fraction(f)
    if f.denominator == 1: return str(f.numerator)
    return f"{f.numerator}/{f.denominator}"


def decimal(n):
    return f"{n//100}.{n%100:02d}"


def arithmetic_key(expr):
    # Builder-side key intentionally independent from validator AST parsing.
    return hashlib.sha256(expr.encode()).hexdigest()


def choose_number(rng, max_digits=4):
    if rng.randrange(8) == 0:
        return rng.choice((0, 1, 9, 10, 11, 19, 20, 90, 99, 100, 101, 109, 199, 900, 999, 1000, 1001, 9999)) % (10**max_digits)
    digits = rng.randint(2, max_digits)
    return rng.randrange(10**(digits-1), 10**digits)


def make_math(rng, family, split, index):
    a, b = choose_number(rng), choose_number(rng)
    c = rng.randint(0,9999)
    z = rng.randint(2,9999)
    trace = (index//len(FAMILIES)) % 4 == 0 and family not in ("remainder", "integer-compare", "fraction-compare")
    template = rng.randrange(6) if split == "train" else rng.randrange(6,8) if split == "opened-dev" else rng.randrange(8)
    steps=[]
    if family in ("integer-add", "word-add"):
        expr=f"{a}+{b}"; value=a+b
    elif family in ("integer-sub", "word-sub"):
        a,b=sorted((a,b),reverse=True); expr=f"{a}-{b}"; value=a-b
    elif family in ("integer-mul", "word-mul"):
        a,b=choose_number(rng,3),choose_number(rng,3); expr=f"{a}×{b}"; value=a*b
    elif family in ("integer-div", "word-div"):
        b=rng.randint(1,999); q=rng.randint(0,999); a=b*q; expr=f"{a}÷{b}"; value=q
    elif family == "remainder":
        b=rng.randint(2,199); q=rng.randint(0,999); r=rng.randrange(b); a=q*b+r
        prompt=(f"把{a}个球平均装进{b}个袋子，每袋装几个，还剩几个？" if (index//len(FAMILIES))%2==0 else
                f"{a}本书按每{b}本一包来分，可以装满几包，还余几本？")+"只给商和余数，格式为商q，余数r。"
        return prompt,f"商{q}，余数{r}",f"remainder:{a}:{b}",False,template
    elif family.startswith("decimal-"):
        a,b=rng.randrange(100000),rng.randrange(100000)
        if family=="decimal-sub": a,b=sorted((a,b),reverse=True)
        op="+" if family=="decimal-add" else "-"
        expr=f"{decimal(a)}{op}{decimal(b)}"; value=Fraction(a+b if op=="+" else a-b,100)
    elif family.startswith("fraction-") and family!="fraction-compare":
        a=Fraction(rng.randint(0,199),rng.randint(2,99)); b=Fraction(rng.randint(0,199),rng.randint(2,99))
        if family=="fraction-sub": a,b=sorted((a,b),reverse=True)
        op="+" if family=="fraction-add" else "-"
        expr=f"{number(a)}{op}{number(b)}"; value=a+b if op=="+" else a-b
    elif family.endswith("compare"):
        relation=(index//len(FAMILIES))%3
        if family=="integer-compare":
            a=rng.randrange(100000); b=a if relation==2 else a+rng.randint(1,9999)
        else:
            a=Fraction(rng.randrange(10000),rng.randint(2,199)); b=a if relation==2 else a+Fraction(rng.randint(1,999),rng.randint(2,199))
        if relation==0: a,b=b,a
        value="大于" if a>b else "小于" if a<b else "等于"
        prompt=(f"比较{number(a)}和{number(b)}，前者是大于、小于还是等于后者？只回答关系。" if (index//len(FAMILIES))%2==0 else
                f"{number(a)}与{number(b)}相比是什么关系？请回答大于、小于或等于。")
        return prompt,value,f"compare:{number(a)}:{number(b)}",False,template
    elif family == "two-step-add-sub":
        c=rng.randrange(a+b+1); mid=a+b; expr=f"({a}+{b})-{c}"; value=mid-c
        steps=[f"{a}+{b}={mid}",f"{mid}-{c}={value}"]
    elif family == "two-step-mul-add":
        a,b=choose_number(rng,3),choose_number(rng,3); mid=a*b; expr=f"({a}×{b})+{c}"; value=mid+c
        steps=[f"{a}×{b}={mid}",f"{mid}+{c}={value}"]
    elif family == "two-step-sub-mul":
        a,b=sorted((a,b),reverse=True); c=rng.randrange(100); mid=a-b; expr=f"({a}-{b})×{c}"; value=mid*c
        steps=[f"{a}-{b}={mid}",f"{mid}×{c}={value}"]
    else: raise ValueError(family)
    final=number(value)
    if family.startswith("decimal-"):
        # Exact, finite decimal output without float conversion.
        cents=int(Fraction(value)*100); final=decimal(cents).rstrip("0").rstrip(".")
    if family.startswith("word-"):
        template=(index//len(FAMILIES))%3
        prompt=WORDS[family][template].format(a=a,b=b,z=z)
    else:
        prompt=f"题纸编号{z}，这个编号不参与计算。"+TEMPLATES[template].format(expr)
    prompt += "请列出每一步算式，最后写答案。" if trace else "只给结果。"
    if trace:
        if not steps: steps=[f"{expr}={final}"]
        output="；".join(steps)+"；答案："+final
    else: output=final
    # Independent validator returns the normalized semantic key below.
    return prompt,output,arithmetic_key(expr),trace,template


def row(prompt, output, cap, category, scene, split, index, metadata):
    return {"id":f"rule-expansion-v1:{cap}:{split}:{index:07d}","capability":cap,
            "subject":"mathematics" if cap=="math" else "reasoning","category":category,
            "scene_id":scene,"split":split,"answer":output.split("答案：")[-1],
            "messages":[{"role":"user","content":prompt},{"role":"assistant","content":output}],
            "metadata":{"source":"original-programmatic-exact-v1",**metadata}}


def name_pool(split):
    chars="明华安平文青志乐宇浩嘉晨佳思宁瑞欣林秋月星云山海松竹兰梅雪风川河"
    surname={"train":"林","opened-dev":"苏","sealed":"周"}[split]
    return [surname+a+b for a in chars[:16] for b in chars[16:]]


def make_reasoning(rng, split, scene_index):
    n=2+(scene_index%6)//2
    kind=(scene_index//6)%4
    two_index=(scene_index//6)*2+scene_index%6
    if n==2:
        two_kind=two_index%4
        if two_kind<2: abstract=[(0,1),(1,2)]; shape="path"
        elif two_kind==2: abstract=[(0,1),(0,2)]; shape="branch"
        else: abstract=[(0,1),(2,3)]; shape="disconnected"
    elif kind==0:
        abstract=[(0,1),(1,2),(3,2)]+([(3,4)] if n==4 else []); shape="path"
    elif kind==1:
        abstract=[(i,i+1) for i in range(n-1)]+[(n,n+1)]; shape="disconnected"
    elif kind==2:
        abstract=[(0,1),(1,2)]+([(0,3)] if n==3 else [(0,3),(3,4)]); shape="branch"
    elif n==4: abstract=[(0,1),(0,2),(1,3),(2,3)]; shape="diamond"
    else: abstract=[(0,1),(1,2),(0,3)]; shape="branch"
    size=max(max(x,y) for x,y in abstract)+1
    names=rng.sample(name_pool(split),size+1)
    adjacency=collections.defaultdict(list)
    for a,b in abstract: adjacency[a].append(b)
    paths={}
    for start in range(size):
        queue=collections.deque([(start,[start])])
        while queue:
            a,p=queue.popleft()
            for b in adjacency[a]:
                if (start,b) not in paths: paths[start,b]=p+[b]; queue.append((b,p+[b]))
    known=[(a,b,p) for (a,b),p in paths.items() if len(p)>=3]
    if not known: known=[(a,b,p) for (a,b),p in paths.items()]
    a,b,path=rng.choice(known)
    unknown=[(x,y) for x in range(size) for y in range(size) if x!=y and (x,y) not in paths and (y,x) not in paths]
    if not unknown: unknown=[(rng.randrange(size),size)]
    u,v=rng.choice(unknown)
    if rng.randrange(2): u,v=v,u
    edges=[(names[x],names[y]) for x,y in abstract]
    rng.shuffle(edges)
    if n==2 and two_kind>=2:
        # Exact first/last balance for the intrinsic one-hop cells. Combining
        # these equally with 2-hop chains keeps both baselines at 50%, with
        # no answer class missing from any scene or topology.
        edge_index=(two_index//4)%2
        if two_kind==3: edge_index=1-edge_index
        first,last=edges[edge_index]
        a,b=names.index(first),names.index(last); path=[a,b]
    # Inverse count varies independently from labels, same facts for all3.
    inverse=rng.randrange(n+1)
    inv_indices=set(rng.sample(range(n),inverse))
    clauses=[f"{y}比{x}小" if i in inv_indices else f"{x}比{y}大" for i,(x,y) in enumerate(edges)]
    mode="proof" if (scene_index//12)%4==0 else "direct"
    template=rng.randrange(6) if split=="train" else rng.randrange(6,8) if split=="opened-dev" else rng.randrange(8)
    header=HEADERS[template]; qword=("问题：","请问：","判断：")[(scene_index//3)%3]
    suffix="请给出一条依据，最后写答案。" if mode=="proof" else "只回答是、否或无法确定。"
    scene="reasoning:"+hashlib.sha256(json.dumps(sorted(edges),ensure_ascii=False).encode()).hexdigest()
    result=[]
    for x,y,label in ((a,b,"是"),(b,a,"否"),(u,v,"无法确定")):
        prompt=header+"；".join(clauses)+"。"+qword+f"{names[x]}比{names[y]}大吗？"+suffix
        if mode=="direct": output=label
        elif label=="无法确定": output="证据不足；答案：无法确定"
        else: output="依据："+">".join(names[i] for i in path)+"；答案："+label
        result.append((prompt,output,scene,{"template_id":f"relation-{template}-{qword}","format":mode,
                       "graph_family":shape,"fact_count":n,"inverse_count":inverse,"split_axis":
                       "new-entity-pool-and-graphs" if split=="sealed" else "new-wording-and-graphs" if split=="opened-dev" else "training"}))
    return result


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1048576),b""): h.update(b)
    return h.hexdigest()


def build(out, math_train=400000, reasoning_train=400002, evaluation=6000, seed=20261203):
    if out.exists(): raise FileExistsError(f"refusing to overwrite {out}")
    out.mkdir(parents=True)
    rng=random.Random(seed); manifest={"schema_version":1,"created_at":datetime.now().astimezone().isoformat(),
        "seed":seed,"deployment":False,"training_ready":False,"training_executed":False,
        "planned_epochs":"1–2; inventory only, final balanced mixture/exposure not frozen",
        "split_policy":{"math":"normalized arithmetic fact SHA256 modulo 100: train<90, opened-dev90..94,sealed95..99; equivalent direct/trace/word facts stay together",
                         "reasoning":"scene-disjoint and surname-disjoint entity pools; all labels from each graph stay together",
                         "opened-dev":"opened for data validation; new numerical facts plus held-out wording",
                         "sealed":"programmatically validated, no model results opened; new facts/entity pool, not an uninspected content archive"},
        "limitations":["Original controlled grammar, not unrestricted elementary reasoning.",
                       "Two-fact cells mix two-hop paths, one-hop branches and disconnected edges at exact 50/25/25 proportions; some baselines reach 50% and cannot support a stronger claim.",
                       "The three-way scene group is one known query, its reversal and one disconnected query, not every possible query.",
                       "No model fit/generalization/strict-stop/answer-CE or six-capability matrix run.",
                       "Final training composition and persona-inclusive tokenizer length gate are coordinator responsibilities."],"files":{}}
    for cap in ("math","reasoning"):
        for split in ("train","opened-dev","sealed"):
            target=(math_train if cap=="math" else reasoning_train) if split=="train" else evaluation
            if cap=="reasoning": target=(target//3)*3
            path=out/f"{cap}.{split}.jsonl"
            count=chars=attempts=0; categories=collections.Counter(); modes=collections.Counter(); seen=set()
            # Semantic keys have to be global across all math splits.
            if cap=="math" and split=="train": math_facts=set()
            with path.open("x",encoding="utf-8",newline="\n") as f:
                while count<target:
                    attempts+=1
                    if cap=="math":
                        family=FAMILIES[count%len(FAMILIES)]
                        prompt,output,key,trace,template=make_math(rng,family,split,count)
                        item=row(prompt,output,cap,family,"pending",split,count,
                                 {"template_id":f"{family}-{template}","format":"trace" if trace else "direct",
                                  "split_axis":"new-numeric-fact-and-wording" if split=="opened-dev" else "new-numeric-fact" if split=="sealed" else "training"})
                        derived=validate_row(item); key=derived["fact"]
                        bucket=int(hashlib.sha256(key.encode()).hexdigest()[:8],16)%100
                        allowed=bucket<90 if split=="train" else 90<=bucket<95 if split=="opened-dev" else bucket>=95
                        if not allowed or key in math_facts: continue
                        math_facts.add(key)
                        item["scene_id"]="math:"+hashlib.sha256(key.encode()).hexdigest()
                        items=[item]
                    else:
                        made=make_reasoning(rng,split,count//3)
                        key=made[0][2]
                        if key in seen: continue
                        seen.add(key)
                        items=[row(p,o,cap,"size-"+md["graph_family"],scene,split,count+i,md) for i,(p,o,scene,md) in enumerate(made)]
                        for item in items: validate_row(item)
                    for item in items:
                        f.write(json.dumps(item,ensure_ascii=False,separators=(",",":"))+"\n")
                        count+=1; chars+=sum(len(m["content"]) for m in item["messages"])
                        categories[item["category"]]+=1; modes[item["metadata"]["format"]]+=1
                    if count%50001==0 or count%50000==0: print(f"built={path.name} rows={count} content_chars={chars}",flush=True)
            manifest["files"][path.name]={"rows":count,"content_characters":chars,"categories":dict(categories),"modes":dict(modes),"sha256":sha(path),"attempts":attempts}
            print(f"finished={path.name} rows={count} content_chars={chars}",flush=True)
    manifest["total_content_characters"]=sum(f["content_characters"] for f in manifest["files"].values())
    manifest["source_files"]={p:sha(Path(__file__).parent/p) for p in ("build_rule_expansion.py","validate_rule_expansion.py","test_rule_expansion.py")}
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return manifest


if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--out",type=Path,required=True); p.add_argument("--math-train",type=int,default=400000)
    p.add_argument("--reasoning-train",type=int,default=400002); p.add_argument("--evaluation",type=int,default=6000); p.add_argument("--seed",type=int,default=20261203)
    a=p.parse_args(); build(a.out,a.math_train,a.reasoning_train,a.evaluation,a.seed)
