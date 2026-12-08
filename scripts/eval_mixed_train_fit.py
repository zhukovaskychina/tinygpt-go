#!/usr/bin/env python3
"""Freeze intact training-file scenes and measure strict generation for the mixed binding course."""
import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

from eval_binding_multihop import LABELS, fraction, measure_chunk, sha
from eval_partner_retrieval import freeze as freeze_partner

ROOT = Path(__file__).resolve().parents[1]
STAGES = ("binding","hops1","hops2")
BASIC = {"copy","ordinal","left","right","larger","smaller"}
TRI = {"yes":"是","no":"否","unknown":"无法确定"}


def check_scene(stage, scene, rows):
    if any(r["scene"] != scene or r["split"] != "train" or r["counterfactual_group"] != r["group"] or
           r["id"] != r["group"]+"-"+r["kind"] or
           r["messages"] != [{"role":"user","content":r["question"]},{"role":"assistant","content":f"答案：{r['answer']}。"}] for r in rows):
        raise ValueError(f"dialogue or ID drift at {scene}")
    if len({r["profile"] for r in rows}) != 1:
        raise ValueError(f"profile drift at {scene}")
    if stage == "binding":
        if (len(rows)!=6 or {r["kind"] for r in rows}!=BASIC or
                any(r["task"]!="binding" or r["group"]!=scene for r in rows)):
            raise ValueError(f"incomplete six-role binding scene {scene}")
        return
    hop = int(stage.removeprefix("hops"))
    num = int(scene.rsplit("-",1)[1])
    variants = {"base","flip"}
    if num%4==0:
        variants.add("rename")
    if hop>=2 and num%4==1:
        variants.add("short")
    slots = {(r["variant"],r["kind"]) for r in rows}
    if (slots != {(v,s) for v in variants for s in TRI} or len(slots)!=len(rows) or
            any(r["hops"]!=hop or r["task"]!="comparison" or r["group"]!=scene+"-"+r["variant"] or
                r["answer"]!=TRI[r["kind"]] for r in rows)):
        raise ValueError(f"incomplete comparison scene {scene}")


def freeze(course, partner, out, count, seed):
    manifest=json.loads((course/"manifest.json").read_bytes())
    if not 0<count<=manifest["scenes_per_stage"]:
        raise ValueError("scene count out of range")
    out.mkdir(parents=True,exist_ok=False)
    result={"schema":"mixed-training-file-probe-v1","seed":seed,"scenes_each":count,
            "membership":"source training file; optimizer sampling exposure not measured",
            "curriculum_manifest_sha256":sha(course/"manifest.json"),"stages":{}}
    for stage in STAGES:
        p=course/f"train-{stage}.jsonl"
        locked=manifest["stages"][p.name]
        if sha(p)!=locked["sha256"]:
            raise ValueError(f"curriculum manifest mismatch: {p}")
        ids=set()
        nr=0
        with p.open("rb") as f:
            for scene, it in groupby((json.loads(line) for line in f),key=lambda r:r["scene"]):
                rows=list(it)
                if scene in ids:
                    raise ValueError(f"duplicate scene {scene}")
                check_scene(stage,scene,rows)
                ids.add(scene)
                nr+=len(rows)
        if nr!=locked["rows"] or len(ids)!=manifest["scenes_per_stage"]:
            raise ValueError(f"curriculum source counts changed: {p}")
        selected=set(random.Random(f"{seed}/{stage}").sample(sorted(ids),count))
        rows=0
        profiles={}
        target=out/p.name
        with p.open("rb") as f,target.open("xb") as t:
            for raw in f:
                r=json.loads(raw)
                if r["scene"] in selected:
                    t.write(raw)
                    profiles[r["scene"]]=r["profile"]
                    rows+=1
        result["stages"][stage]={"source_sha256":locked["sha256"],"sha256":sha(target),"rows":rows,
                                 "scenes":len(selected),"profiles":dict(Counter(profiles.values()))}
    partner_meta=freeze_partner(partner,out/"partner",["train"],count,seed)
    result["stages"]["partner"]=partner_meta["splits"]["train"]
    result["partner_selection_sha256"]=sha(out/"partner"/"selection.json")
    (out/"selection.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    return result

def metrics(rows):
    tri=[r for r in rows if r["three_class_ce"] is not None]
    ans=[ce for r in rows for ce in r["answer_token_ce"]]
    return {"rows":len(rows),"strict_exact_and_stop":fraction([r["correct"] for r in rows]),
            "strict_format":fraction([r["format_ok"] for r in rows]),"actual_stop":dict(Counter(r["finish_reason"] for r in rows)),
            "first_answer_token_ce":sum(r["answer_token_ce"][0] for r in rows)/len(rows),
            "answer_token_ce":sum(ans)/len(ans),
            "three_class_conditional_ce":sum(r["three_class_ce"] for r in tri)/len(tri) if tri else None,
            "three_class_conditional_argmax":fraction([r["answer"]==r["three_class_pred"] for r in tri])}


def summary(stage,rows):
    if stage=="partner":
        from eval_partner_retrieval import summarize
        return summarize(rows)
    scenes, by = defaultdict(list),defaultdict(list)
    for r in rows:
        scenes[r["scene"]].append(r)
        for field in ("kind","profile","view","topology"):
            if field in r:
                by[(field,r[field])].append(r)
        by[("profile/kind",r["profile"]+"/"+r["kind"])].append(r)
        by[("view/kind",r["view"]+"/"+r["kind"])].append(r)
    full=defaultdict(list)
    for members in scenes.values():
        flags={"all_scene_rows":all(r["correct"] for r in members)}
        if stage=="binding":
            kinds={r["kind"]:r["correct"] for r in members}
            if len(members)!=6 or set(kinds)!=BASIC:
                raise ValueError("binding scene incomplete in raw")
            for a,b in (("left","right"),("larger","smaller"),("copy","ordinal")):
                flags[a+"_and_"+b]=kinds[a] and kinds[b]
        else:
            variants=defaultdict(dict)
            for r in members:
                subset=variants[r["variant"]]
                if r["kind"] in subset:
                    raise ValueError("duplicate comparison slot")
                subset[r["kind"]]=r
            if not {"base","flip"}<=variants.keys() or any(set(v)!=set(TRI) for v in variants.values()):
                raise ValueError("comparison triad incomplete")
            for variant,slots in variants.items():
                flags["all3_"+variant]=all(r["correct"] for r in slots.values())
            flags["all3_both_base_flip"]=flags["all3_base"] and flags["all3_flip"]
            if "rename" in variants:
                flags["all3_both_base_rename"]=flags["all3_base"] and flags["all3_rename"]
                for slot in TRI:
                    flags["base_rename_"+slot]=variants["base"][slot]["correct"] and variants["rename"][slot]["correct"]
            def qmap(slots):
                return {r["question"].rsplit("。",1)[1]:r for r in slots.values()}
            base,flip=qmap(variants["base"]),qmap(variants["flip"])
            changed=[(base[q],flip[q]) for q in base.keys()&flip.keys() if base[q]["answer"]!=flip[q]["answer"]]
            if not changed:
                raise ValueError("scene lacks a matched changed query")
            flags["all_changed_same_query_pairs"]=all(a["correct"] and b["correct"] for a,b in changed)
        for k,v in flags.items():
            full[("all",k)].append(v)
            full[(members[0]["profile"],k)].append(v)
    return {"independent_scenes":len(scenes),"all":metrics(rows),
            "by_condition":{f"{k}={v}":metrics(items) for (k,v),items in sorted(by.items())},
            "groups":{f"{k}/{v}":fraction(items) for (k,v),items in sorted(full.items())}}


def normalize(stage,r):
    if stage=="binding":
        return dict(r,view="native",slot=r["kind"],style=r["profile"],hops=0)
    if stage=="partner":
        return dict(r,view=r["kind"],slot="partner",style=r["profile"],hops=1)
    return dict(r,view=r["variant"],slot=r["kind"],style=r["profile"])


def evaluate(a):
    import torch
    sys.path.insert(0,str(a.tools))
    import torch_gpt as tg
    import torch_train as training
    from eval_partner_retrieval import check_scene as check_partner
    if a.limit_scenes<0 or a.tokens<1 or a.batch_size<1 or len(set(a.stages))!=len(a.stages):
        raise ValueError("invalid evaluation settings")
    frozen=json.loads((a.selection/"selection.json").read_bytes())
    if frozen["schema"]!="mixed-training-file-probe-v1":
        raise ValueError("invalid selection schema")
    sources={k:sha(v) for k,v in {"model":a.model,"persona":a.persona,"registry":a.selection/"selection.json",
             "script":Path(__file__),"measure_chunk":Path(__file__).with_name("eval_binding_multihop.py"),
             "partner":Path(__file__).with_name("eval_partner_retrieval.py"),
             "torch_gpt":Path(tg.__file__),"torch_train":Path(training.__file__)}.items()}
    samples={}
    for stage in a.stages:
        path=a.selection/"partner"/"train.jsonl" if stage=="partner" else a.selection/f"train-{stage}.jsonl"
        locked=frozen["stages"][stage]
        sources[stage]=sha(path)
        if sources[stage]!=locked["sha256"]:
            raise ValueError(f"selection hash mismatch: {path}")
        seen=set()
        selected=[]
        n=0
        with path.open(encoding="utf8") as f:
            for gid,items in groupby(map(json.loads,f),key=lambda r:r["scene"]):
                batch=list(items)
                if gid in seen:
                    raise ValueError(f"duplicate scene {gid}")
                if stage=="partner":
                    check_partner(gid,batch)
                else:
                    check_scene(stage,gid,batch)
                seen.add(gid)
                n+=len(batch)
                if not a.limit_scenes or len(seen)<=a.limit_scenes:
                    selected.extend(normalize(stage,r) for r in batch)
        if n!=locked["rows"] or len(seen)!=locked["scenes"]:
            raise ValueError("incomplete selection")
        samples[stage]=selected
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    enc=tg.Encoder(vocab)
    prefix=training.PREFIX.format(**json.loads(a.persona.read_bytes()))
    a.out.mkdir(parents=True,exist_ok=False)
    inputs={"schema":"mixed-train-fit-eval-v1","membership":frozen["membership"],"sha256":sources,"stages":a.stages,
            "limit_scenes":a.limit_scenes,"tokens":a.tokens,"batch_size":a.batch_size,"greedy":True,
            "device":a.device,"torch_version":str(torch.__version__)}
    (a.out/"inputs.json").write_text(json.dumps(inputs,indent=2)+"\n",encoding="utf8")
    for stage,rows in samples.items():
        raw=a.out/(stage+".raw.jsonl")
        done=[]
        with torch.inference_mode(),raw.open("x",encoding="utf8",newline="\n") as f:
            for start in range(0,len(rows),a.batch_size):
                batch=rows[start:start+a.batch_size]
                prompts=[[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：") for r in batch]
                if any(len(p)+max(a.tokens,len(enc.encode(r["messages"][1]["content"]))+1)>cfg["context"] for p,r in zip(prompts,batch)):
                    raise ValueError(f"model context exceeded at {stage} {start}")
                scored=measure_chunk(torch,tg,model,enc,prompts,batch,a.tokens,a.device)
                for r,o in zip(batch,scored,strict=True):
                    for key in ("scene","kind","profile","variant","topology","prompt_style","state","anchor","direction","split"):
                        if key in r:
                            o[key]=r[key]
                    f.write(json.dumps(o,ensure_ascii=False,allow_nan=False)+"\n")
                f.flush()
                done.extend(scored)
                if start%(20*a.batch_size)==0:
                    print(f"{stage} rows={len(done)}/{len(rows)}",flush=True)
        result=summary(stage,done)
        result["raw_sha256"]=sha(raw)
        result["membership"]=frozen["membership"]
        result["meets_100_scene_minimum"]=result["independent_scenes"]>=100
        (a.out/(stage+".summary.json")).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
        print(stage,result["all"]["strict_exact_and_stop"],flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    f=sub.add_parser("freeze")
    f.add_argument("--course",type=Path,required=True)
    f.add_argument("--partner",type=Path,required=True)
    f.add_argument("--out",type=Path,required=True)
    f.add_argument("--scenes",type=int,default=100)
    f.add_argument("--seed",type=int,default=20261215)
    e=sub.add_parser("eval")
    for field in ("selection","model","persona","out"):
        e.add_argument("--"+field,type=Path,required=True)
    e.add_argument("--tools",type=Path,default=ROOT/"tools")
    e.add_argument("--stages",nargs="+",choices=(*STAGES,"partner"),default=[*STAGES,"partner"])
    e.add_argument("--limit-scenes",type=int,default=0,help="diagnostic smoke only, default scores all frozen scenes")
    e.add_argument("--tokens",type=int,default=32)
    e.add_argument("--batch-size",type=int,default=32)
    e.add_argument("--device",default="cuda")
    a=p.parse_args()
    if a.action=="freeze":
        print(json.dumps(freeze(a.course,a.partner,a.out,a.scenes,a.seed),indent=2))
    else:
        evaluate(a)


if __name__=="__main__":
    main()
