"""Can a single linear adjustment to the native head distinguish true, false and unknown?"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


LABELS = ("是", "否", "无法确定")
FACETS = {"yes","no","unknown","probe_forward","probe_reverse"}
RIDGES = (0.0001,0.001,0.01,0.1)
S_SHA = "8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b"


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def save(path,x):
    with path.open("x",encoding="utf8") as f:
        json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)


def select(stage, source, split):
    groups=defaultdict(list)
    with source.open(encoding="utf8") as f:
        for line in f:
            r=json.loads(line)
            if stage!="paired" and r["facet"] not in FACETS:
                continue
            if r["answer"] not in LABELS or r["messages"][1]["content"]!="答案："+r["answer"]+"。":
                raise ValueError("unexpected native graph answer")
            groups[r["scene"]].append({"id":r["id"],"scene":r["scene"],"view":r["view"],"group":r["group"],
                "part":r["cell"] if stage=="paired" else r["facet"],"world":r["world"] if stage=="paired" else r["view"],
                "stage":stage,"question":r["question"],"answer":r["answer"]})
    group_size=12 if stage=="paired" else 20
    if not groups or any(len(v)!=group_size for v in groups.values()):
        raise ValueError("incomplete scene")
    keys=sorted(groups,key=lambda k:hashlib.sha256(("truth-readout-20261202/"+k).encode()).digest())
    count=256 if stage=="paired" else 192
    if split=="train":
        keys=keys[:count]
    elif split=="calibration":
        keys=keys[count:count+64]
    return [r for key in keys for r in groups[key]]


def fit_readout(h,b,y,rows,reg):
    n,d=h.shape
    counts=Counter((r["stage"],label) for r,label in zip(rows,y))
    weights=np.array([1/(9*counts[(r["stage"],label)]) for r,label in zip(rows,y)])
    if not np.isclose(weights.sum(),1) or len(counts)!=9:
        raise ValueError("need three labels in all three stages")
    goals=np.eye(3)[y]*3.-1
    centered=b-b.mean(axis=1,keepdims=True)
    weighted=h.T*weights
    gram=weighted@h
    scale=np.trace(gram)/d
    return np.linalg.solve(gram+np.eye(d)*(reg*scale),weighted@(goals-centered))


def metrics(rows,logits):
    preds=logits.argmax(1)
    labels=np.array([LABELS.index(r["answer"]) for r in rows])
    shift=logits-logits.max(1,keepdims=True)
    losses=np.log(np.exp(shift).sum(1))-shift[np.arange(len(rows)),labels]
    result={}
    for stage in ("one","two","paired"):
        ix=[i for i,r in enumerate(rows) if r["stage"]==stage]
        scenes=defaultdict(list)
        for i in ix:
            scenes[rows[i]["scene"]].append(i)
        checks={}
        selectors={"all":lambda r:True} if stage=="paired" else {
            "all":lambda r:True,"base-triad":lambda r:r["world"]=="base" and r["part"] in {"yes","no","unknown"},
            "base-counter-query":lambda r:r["world"] in {"base","counter"} and r["part"] in {"probe_forward","probe_reverse"}}
        for key,select_row in selectors.items():
            outcomes=[]
            for sids in scenes.values():
                ids=[i for i in sids if select_row(rows[i])]
                if not ids:
                    raise ValueError("empty group selector")
                outcomes.append(bool(np.all(preds[ids]==labels[ids])))
            checks[key]=sum(outcomes)
        result[stage]={"n":len(ix),"scenes":len(scenes),"correct":int(np.sum(preds[ix]==labels[ix])),
                       "ce":float(np.mean(losses[ix])),"whole_groups":checks,
                       "class_correct":{k:int(np.sum((labels[ix]==j)&(preds[ix]==j))) for j,k in enumerate(LABELS)},
                       "class_n":{k:int(np.sum(labels[ix]==j)) for j,k in enumerate(LABELS)}}
    return result


def quality(values):
    group_score=np.mean([m["whole_groups"]["all"]/m["scenes"] for m in values.values()])
    accuracy=np.mean([m["correct"]/m["n"] for m in values.values()])
    return (float(group_score),float(accuracy),-float(np.mean([m["ce"] for m in values.values()])))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("model","persona","tools","bridge","paired","out"):
        p.add_argument("--"+name,required=True,type=Path)
    a=p.parse_args()
    if sha(a.model)!=S_SHA:
        raise ValueError("probe expects the qualified S1024 candidate")
    sys.path.insert(0,str(a.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    a.out.mkdir(parents=True,exist_ok=False)
    prompt=tt.PREFIX.format(**json.loads(a.persona.read_bytes()))+"问："
    cfg,vocab,weights=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to("cuda").eval()
    model.load_flat(weights)
    del weights
    encoder=tg.Encoder(vocab)
    options=[encoder.encode(v)[0] for v in LABELS]
    original_head=model.head
    model.head=torch.nn.Identity()
    manifests={p:json.loads((p/"manifest.json").read_bytes()) for p in (a.bridge,a.paired)}
    sources={}
    panels={}
    hashes={}
    for split in ("train","calibration","open"):
        panels[split]=[]
        for stage in ("one","two","paired"):
            source=a.paired/("open.jsonl" if split=="open" else "train.jsonl") if stage=="paired" else a.bridge/(
                ("dev" if split=="open" else "train")+"-"+stage+".jsonl")
            h=hashes.setdefault(str(source),sha(source))
            if h!=manifests[source.parent]["files"][source.name]["sha256"]:
                raise ValueError("source differs from published manifest")
            panels[split].extend(select(stage,source,split))
        sources[split]=hashlib.sha256("\n".join(r["id"] for r in panels[split]).encode()).hexdigest()
    qsets={k:{r["question"] for r in rr} for k,rr in panels.items()}
    # Repeated ordinary prompts can occur in two distinct synthetic scenes. Exclude
    # entire fitting scenes colliding with either reserved panel rather than train on them.
    protect=qsets["calibration"]|qsets["open"]
    exclude={(r["stage"],r["scene"]) for r in panels["train"] if r["question"] in protect}
    panels["train"]=[r for r in panels["train"] if (r["stage"],r["scene"]) not in exclude]
    if qsets["calibration"]&qsets["open"]:
        collisions={(r["stage"],r["scene"]) for r in panels["calibration"] if r["question"] in qsets["open"]}
        panels["calibration"]=[r for r in panels["calibration"] if (r["stage"],r["scene"]) not in collisions]
    if any(not v for v in panels.values()):
        raise ValueError("empty post-exclusion panel")
    registry={"model_sha256":S_SHA,"persona_sha256":sha(a.persona),"torch_gpt_sha256":sha(tg.__file__),
              "torch_train_sha256":sha(tt.__file__),"script_sha256":sha(__file__),"source_sha256":hashes,
              "selected_id_sha256":sources,"post_exclusion_sha256":{k:hashlib.sha256("\n".join(r["id"] for r in v).encode()).hexdigest() for k,v in panels.items()},
              "fit_excluded_scenes":sorted([list(pair) for pair in exclude]),"probe":"no bias; additive three-row native projection",
              "ridges":RIDGES,"deployment":False}
    save(a.out/"inputs.json",registry)
    data={}
    with torch.inference_mode():
        for split,rows in panels.items():
            ids=[[tg.BOS]+encoder.encode(prompt+r["question"]+"\n答：答案：") for r in rows]
            order=sorted(range(len(rows)),key=lambda i:len(ids[i]))
            h=np.empty((len(rows),cfg["dim"]),np.float32)
            b=np.empty((len(rows),3),np.float32)
            for i in range(0,len(order),32):
                ix=order[i:i+32]
                width=max(len(ids[j]) for j in ix)
                tokens=torch.tensor([ids[j]+[tg.EOS]*(width-len(ids[j])) for j in ix],device="cuda")
                lens=torch.tensor([len(ids[j])-1 for j in ix],device="cuda")
                hidden=model(tokens)[torch.arange(len(ix),device="cuda"),lens]
                h[ix]=hidden.cpu().numpy()
                b[ix]=original_head(hidden)[:,options].cpu().numpy()
                if i%2048==0:
                    print(f"features={split} rows={i+len(ix)}/{len(rows)}",flush=True)
            y=np.array([LABELS.index(r["answer"]) for r in rows])
            data[split]=(h.astype(np.float64),b.astype(np.float64),y)
            np.savez(a.out/(split+"-features.npz"),hidden=h,native_logits=b,gold=y)
    h,b,y=data["train"]
    hc,bc,_=data["calibration"]
    trials={}
    best=None
    for l2 in RIDGES:
        delta=fit_readout(h,b,y,panels["train"],l2)
        value=metrics(panels["calibration"],bc+hc@delta)
        trials[str(l2)]=value
        score=quality(value)
        if best is None or score>best[0]:
            best=(score,l2,delta)
    _,chosen,delta=best
    np.save(a.out/"selected-delta.npy",delta)
    scores={}
    with (a.out/"decisions.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for split,(hidden,native,_) in data.items():
            predicted=native+hidden@delta
            scores[split]={"native":metrics(panels[split],native),"probe":metrics(panels[split],predicted)}
            for r,before,after in zip(panels[split],native.tolist(),predicted.tolist()):
                f.write(json.dumps({**r,"panel":split,"native_logits":before,"probe_logits":after},ensure_ascii=False)+"\n")
    save(a.out/"summary.json",{"chosen_ridge":chosen,"calibration":trials,"scores":scores,
         "raw_sha256":sha(a.out/"decisions.jsonl"),"delta_sha256":sha(a.out/"selected-delta.npy")})
    print(json.dumps(scores["open"],ensure_ascii=False),flush=True)


if __name__=="__main__":
    main()
