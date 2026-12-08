"""Score just the frozen six-query degree-preserving counterfactual in each scene."""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from eval_binding_multihop import fraction, measure_chunk, sha
from eval_entity_bridge import metrics, write


def summarize(rows):
    grouped=defaultdict(dict)
    for r in rows:
        key=(r["view"],r["facet"])
        if key in grouped[r["scene"]]: raise ValueError("duplicate probe")
        grouped[r["scene"]][key]=r
    facets=("probe_forward","probe_reverse")
    strata=defaultdict(lambda:defaultdict(list))
    for scene,items in grouped.items():
        if set(items)!={(v,f) for v in ("base","counter","sham") for f in facets}:
            raise ValueError("incomplete degree-preserving triplet")
        for bucket in ("all",items["base",facets[0]]["rewire_class"]):
            for metric,views in (("original_and_changed",("base","counter")),("original_and_preserved",("base","sham")),
                                 ("degree_changed_and_stable_all6",("base","counter","sham"))):
                strata[bucket][metric].append(all(items[v,f]["correct"] for v in views for f in facets))
    return {"scenes":len(grouped),"all":metrics(rows),"groups":{b:{k:fraction(v) for k,v in d.items()} for b,d in strata.items()}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("model","tools","persona","pack","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--split",choices=("fit","dev"),required=True)
    p.add_argument("--device",default="cuda")
    p.add_argument("--batch-size",type=int,default=16)
    p.add_argument("--tokens",type=int,default=32)
    p.add_argument("--cpu-threads",type=int,default=0)
    a=p.parse_args()
    import torch
    sys.path.insert(0,str(a.tools))
    import torch_gpt as tg
    import torch_train as train
    if a.cpu_threads: torch.set_num_threads(a.cpu_threads)
    path=a.pack/f"degree-control-{a.split}.jsonl"
    manifest=json.loads((a.pack/"manifest.json").read_bytes())
    digest=sha(path)
    if digest!=manifest["files"][path.name]["sha256"]:
        raise ValueError("degree case hash changed")
    with path.open(encoding="utf8") as f: rows=list(map(json.loads,f))
    for r in rows: r.update(slot="label",style=r["name_style"],hops=2)
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    enc=tg.Encoder(vocab)
    prefix=train.PREFIX.format(**json.loads(a.persona.read_bytes()))
    a.out.mkdir(parents=True,exist_ok=False)
    write(a.out/"inputs.json",{"model":sha(a.model),"persona":sha(a.persona),"cases":digest,"split":a.split,"tokens":a.tokens,
          "torch":str(torch.__version__),"device":a.device,"batch_size":a.batch_size,
          "code":{p.name:sha(p) for p in (Path(__file__),Path(__file__).with_name("eval_binding_multihop.py"),
                  Path(__file__).with_name("eval_entity_bridge.py"),Path(tg.__file__),Path(train.__file__))}})
    done=[]
    with torch.inference_mode(),(a.out/"raw.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for start in range(0,len(rows),a.batch_size):
            batch=rows[start:start+a.batch_size]
            prompts=[[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：") for r in batch]
            if any(len(q)+max(a.tokens,len(enc.encode(r["messages"][1]["content"]))+1)>cfg["context"] for r,q in zip(batch,prompts)):
                raise ValueError("context exceeded")
            chunk=measure_chunk(torch,tg,model,enc,prompts,batch,a.tokens,a.device)
            for r,o in zip(batch,chunk,strict=True):
                o.update({k:r[k] for k in ("scene","facet","rewire_class")})
                f.write(json.dumps(o,ensure_ascii=False,allow_nan=False)+"\n")
            f.flush()
            done.extend(chunk)
            if start//a.batch_size%10==0: print(f"scored={len(done)}/{len(rows)}",flush=True)
    result=summarize(done)
    if result["scenes"]!=manifest["controls_per_stage"]: raise ValueError("incomplete selection")
    result["raw_sha256"]=sha(a.out/"raw.jsonl")
    write(a.out/"summary.json",result)
    print(result["groups"]["all"],flush=True)


if __name__=="__main__":
    main()
