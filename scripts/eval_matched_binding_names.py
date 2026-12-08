"""Score the opened name-only substitutions in the exact original binding prompts."""
import argparse
import json
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from eval_binding_multihop import fraction, measure_chunk, sha

VIEWS=("original","familiar","public_novel")
ROLES=("copy","ordinal","left","right","larger","smaller")


def write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")


def index(rows):
    groups=defaultdict(dict)
    for r in rows:
        key=(r["view"],r["slot"])
        if key in groups[r["group"]]:
            raise ValueError(f"duplicate: {r['group']} {key}")
        groups[r["group"]][key]=r
    expected={(v,k) for v in VIEWS for k in ROLES}
    if len(groups)!=100 or any(set(g)!=expected for g in groups.values()):
        raise ValueError("expected 100 complete scenes of 18 questions")
    return groups


def by_view(rows):
    ce=[x for r in rows for x in r["answer_token_ce"]]
    return {"strict_exact_and_stop":fraction([r["correct"] for r in rows]),
            "strict_format":fraction([r["format_ok"] for r in rows]),
            "finish_reason":dict(Counter(r["finish_reason"] for r in rows)),
            "full_vocab_name_character_ce":sum(ce)/len(ce),
            "full_vocab_first_character_ce":sum(r["answer_token_ce"][0] for r in rows)/len(rows)}


def paired_flags(rows):
    out=defaultdict(dict)
    for scene,group in index(rows).items():
        for sides in ([(v,) for v in VIEWS]+list(combinations(VIEWS,2))+[VIEWS]):
            pair="+".join(sides)
            flags=[all(group[v,k]["correct"] for v in sides) for k in ROLES]
            for k,passed in zip(ROLES,flags,strict=True):
                out[pair+"/"+k][scene]=passed
            out[pair+"/all_six"][scene]=all(flags)
    return out


def summary(rows,exact):
    flags=paired_flags(rows)
    result={"independent_scenes":100,"rows":len(rows),"views":{}}
    for view in VIEWS:
        selected=[r for r in rows if r["view"]==view]
        result["views"][view]={"all":by_view(selected),"roles":{k:by_view([r for r in selected if r["slot"]==k]) for k in ROLES}}
    result["same_scene_strict"]={k:fraction(list(bucket.values())) for k,bucket in flags.items()}
    result["same_scene_matching_character_geometry"]={
        k:fraction([passed for scene,passed in bucket.items() if scene in exact]) for k,bucket in flags.items()}
    return result


def read_jsonl(path):
    with path.open(encoding="utf8") as f:
        return list(map(json.loads,f))


def compare(first,second,out):
    left=json.loads((first/"inputs.json").read_bytes())
    right=json.loads((second/"inputs.json").read_bytes())
    for k in ("cases","mappings","persona","manifest","evaluator","measure_chunk","torch_gpt","torch_train"):
        if left["sha256"][k]!=right["sha256"][k]:
            raise ValueError(f"evaluation inputs differ: {k}")
    if left["tokens"]!=right["tokens"]:
        raise ValueError("different generation lengths")
    def checked(path):
        if sha(path/"raw.jsonl")!=json.loads((path/"summary.json").read_bytes())["raw_sha256"]:
            raise ValueError("raw result hash mismatch")
        return paired_flags(read_jsonl(path/"raw.jsonl"))
    a,b=checked(first),checked(second)
    table={}
    for k,flags in a.items():
        if flags.keys()!=b[k].keys():
            raise ValueError("different scenes")
        cells=Counter((flags[g],b[k][g]) for g in flags)
        table[k]={"n":len(flags),"both":cells[True,True],"first_only":cells[True,False],
                  "second_only":cells[False,True],"neither":cells[False,False]}
    if out.exists():
        raise FileExistsError(out)
    write(out,{"first":left,"second":right,"paired_model_scene_counts":table})


def evaluate(a):
    import torch
    sys.path.insert(0,str(a.tools))
    import torch_gpt as tg
    import torch_train as train
    if a.cpu_threads:
        torch.set_num_threads(a.cpu_threads)
    manifest=json.loads((a.pack/"manifest.json").read_bytes())
    files={k:sha(p) for k,p in {"cases":a.pack/"cases.jsonl","mappings":a.pack/"mappings.jsonl",
           "manifest":a.pack/"manifest.json","model":a.model,"persona":a.persona,"evaluator":Path(__file__),
           "measure_chunk":Path(__file__).with_name("eval_binding_multihop.py"),
           "torch_gpt":Path(tg.__file__),"torch_train":Path(train.__file__)}.items()}
    if files["cases"]!=manifest["case_sha256"] or files["mappings"]!=manifest["mappings_sha256"]:
        raise ValueError("frozen case or mapping hash mismatch")
    rows=read_jsonl(a.pack/"cases.jsonl")
    index(rows)
    exact={r["scene"] for r in read_jsonl(a.pack/"mappings.jsonl") if r["same_character_equality_pattern"]}
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    enc=tg.Encoder(vocab)
    prefix=train.PREFIX.format(**json.loads(a.persona.read_bytes()))
    prompts=[]
    for r in rows:
        prompt=[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：")
        if len(prompt)+max(a.tokens,len(enc.encode(r["messages"][1]["content"]))+1)>cfg["context"]:
            raise ValueError("context limit exceeded")
        prompts.append(prompt)
    a.out.mkdir(parents=True,exist_ok=False)
    write(a.out/"inputs.json",{"sha256":files,"device":a.device,"torch":str(torch.__version__),
          "tokens":a.tokens,"batch_size":a.batch_size,"greedy":True,"strip_tag":False,"opened":True})
    chosen=[]
    with torch.inference_mode(),(a.out/"raw.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for start in range(0,len(rows),a.batch_size):
            batch=slice(start,start+a.batch_size)
            chunk=measure_chunk(torch,tg,model,enc,prompts[batch],rows[batch],a.tokens,a.device)
            for r in chunk:
                f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
            f.flush()
            chosen.extend(chunk)
            if start//a.batch_size%10==0:
                print(f"scored={len(chosen)}/{len(rows)}",flush=True)
    result=summary(chosen,exact)
    result["raw_sha256"]=sha(a.out/"raw.jsonl")
    write(a.out/"summary.json",result)
    print(json.dumps({v:m["all"]["strict_exact_and_stop"] for v,m in result["views"].items()}),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest="action",required=True)
    e=subs.add_parser("score")
    for key in ("model","persona","pack","tools","out"):
        e.add_argument("--"+key,type=Path,required=True)
    e.add_argument("--device",default="cpu")
    e.add_argument("--cpu-threads",type=int,default=0)
    e.add_argument("--tokens",type=int,default=32)
    e.add_argument("--batch-size",type=int,default=32)
    d=subs.add_parser("compare")
    for key in ("first","second","out"):
        d.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    if a.action=="score":
        if min(a.batch_size,a.tokens)<1:
            p.error("batch size and token budget must be positive")
        evaluate(a)
    else:
        compare(a.first,a.second,a.out)


if __name__=="__main__":
    main()
