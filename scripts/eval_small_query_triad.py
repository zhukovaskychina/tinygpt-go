"""Score native greedy answers on the same query in three worlds, under two complete surface forms."""
import argparse
from collections import Counter,defaultdict
from itertools import combinations,product
import json
from pathlib import Path
from statistics import fmean
import sys

from eval_binding_multihop import fraction,measure_chunk,sha

REPS=("base","augmented")
WORLDS=("positive","negative","unknown")
DIRECTIONS=("forward","reverse")
STAGES=("direct","turn","rewire")
GOLD={"positive":("是","否"),"negative":("否","是"),"unknown":("无法确定","无法确定")}
META=("scene","representation","world","cell","stage","blocker","width","edit","cohort")


def check(ok,why):
    if not ok:raise ValueError(why)


def dump(path,data):
    with path.open("x",encoding="utf8",newline="\n") as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)


def validate(rows):
    scenes=defaultdict(dict);ids=set();needed=set(product(REPS,WORLDS,DIRECTIONS))
    for r in rows:
        key=r["representation"],r["world"],r["cell"]
        check(key in needed and r["id"] not in ids and key not in scenes[r["scene"]],"duplicate or unknown scene/cell")
        ids.add(r["id"]);scenes[r["scene"]][key]=r
        check(r["stage"] in STAGES and r["blocker"] in ("none","fork","collider","disconnected")
              and str(r["width"]) in ("2","3","4","mixed") and r["cohort"] in ("train_source","familiar","public_novel"),"unknown scene grouping")
        check(r["answer"]==GOLD[key[1]][DIRECTIONS.index(key[2])],"inconsistent gold in the three semantic worlds")
    for group in scenes.values():
        check(set(group)==needed,"incomplete three-world group")
        for prop in ("stage","blocker","width","cohort"):
            check(len({r[prop] for r in group.values()})==1,"scene metadata differs: "+prop)
    return scenes


def choose(rows,split,limit):
    scenes=validate(rows);counts=Counter();cohorts=Counter();keep=set()
    for name,g in scenes.items():
        r=next(iter(g.values()));stage=r["stage"];counts[stage]+=1
        cohorts[stage,r["cohort"]]+=1
        if not limit or counts[stage]<=limit:keep.add(name)
    check(counts==dict.fromkeys(STAGES,40) and 0<=limit<=40,"wrong original panel or diagnostic slice size")
    expected=(("train_source",40),) if split=="fit" else (("familiar",20),("public_novel",20))
    check(cohorts=={(stage,c):n for stage in STAGES for c,n in expected},"wrong cohort/stage panel")
    return [r for r in rows if r["scene"] in keep]


def tags(row):
    return ("all","stage/"+row["stage"],"width/"+str(row["width"]),"blocker/"+row["blocker"],"cohort/"+row["cohort"],
            "stage/"+row["stage"]+"/cohort/"+row["cohort"])


def row_metrics(rows):
    return {"strict_exact_stop":fraction([r["correct"] for r in rows]),"strict_format_stop":fraction([
            r["format_ok"] and r["finish_reason"] in ("eos","newline") for r in rows]),
            "mean_conditional_answer_CE":fmean(r["three_class_ce"] for r in rows),
            "mean_full_vocab_first_answer_CE":fmean(r["answer_token_ce"][0] for r in rows),
            "mean_full_vocab_answer_character_CE":fmean(ce for r in rows for ce in r["answer_token_ce"]),
            "gold_newline_CE":fmean(r["gold_newline_ce"] for r in rows),
            "gold_EOS_after_newline_CE":fmean(r["gold_eos_after_newline_ce"] for r in rows),
            "stops":dict(Counter(r["finish_reason"] for r in rows))}


def summarize(rows):
    scenes=validate(rows);whole=defaultdict(list);buckets=defaultdict(list)
    for r in rows:
        check(r["correct"]==(r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline")),
              "strict bit disagrees with tokens and stop")
        for tag in (*tags(r),"answer/"+r["answer"],"world/"+r["world"],"cell/"+r["cell"],"representation/"+r["representation"]):
            buckets[tag].append(r)
    for cells in scenes.values():
        rs=tags(next(iter(cells.values())))
        def add(metric,value):
            for tag in rs:whole[tag+"/"+metric].append(value)
        add("all12",all(v["correct"] for v in cells.values()))
        for world,direction in product(WORLDS,DIRECTIONS):
            add("both-views/same-decision",all(cells[rep,world,direction]["correct"] for rep in REPS))
        for rep in REPS:
            add(rep+"/all6",all(cells[rep,world,direction]["correct"] for world,direction in product(WORLDS,DIRECTIONS)))
            for direction in DIRECTIONS:
                triad=[cells[rep,world,direction] for world in WORLDS]
                add(rep+"/"+direction+"/all3",all(r["correct"] for r in triad))
                add("fixed-query/all3",all(r["correct"] for r in triad))
                for left,right in combinations(triad,2):
                    task="yes-no" if "无法确定" not in (left["answer"],right["answer"]) else "known-unknown"
                    add("changed-pair/"+task+"/both-strict",left["correct"] and right["correct"])
                    add("changed-pair/"+task+"/identical-outputs",left["output_ids"]==right["output_ids"])
        for direction in DIRECTIONS:
            add(direction+"/both-views-all6",all(cells[rep,world,direction]["correct"] for rep,world in product(REPS,WORLDS)))
        for world in WORLDS:
            add("world/"+world+"/both-views-all4",all(cells[rep,world,direction]["correct"] for rep,direction in product(REPS,DIRECTIONS)))
    return {"scenes":len(scenes),"row_count":len(rows),"strict_groups":{k:fraction(z) for k,z in whole.items()},
            "rows":{k:row_metrics(seq) for k,seq in buckets.items()}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("pack","model","tools","persona","out"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--split",choices=("fit","open"),required=True)
    p.add_argument("--device",default="cpu");p.add_argument("--tokens",type=int,default=32)
    p.add_argument("--batch-size",type=int,default=16);p.add_argument("--cpu-threads",type=int,default=3)
    p.add_argument("--smoke-per-stage",type=int,default=0);a=p.parse_args()
    src=a.pack/(a.split+".jsonl");manifest=a.pack/"manifest.json";spec=json.loads(manifest.read_bytes())["files"][src.name]
    check(sha(src)==spec["sha256"] and min(a.tokens,a.batch_size)>0 and a.cpu_threads>=0,"changed source or invalid budget")
    source=[json.loads(line) for line in src.read_bytes().splitlines()]
    check(len(source)==1440 and len({r["id"] for r in source})==1440,"incomplete frozen cases")
    for r in source:
        check(r["messages"]==[{"role":"user","content":r["question"]},{"role":"assistant","content":"答案："+r["answer"]+"。"}],
              "rendered prompt or target differs from case")
    rows=choose(source,a.split,a.smoke_per_stage)
    sys.path.insert(0,str(a.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    if a.cpu_threads:torch.set_num_threads(a.cpu_threads)
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to(a.device).eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab);persona=tt.PREFIX.format(**json.loads(a.persona.read_bytes()))
    prompts=[[tg.BOS]+enc.encode(persona+"问："+r["question"]+"\n答：") for r in rows]
    check(max(map(len,prompts))+max(12,a.tokens)<=cfg["context"],"model context exceeded")
    a.out.mkdir(parents=True,exist_ok=False)
    dump(a.out/"inputs.json",{"deployment":False,"model":sha(a.model),"cases":sha(src),"manifest":sha(manifest),"persona":sha(a.persona),
         "scorer":sha(Path(__file__)),"greedy_and_CE":sha(Path(__file__).with_name("eval_binding_multihop.py")),
         "torch_gpt":sha(Path(tg.__file__)),"torch_train":sha(Path(tt.__file__)),"torch_version":str(torch.__version__),
         "device":a.device,"tokens":a.tokens,"batch_size":a.batch_size,"split":a.split,"rows":len(rows),
         "smoke_per_stage":a.smoke_per_stage,"full_panel":not a.smoke_per_stage})
    scored=[]
    with torch.inference_mode(),(a.out/"raw.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for start in range(0,len(rows),a.batch_size):
            take=slice(start,start+a.batch_size)
            output=measure_chunk(torch,tg,model,enc,prompts[take],rows[take],a.tokens,a.device)
            for case,r in zip(rows[take],output,strict=True):
                r.update({k:case[k] for k in META})
                f.write(json.dumps(r,ensure_ascii=False)+"\n")
            scored.extend(output)
    result=summarize(scored);result.update(raw_sha256=sha(a.out/"raw.jsonl"),full_panel=not a.smoke_per_stage)
    dump(a.out/"summary.json",result)
    print(json.dumps(result["strict_groups"]["all/all12"]),flush=True)


if __name__=="__main__":main()
