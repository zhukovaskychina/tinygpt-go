"""Strict generation and complete-scene gates on the opened entity bridge controls."""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from eval_binding_multihop import fraction, measure_chunk, sha

STAGES=("one","two","distractor","broken")
TRI=("yes","no","unknown")
PROBES=("probe_forward","probe_reverse")
LABEL=set(TRI+PROBES)


def write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")


def metrics(rows):
    if not rows:
        return {}
    ce=[x for r in rows if r["facet"] not in LABEL and r["answer"]!="无法确定" for x in r["answer_token_ce"]]
    labels=[r for r in rows if r["facet"] in LABEL]
    return {"rows":len(rows),"strict_exact_and_stop":fraction([r["correct"] for r in rows]),
            "strict_format":fraction([r["format_ok"] for r in rows]),"stops":dict(Counter(r["finish_reason"] for r in rows)),
            "name_characters":len(ce),"name_token_ce":sum(ce)/len(ce) if ce else None,
            "label_rows":len(labels),"label_conditional_ce":sum(r["three_class_ce"] for r in labels)/len(labels) if labels else None,
            "label_conditional_argmax":fraction([r["three_class_pred"]==r["answer"] for r in labels]),
            "first_answer_token_ce":sum(r["answer_token_ce"][0] for r in rows)/len(rows)}


def summarize(stage,rows):
    groups,facets,by_view,by_target=defaultdict(dict),defaultdict(list),defaultdict(list),defaultdict(list)
    for r in rows:
        key=(r["view"],r["facet"])
        if key in groups[r["scene"]]:
            raise ValueError("duplicate scene question")
        groups[r["scene"]][key]=r
        facets[r["facet"]].append(r)
        by_view[r["view"]].append(r)
        kind="label" if r["facet"] in LABEL else "unknown_name" if r["answer"]=="无法确定" else "unique_name"
        by_target[kind].append(r)
    result=defaultdict(list)
    rewired=defaultdict(lambda:defaultdict(list))
    scene_flags={}
    expected={"subject","object","copy_a","copy_b","direct_up","direct_down",*TRI,*PROBES}
    if stage!="one":
        expected.update(("twohop_up","twohop_down","middle","local_partner"))
    variants=("base","rewrite","rename","counter","sham") if stage=="broken" else ("base","rewrite","rename","counter")
    for s,items in groups.items():
        if set(items)!={(v,f) for v in variants for f in expected}:
            raise ValueError("incomplete control scene")
        def passed(views,slots):
            return all(items[v,k]["correct"] for v in views for k in slots)
        flags={"all_scene_rows":all(r["correct"] for r in items.values()),
               "all3_base":passed(["base"],TRI),"all3_base_rewrite_rename":passed(["base","rewrite","rename"],TRI),
               "all3_counter":passed(["counter"],TRI),"both_queries_base_counter":passed(["base","counter"],PROBES)}
        families={"roles":("subject","object"),"direct":("direct_up","direct_down"),"copy":("copy_a","copy_b")}
        if stage!="one":
            families["twohop"]=("twohop_up","twohop_down")
            families["middle_and_local_partner"]=("middle","local_partner")
        for name,pair in families.items():
            flags[name+"_both_base"]=passed(["base"],pair)
            flags[name+"_base_rewrite_rename"]=passed(["base","rewrite","rename"],pair)
        if stage=="broken":
            condition=items["base","yes"]["rewire_class"]
            for key,vs in (("original_and_changed",["base","counter"]),("original_and_preserved",["base","sham"]),
                           ("degree_changed_and_stable_all6",["base","counter","sham"])):
                ok=passed(vs,PROBES)
                flags[key]=ok
                rewired[condition][key].append(ok)
        scene_flags[s]=flags
        for k,v in flags.items(): result[k].append(v)
    return {"scenes":len(groups),"all":metrics(rows),"by_facet":{k:metrics(v) for k,v in sorted(facets.items())},
            "by_view":{k:metrics(v) for k,v in by_view.items()},"by_target":{k:metrics(v) for k,v in by_target.items()},
            "groups":{k:fraction(v) for k,v in result.items()},
            "degree_controls":{c:{k:fraction(v) for k,v in cond.items()} for c,cond in rewired.items()},
            "scene_flags":scene_flags}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("model","tools","persona","pack","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--split",choices=("fit","dev"),required=True)
    p.add_argument("--stages",nargs="+",choices=STAGES,default=list(STAGES))
    p.add_argument("--device",default="cuda")
    p.add_argument("--batch-size",type=int,default=16)
    p.add_argument("--tokens",type=int,default=32)
    p.add_argument("--limit-scenes",type=int,default=0)
    p.add_argument("--cpu-threads",type=int,default=0)
    a=p.parse_args()
    if min(a.tokens,a.batch_size)<1 or a.limit_scenes<0 or len(set(a.stages))!=len(a.stages):
        p.error("invalid sizing or repeated stage")
    sys.path.insert(0,str(a.tools))
    import torch
    import torch_gpt as tg
    import torch_train as train
    if a.cpu_threads: torch.set_num_threads(a.cpu_threads)
    mf=a.pack/"manifest.json"
    manifest=json.loads(mf.read_bytes())
    sources={k:sha(v) for k,v in {"model":a.model,"persona":a.persona,"manifest":mf,"script":Path(__file__),
             "torch_gpt":Path(tg.__file__),"torch_train":Path(train.__file__),
             "measure_chunk":Path(__file__).with_name("eval_binding_multihop.py")}.items()}
    paths={}
    for stage in a.stages:
        path=a.pack/f"{a.split}-{stage}.jsonl"
        if (h:=sha(path))!=manifest["files"][path.name]["sha256"]:
            raise ValueError("control file digest changed")
        sources[stage]=h
        paths[stage]=path
    if "broken" in a.stages:
        path=a.pack/f"degree-control-{a.split}.jsonl"
        if (h:=sha(path))!=manifest["files"][path.name]["sha256"]:
            raise ValueError("matched-degree selection changed")
        sources["degree_control"]=h
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    enc=tg.Encoder(vocab)
    prefix=train.PREFIX.format(**json.loads(a.persona.read_bytes()))
    a.out.mkdir(parents=True,exist_ok=False)
    write(a.out/"inputs.json",{"sha256":sources,"split":a.split,"opened":True,"device":a.device,"tokens":a.tokens,
          "limit_scenes":a.limit_scenes,"stages":a.stages,"batch_size":a.batch_size,"torch":str(torch.__version__)})
    summary={"split":a.split,"stages":{},"limit_scenes":a.limit_scenes,"deployment":False}
    with torch.inference_mode(),(a.out/"raw.jsonl").open("x",encoding="utf8",newline="\n") as raw:
        for stage,path in paths.items():
            scenes=set()
            rows=[]
            with path.open(encoding="utf8") as f:
                for r in map(json.loads,f):
                    if r["scene"] not in scenes and a.limit_scenes and len(scenes)==a.limit_scenes:
                        break
                    scenes.add(r["scene"])
                    r.update(slot="label" if r["facet"] in LABEL else "name",style=r["name_style"],
                             hops=1 if stage=="one" else 2)
                    rows.append(r)
            done=[]
            for start in range(0,len(rows),a.batch_size):
                batch=rows[start:start+a.batch_size]
                prompts=[[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：") for r in batch]
                if any(len(q)+max(a.tokens,len(enc.encode(r["messages"][1]["content"]))+1)>cfg["context"] for r,q in zip(batch,prompts)):
                    raise ValueError("context exceeded")
                chunk=measure_chunk(torch,tg,model,enc,prompts,batch,a.tokens,a.device)
                for r,o in zip(batch,chunk,strict=True):
                    o.update({k:r[k] for k in ("scene","facet","stage","rewire_class","tagged","name_style")})
                    raw.write(json.dumps(o,ensure_ascii=False,allow_nan=False)+"\n")
                raw.flush()
                done.extend(chunk)
                if start//a.batch_size%50==0:
                    print(f"stage={stage} scored={len(done)}/{len(rows)}",flush=True)
            summary["stages"][stage]=summarize(stage,done)
            if summary["stages"][stage]["scenes"]!=min(a.limit_scenes or manifest["controls_per_stage"],manifest["controls_per_stage"]):
                raise ValueError("wrong number of independent scenes")
            print(stage,summary["stages"][stage]["all"]["strict_exact_and_stop"],flush=True)
    summary["raw_sha256"]=sha(a.out/"raw.jsonl")
    write(a.out/"summary.json",summary)


if __name__=="__main__":
    main()
