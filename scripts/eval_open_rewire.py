"""Greedy same-query degree-preserving counterfactual scores for an ordinary GPT checkpoint."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from eval_binding_multihop import fraction, measure_chunk, sha
from prepare_open_rewire import COHORTS,CELLS,WORLDS,verify


def report(rows):
    output={};scenes=defaultdict(dict);cells=defaultdict(list);groups=defaultdict(list)
    for r in rows:
        scenes[r["group"]][r["view"],r["world"],r["test"]]=r
        for k in ("all",r["view"],f'h{r["hops"]}/{r["view"]}',f'h{r["hops"]}/{r["view"]}/{r["test"]}',
                  f'h{r["hops"]}/{r["view"]}/answer-{r["answer"]}',f'h{r["hops"]}/{r["view"]}/query-{r["style"]}'):
            cells[k].append(r)
    for k,vs in cells.items():
        output[k]={"strict":fraction([v["correct"] for v in vs]),"strict_format_and_stop":fraction(
            [v["format_ok"] and v["finish_reason"]!="length" for v in vs]),
            "mean_conditional_answer_CE":sum(v["three_class_ce"] for v in vs)/len(vs),
            "mean_full_vocab_first_answer_token_CE":sum(v["answer_token_ce"][0] for v in vs)/len(vs),
            "mean_EOS_after_gold_newline_CE":sum(v["gold_eos_after_newline_ce"] for v in vs)/len(vs),
            "forced_class":fraction([v["three_class_pred"]==v["answer"] for v in vs]),
            "confusion":dict(Counter(v["answer"]+" / "+v["pred"] for v in vs))}
    transitions=defaultdict(Counter)
    for vs in scenes.values():
        if len(vs)!=24:raise ValueError("incomplete complete-scene score")
        h=next(iter(vs.values()))["hops"]
        groups[f"h{h}/all24-both-cohorts"].append(all(r["correct"] for r in vs.values()))
        for c in COHORTS:
            p=f"h{h}/{c}";items=[r for (v,w,t),r in vs.items() if v==c]
            groups[p+"/all12"].append(all(r["correct"] for r in items))
            for w in WORLDS:
                groups[p+"/"+w+"-all6"].append(all(vs[c,w,t]["correct"] for t in CELLS))
            for name,tests in (("changed-all8",CELLS[:4]),("stable-all4",CELLS[4:])):
                groups[p+"/"+name].append(all(vs[c,w,t]["correct"] for w in WORLDS for t in tests))
            for t in CELLS:
                a,b=[vs[c,w,t] for w in WORLDS]
                groups[p+"/"+t+"-both"].append(a["correct"] and b["correct"])
                transitions[p+"/"+t][a["pred"]+" / "+b["pred"]]+=1
        for w in WORLDS:
            for t in CELLS:
                groups[f"h{h}/name-pair/{w}/{t}"].append(all(vs[c,w,t]["correct"] for c in COHORTS))
    return {"rows":output,"strict_groups":{k:fraction(v) for k,v in groups.items()},
            "same_query_generation_transitions":{k:dict(v) for k,v in transitions.items()}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",type=Path,required=True);p.add_argument("--tools",type=Path,required=True)
    p.add_argument("--pack",type=Path,default=Path(__file__).resolve().parent)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--device",default="cuda")
    p.add_argument("--hops",default="2,3,4,5,6");p.add_argument("--batch-size",type=int,default=32)
    p.add_argument("--tokens",type=int,default=32);p.add_argument("--cpu-threads",type=int)
    p.add_argument("--groups-file",type=Path,help="optional exposure-audited complete scene IDs, UTF-8 text")
    p.add_argument("--limit-scenes",type=int,default=0,help="engineering smoke only, first complete scenes")
    a=p.parse_args()
    if min(a.batch_size,a.tokens)<1 or a.limit_scenes<0:raise ValueError("invalid settings")
    manifest=json.loads((a.pack/"manifest.json").read_bytes());cases=a.pack/"cases.jsonl"
    if sha(cases)!=manifest["cases_sha256"]:raise ValueError("diagnostic cases changed")
    selected={int(s) for s in a.hops.split(",")}
    valid={int(s) for s in manifest["scenes_per_depth"]}
    if not selected or selected-valid:raise ValueError("invalid depth")
    by=defaultdict(list)
    with cases.open("rb") as f:
        for r in map(json.loads,f):by[r["group"]].append(r)
    keep=set(a.groups_file.read_text(encoding="utf-8-sig").splitlines()) if a.groups_file else None
    if keep is not None and (not keep or keep-set(by)):raise ValueError("invalid group IDs")
    rows=[];rank=0
    for g,rs in by.items():
        verify(rs)
        if rs[0]["hops"] in selected and (keep is None or g in keep) and (not a.limit_scenes or rank<a.limit_scenes):
            rows.extend(rs);rank+=1
    if not rows:raise ValueError("empty diagnostic selection")
    sys.path.insert(0,str(a.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    if a.cpu_threads:torch.set_num_threads(a.cpu_threads)
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to(a.device).eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab);persona=a.pack/"persona.json"
    prefix=tt.PREFIX.format(**json.loads(persona.read_bytes()))
    prompts=[[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：") for r in rows]
    if any(len(q)+max(a.tokens,len(enc.encode(r["messages"][1]["content"]))+1)>cfg["context"] for q,r in zip(prompts,rows)):
        raise ValueError("context exceeded")
    a.out.mkdir(parents=True,exist_ok=False)
    def save(name,obj):
        (a.out/name).write_bytes((json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())
    save("inputs.json",{"opened":True,"deployment":False,"model":sha(a.model),"cases":sha(cases),"persona":sha(persona),
         "manifest":sha(a.pack/"manifest.json"),"evaluator":sha(Path(__file__)),"greedy_and_CE":sha(Path(__file__).with_name("eval_binding_multihop.py")),
         "torch_gpt":sha(Path(tg.__file__)),"torch_train":sha(Path(tt.__file__)),"torch_version":torch.__version__,
         "device":a.device,"hops":sorted(selected),"batch_size":a.batch_size,"tokens":a.tokens,
         "groups_file_sha256":sha(a.groups_file) if a.groups_file else None,"limit_scenes":a.limit_scenes,"rows":len(rows),"groups":rank})
    done=[]
    with torch.inference_mode(),(a.out/"raw.jsonl").open("x",encoding="utf-8",newline="\n") as f:
        for i in range(0,len(rows),a.batch_size):
            sl=slice(i,i+a.batch_size)
            records=measure_chunk(torch,tg,model,enc,prompts[sl],rows[sl],a.tokens,a.device)
            for src,r in zip(rows[sl],records,strict=True):
                r.update(test=src["test"],world=src["world"])
                r["pred"]=next((x for x in ("是","否","无法确定") if r["raw"]=="答案："+x+"。" and
                                r["format_ok"] and r["finish_reason"]!="length"),"invalid")
                if (r["pred"]==r["answer"])!=r["correct"]:raise ValueError("strict score disagrees")
                f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
            done.extend(records);f.flush()
            if i%(a.batch_size*12)==0:print(f"scored={len(done)}/{len(rows)}",flush=True)
    summary=report(done);summary["raw_sha256"]=sha(a.out/"raw.jsonl");save("summary.json",summary)
    print(summary["rows"]["all"]["strict"],flush=True)


if __name__=="__main__":main()
