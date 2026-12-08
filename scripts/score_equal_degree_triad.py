"""Score ordinary greedy outputs, fixed-query triples and same-name fact-order controls on one checkpoint."""
import argparse
from collections import Counter,defaultdict
from itertools import product
import json
from pathlib import Path
import sys

from eval_binding_multihop import fraction,measure_chunk,sha
from eval_small_query_triad import row_metrics

REPS=("base","augmented","sham")
WORLDS=("positive","negative","unknown")
CELLS=("forward","reverse")
STAGES=("direct5","two6")
META=("scene","representation","world","cell","stage","cohort","blocker","width","edit")


def check(ok,detail):
    if not ok:
        raise ValueError(detail)


def write(p,data):
    with p.open("x",encoding="utf8",newline="\n") as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")


def summarize(rows):
    scenes=defaultdict(dict)
    byrow=defaultdict(list)
    sets=defaultdict(lambda:defaultdict(list))
    for r in rows:
        check(r["correct"]==(r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline")),"wrong strict decision")
        keys=r["representation"],r["world"],r["cell"]
        g=scenes[r["scene"]]
        check(keys not in g,"duplicate member")
        g[keys]=r
        for tag in ("all",r["stage"],r["stage"]+"/"+r["cohort"],"width/"+r["width"],"blocker/"+r["blocker"]):
            pop="sham" if r["representation"]=="sham" else "primary"
            byrow[tag+"/"+pop].append(r)
            byrow[tag+"/"+pop+"/"+r["answer"]].append(r)
    for g in scenes.values():
        check(set(g)==set(product(REPS,WORLDS,CELLS)),"incomplete pair of views or sham")
        first=next(iter(g.values()))
        tags=("all",first["stage"],first["stage"]+"/"+first["cohort"],"width/"+first["width"],"blocker/"+first["blocker"])
        def add(key,v):
            for tag in tags:
                sets[tag][key].append(v)
        def correct(keys):
            return all(g[k]["correct"] for k in keys)
        add("primary_all12",correct(product(REPS[:2],WORLDS,CELLS)))
        add("primary_and_sham_all18",all(v["correct"] for v in g.values()))
        add("order_control_all12",correct(product(("base","sham"),WORLDS,CELLS)))
        for rep in REPS:
            add(rep+"_all6",correct(product((rep,),WORLDS,CELLS)))
            for cell in CELLS:
                section="sham" if rep=="sham" else "primary"
                add(section+"/fixed_query_all3",correct(product((rep,),WORLDS,(cell,))))
                add(section+"/positive_negative_both",correct(product((rep,),WORLDS[:2],(cell,))))
                for w in WORLDS[:2]:
                    add(section+"/known_unknown_both",correct(product((rep,),(w,"unknown"),(cell,))))
        for w,c in product(WORLDS,CELLS):
            base=g["base",w,c]
            for metric,rep in (("reorder_only","sham"),("disjoint_rename_and_reorder","augmented")):
                other=g[rep,w,c]
                add(metric+"/both_strict",base["correct"] and other["correct"])
                add(metric+"/same_tokens_and_stop",base["output_ids"]==other["output_ids"] and base["finish_reason"]==other["finish_reason"])
    return dict(scenes=len(scenes),rows=len(rows),groups={t:{k:fraction(v) for k,v in b.items()} for t,b in sets.items()},
                token_scores={k:row_metrics(v) for k,v in byrow.items()})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("model","pack","persona","tools","out"):
        p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--split",choices=("fit","open"),required=True)
    p.add_argument("--device",default="cpu")
    p.add_argument("--cpu-threads",type=int,default=3)
    p.add_argument("--tokens",type=int,default=32)
    p.add_argument("--batch-size",type=int,default=16)
    p.add_argument("--smoke-per-stage",type=int,default=0)
    a=p.parse_args()
    manifest=a.pack/"manifest.json"
    lock=json.loads(manifest.read_bytes())["files"]
    sources=[a.pack/(a.split+s+".jsonl") for s in ("","-sham")]
    cases=[]
    for source in sources:
        check(sha(source)==lock[source.name]["sha256"],"case SHA mismatch")
        cases.extend(map(json.loads,source.read_bytes().splitlines()))
    stages={s:list(dict.fromkeys(r["scene"] for r in cases if r["stage"]==s)) for s in STAGES}
    check(len(cases)==1440 and len({r["id"] for r in cases})==1440 and
          list(map(len,stages.values()))==[40,40] and 0<=a.smoke_per_stage<=40 and min(a.batch_size,a.tokens)>0,"bad panel or limits")
    if a.smoke_per_stage:
        keep={x for group in stages.values() for x in group[:a.smoke_per_stage]}
        cases=[r for r in cases if r["scene"] in keep]
    sys.path.insert(0,str(a.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    if a.cpu_threads:
        torch.set_num_threads(a.cpu_threads)
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    enc=tg.Encoder(vocab)
    persona=tt.PREFIX.format(**json.loads(a.persona.read_bytes()))
    prompts=[[tg.BOS]+enc.encode(persona+"问："+r["question"]+"\n答：") for r in cases]
    check(max(map(len,prompts))+max(a.tokens,12)<=cfg["context"],"unsupported context")
    a.out.mkdir(parents=True,exist_ok=False)
    write(a.out/"inputs.json",dict(deployment=False,model=sha(a.model),manifest=sha(manifest),persona=sha(a.persona),split=a.split,
          cases={p.name:sha(p) for p in sources},scorer=sha(Path(__file__)),row_metrics=sha(Path(__file__).with_name("eval_small_query_triad.py")),
          greedy_and_CE=sha(Path(__file__).with_name("eval_binding_multihop.py")),torch_gpt=sha(Path(tg.__file__)),torch_train=sha(Path(tt.__file__)),
          torch_version=str(torch.__version__),device=a.device,tokens=a.tokens,batch_size=a.batch_size,smoke_per_stage=a.smoke_per_stage,
          full_panel=not a.smoke_per_stage))
    scored=[]
    with torch.inference_mode(),(a.out/"raw.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for i in range(0,len(cases),a.batch_size):
            batch=slice(i,i+a.batch_size)
            result=measure_chunk(torch,tg,model,enc,prompts[batch],cases[batch],a.tokens,a.device)
            for r,source in zip(result,cases[batch],strict=True):
                r.update({k:source[k] for k in META})
                f.write(json.dumps(r,ensure_ascii=False)+"\n")
            scored.extend(result)
    summary=summarize(scored)
    summary.update(full_panel=not a.smoke_per_stage,raw_sha256=sha(a.out/"raw.jsonl"))
    write(a.out/"summary.json",summary)
    print(json.dumps(summary["groups"]["all"]["primary_all12"]),flush=True)


if __name__=="__main__":
    main()
