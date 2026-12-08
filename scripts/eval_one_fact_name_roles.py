"""Score unconstrained greedy name generation on fully crossed single-fact questions."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import re
import sys

from eval_binding_multihop import fraction,measure_chunk,sha


SPLITS=("train","dev-known","dev-novel")
FACETS=("copy_left","copy_right","left","right","larger","smaller")
ORDERS=("ab","ba")
COMPS=("大","小")
SUFFIX={"谁较大？":"larger","谁较小？":"smaller","比字左边的名字是谁？":"left","比字右边的名字是谁？":"right"}


def audit_pair(items, user_prompt_tag="【抽取】"):
    if len(items)!=24:raise ValueError("incomplete pair")
    pair=tuple(items[0]["pair"]);cells={}
    if len(pair)!=2 or len(set(pair))!=2 or any(len(n)<2 for n in pair):raise ValueError("invalid names")
    for r in items:
        if (tuple(r["pair"])!=pair or r["group"]!=items[0]["group"] or r["profile"]!=items[0]["profile"] or
                r["split"]!=items[0]["split"]):raise ValueError("mixed scene")
        q=r["question"];m=re.fullmatch(re.escape(user_prompt_tag)+r"([^比。【】]+)比([^比。【】]+)([大小])。(.+)",q)
        if not m:raise ValueError("expected exactly one fact")
        left,right,comp,question=m.groups()
        if {left,right}!=set(pair):raise ValueError("rendered entities differ from the scene")
        larger,smaller=(left,right) if comp=="大" else (right,left)
        if question in SUFFIX:
            slot=SUFFIX[question];ans={"left":left,"right":right,"larger":larger,"smaller":smaller}[slot]
        else:
            echo=re.fullmatch(r"请照抄这个名字：([^。]+)。",question)
            if not echo or echo[1] not in (left,right):raise ValueError("invalid echo anchor")
            ans=echo[1];slot="copy_left" if ans==left else "copy_right"
        order="ab" if left==pair[0] else "ba"
        key=(order,comp,slot)
        if (key in cells or key!=(r["view"],r["comparator"],r["slot"]) or ans!=r["answer"] or
                r["messages"]!=[{"role":"user","content":q},{"role":"assistant","content":"答案："+ans+"。"}]):
            raise ValueError("printed fact oracle disagrees")
        cells[key]=r
    if Counter(r["answer"] for r in items)!=dict.fromkeys(pair,12):raise ValueError("unbalanced entity answers")
    return cells


def load(pack,split,limit):
    manifest=json.loads((pack/"manifest.json").read_bytes());p=pack/(split+".jsonl")
    if sha(p)!=manifest["files"][p.name]["sha256"]:raise ValueError("changed course file")
    scenes=defaultdict(list);ids=set()
    for r in map(json.loads,p.read_bytes().splitlines()):
        if r["split"]!=split or r["id"] in ids:raise ValueError("invalid split or duplicate ID")
        scenes[r["group"]].append(r);ids.add(r["id"])
    if len(scenes)!=manifest["files"][p.name]["pairs"]:raise ValueError("missing pairs")
    rows=[]
    for i,group in enumerate(scenes.values()):
        audit_pair(group,manifest.get("user_prompt_tag","【抽取】"))
        if not limit or i<limit:rows.extend(group)
    return rows


def report(rows):
    by=defaultdict(list);grouped=defaultdict(dict);complete=defaultdict(list);joint=defaultdict(list)
    for r in rows:
        for key in ("all",r["slot"],"profile/"+r["style"],r["style"]+"/"+r["slot"],r["slot"]+"/"+r["comparator"]):
            by[key].append(r)
        grouped[r["group"]][r["view"],r["comparator"],r["slot"]]=r
    for data in grouped.values():
        if len(data)!=24:raise ValueError("incomplete predictions")
        profile=next(iter(data.values()))["style"]
        def add(name,entries):
            flag=all(r["correct"] for r in entries)
            complete[name].append(flag);complete[f"{profile}/{name}"].append(flag)
        add("all24",data.values())
        for group,facets in (("role-all8",("larger","smaller")),("position-all8",("left","right")),
                             ("copy-all8",("copy_left","copy_right"))):
            add(group,[r for (o,c,s),r in data.items() if s in facets])
        for slot in ("larger","smaller"):
            both_orders=[data[o,c,slot] for o in ORDERS for c in COMPS]
            add(slot+"-all4",both_orders)
            add("single-char-flip-both-orders/"+slot,both_orders)
            for order in ORDERS:
                a,b=data[order,"大",slot],data[order,"小",slot]
                if a["answer"]==b["answer"]:raise ValueError("unchanged single-character flip")
                joint["one-word-flip/"+slot].append((a,b))
            for c,d in (("大","小"),("小","大")):
                a,b=data["ab",c,slot],data["ba",d,slot]
                if a["answer"]!=b["answer"]:raise ValueError("non-equivalent comparator/order reversal")
                joint["equivalent-rewording/"+slot].append((a,b))
        for o in ORDERS:
            add("single-char-flip-both-queries/"+o,[data[o,c,s] for c in COMPS for s in ("larger","smaller")])
            for c in COMPS:joint["same-fact-both-roles"].append((data[o,c,"larger"],data[o,c,"smaller"]))
    metrics={}
    for k,vs in by.items():
        ces=[v for r in vs for v in r["answer_token_ce"]]
        positional=defaultdict(list)
        for r in vs:
            for pos,ce in enumerate(r["answer_token_ce"],start=1):positional[pos].append(ce)
        metrics[k]={"strict_exact_plus_stop":fraction([r["correct"] for r in vs]),"strict_format_plus_stop":fraction(
            [r["format_ok"] and r["finish_reason"]!="length" for r in vs]),"finish_reasons":dict(Counter(r["finish_reason"] for r in vs)),
            "selected_other_complete_entity":sum(r["selected_other"] for r in vs),
            "mean_full_vocab_gold_name_token_CE":sum(ces)/len(ces),
            "gold_name_CE_by_position":{pos:{"tokens":len(values),"mean":sum(values)/len(values)} for pos,values in positional.items()},
            "mean_first_name_token_CE":sum(r["answer_token_ce"][0] for r in vs)/len(vs),
            "mean_gold_newline_CE":sum(r["gold_newline_ce"] for r in vs)/len(vs),
            "mean_EOS_after_gold_newline_CE":sum(r["gold_eos_after_newline_ce"] for r in vs)/len(vs)}
    pair_scores={}
    for k,vs in joint.items():
        pair_scores[k]={"both_strict":fraction([a["correct"] and b["correct"] for a,b in vs]),
            "same_valid_complete_entity":fraction([a["generated_name"] is not None and a["generated_name"]==b["generated_name"] for a,b in vs])}
    return {"pairs":len(grouped),"rows":metrics,"whole_entity_pairs":{k:fraction(v) for k,v in complete.items()},
            "controlled_minimal_pairs":pair_scores}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",type=Path,required=True);p.add_argument("--tools",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--pack",type=Path,default=Path(__file__).resolve().parent)
    p.add_argument("--splits",nargs="+",choices=SPLITS,default=list(SPLITS))
    p.add_argument("--limit-pairs",type=int,default=0,help="first complete pairs per split, 0 scores all")
    p.add_argument("--device",default="cuda");p.add_argument("--batch-size",type=int,default=32)
    p.add_argument("--tokens",type=int,default=32);p.add_argument("--cpu-threads",type=int);a=p.parse_args()
    if a.limit_pairs<0 or min(a.batch_size,a.tokens)<1 or len(set(a.splits))!=len(a.splits):raise ValueError("invalid settings")
    rows={s:load(a.pack,s,a.limit_pairs) for s in a.splits}
    sys.path.insert(0,str(a.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    if a.cpu_threads:torch.set_num_threads(a.cpu_threads)
    cfg,vocab,flat=tg.read_checkpoint(a.model);model=tg.GPT(cfg).to(a.device).eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab);persona=a.pack/"persona.json";prefix=tt.PREFIX.format(**json.loads(persona.read_bytes()))
    a.out.mkdir(parents=True,exist_ok=False)
    def save(name,x):
        (a.out/name).write_bytes((json.dumps(x,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode())
    save("inputs.json",{"model_sha256":sha(a.model),"manifest":sha(a.pack/"manifest.json"),"persona":sha(persona),
        "evaluator":sha(Path(__file__)),"measure_chunk":sha(Path(__file__).with_name("eval_binding_multihop.py")),
        "torch_gpt":sha(Path(tg.__file__)),"torch_train":sha(Path(tt.__file__)),"torch_version":torch.__version__,
        "device":a.device,"tokens":a.tokens,"batch_size":a.batch_size,"limit_pairs":a.limit_pairs,
        "source_files":{k:sha(a.pack/(k+".jsonl")) for k in rows},"greedy":True})
    for split,rs in rows.items():
        raw=a.out/(split+".raw.jsonl");done=[]
        with raw.open("x",encoding="utf-8",newline="\n") as f,torch.inference_mode():
            for i in range(0,len(rs),a.batch_size):
                batch=rs[i:i+a.batch_size];prompts=[[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：") for r in batch]
                if any(len(q)+max(a.tokens,len(enc.encode(r["messages"][1]["content"]))+1)>cfg["context"] for q,r in zip(prompts,batch)):
                    raise ValueError("context too short for intact dialogue")
                scored=measure_chunk(torch,tg,model,enc,prompts,batch,a.tokens,a.device)
                for s,r in zip(batch,scored,strict=True):
                    r.update(comparator=s["comparator"],split=split)
                    r["generated_name"]=next((n for n in s["pair"] if r["format_ok"] and r["finish_reason"]!="length"
                        and r["raw"]=="答案："+n+"。"),None)
                    r["selected_other"]=r["generated_name"] is not None and r["generated_name"]!=r["answer"]
                    if (r["generated_name"]==r["answer"])!=r["correct"]:raise ValueError("strict token and text scores disagree")
                    f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
                done.extend(scored);f.flush()
                if i%(a.batch_size*20)==0:print(f"{split} scored={len(done)}/{len(rs)}",flush=True)
        summary=report(done);summary["raw_sha256"]=sha(raw);save(split+".summary.json",summary)
        print(split,summary["whole_entity_pairs"]["role-all8"],flush=True)


if __name__=="__main__":main()
