"""Locate queried entities in native attention on the equal-degree, open graph course."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np


EDGE=re.compile(r"([^比。]+)比([^比。]+)[大小]。")
ASK=re.compile(r"([^比。]+)比([^比。]+)[大小]吗？$")
LABELS=("是","否","无法确定")
S_SHA="8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b"


def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def parse(row,prefix_len):
    text=row["question"]
    start=len("请根据已知信息回答。")
    spans=defaultdict(list)
    while match:=EDGE.match(text,start):
        for k in (1,2):
            spans[match[k]].append(prefix_len+match.end(k)-1)
        start=match.end()
    ask=ASK.fullmatch(text,start)
    if not ask or not text.startswith("请根据已知信息回答。") or any(len(v)!=2 for v in spans.values()):
        raise ValueError("printed geometry does not give every name exactly two mentions")
    names=sorted(spans)
    if len(names)!={"direct5":5,"two6":6}[row["stage"]]:
        raise ValueError("incorrect fact name count")
    return ([spans[n] for n in names],[prefix_len+ask.end(k)-1 for k in (1,2)],
            [names.index(ask[k]) for k in (1,2)],names)


def pick(path,split):
    groups=defaultdict(list)
    for line in path.open(encoding="utf8"):
        row=json.loads(line)
        groups[row["stage"],row["scene"]].append(row)
    rows=[]
    for stage in ("direct5","two6"):
        scenes=sorted([key for key in groups if key[0]==stage],
                      key=lambda k:hashlib.sha256(("native-attention-20261202/"+k[1]).encode()).digest())
        for key in (scenes[:32] if split=="selection" else scenes):
            if len(groups[key])!=12:
                raise ValueError("expected 12 native prompts per scene")
            rows.extend(groups[key])
    return rows


def measure(rows,model,enc,prefix,tg,torch,device,full_spans):
    all_scores=[]
    top_choices=[]
    all_truth=[]
    end_mass=[]
    golds=[]
    truth_ids=[enc.encode(t)[0] for t in LABELS]
    for start in range(0,len(rows),12):
        batch=rows[start:start+12]
        parsed=[parse(r,1+len(prefix)) for r in batch]
        ids=[[tg.BOS]+enc.encode(prefix+r["question"]+"\n答：答案：") for r in batch]
        lengths=[len(x) for x in ids]
        width=max(lengths)
        tokens=torch.tensor([x+[tg.EOS]*(width-len(x)) for x in ids],device=device)
        name_width=max(len(n) for t in parsed for n in t[3]) if full_spans else 1
        def positions(end,name):
            count=len(name) if full_spans else 1
            return list(range(end-count+1,end+1))+[-1]*(name_width-count)
        query_positions=[[positions(end,t[3][g]) for end,g in zip(t[1],t[2])] for t in parsed]
        fact_positions=[[[i for end in ends for i in positions(end,n)] for ends,n in zip(t[0],t[3])] for t in parsed]
        query=torch.tensor(query_positions,device=device)
        fact=torch.tensor(fact_positions,device=device)
        query_mask=query>=0
        fact_mask=fact>=0
        query=query.clamp_min(0)
        fact=fact.clamp_min(0)
        gold=torch.tensor([t[2] for t in parsed],device=device)
        b=len(batch)
        batches=torch.arange(b,device=device)
        h=model.cfg["heads"]
        predictions=[]
        masses=[]
        shares=[]
        handles=[]
        def hook(block,inputs):
            x,mask=inputs
            if mask.ndim!=2 or not torch.isneginf(mask[0,-1]):
                raise ValueError("probe expects the native causal mask")
            norm=torch.nn.functional.layer_norm(x,(x.shape[-1],),block.gamma1,block.beta1,tg.LN_EPS)
            flat_query=query.flatten(1)
            q=block.q(norm[batches[:,None],flat_query]).view(b,2*name_width,h,-1)
            k=block.k(norm).view(b,width,h,-1)
            score=torch.einsum("bqhd,bthd->bqht",q,k)*block.scale
            score=score.masked_fill(torch.arange(width,device=device)[None,None,None,:]>flat_query[:,:,None,None],float("-inf"))
            prob=score.softmax(-1)
            prob=prob.reshape(b,2,name_width,h,width)
            prob=(prob*query_mask[:,:,:,None,None]).sum(2)/query_mask.sum(2)[:,:,None,None]
            where=fact.flatten(1)[:,None,None,:].expand(b,2,h,-1)
            mentions=prob.gather(-1,where).reshape(b,2,h,fact.shape[1],2*name_width)
            mentions=(mentions*fact_mask[:,None,None,:,:]).sum(-1)
            mass=mentions.gather(-1,gold[:,:,None,None].expand(b,2,h,1)).squeeze(-1)
            predictions.append(mentions.argmax(-1).cpu().numpy())
            masses.append(mass.cpu().numpy())
            shares.append((mass/mentions.sum(-1)).cpu().numpy())
        for block in model.blocks:
            handles.append(block.register_forward_pre_hook(hook))
        try:
            logits=model(tokens)[batches,torch.tensor(lengths,device=device)-1][:,truth_ids]
            all_truth.extend(logits.argmax(-1).cpu().tolist())
        finally:
            for handle in handles:
                handle.remove()
        top_choices.append(np.stack(predictions,axis=2))
        end_mass.append(np.stack(masses,axis=2))
        all_scores.append(np.stack(shares,axis=2))
        golds.append(gold.cpu().numpy())
    return np.concatenate(top_choices),np.concatenate(end_mass),np.concatenate(all_scores),np.concatenate(golds),all_truth


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ("pack","model","persona","tools","out"):
        cli.add_argument("--"+key,required=True,type=Path)
    cli.add_argument("--device",default="cuda")
    cli.add_argument("--full-name-spans",action="store_true",help="Average all query-name characters and sum over both complete evidence mentions")
    a=cli.parse_args()
    manifest=json.loads((a.pack/"manifest.json").read_bytes())
    if sha(a.model)!=S_SHA:
        raise ValueError("registered parent required")
    sys.path.insert(0,str(a.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    cfg,vocab,weights=tg.read_checkpoint(a.model);model=tg.GPT(cfg).to(a.device).eval();model.load_flat(weights)
    del weights
    if cfg.get("alibi"):
        raise ValueError("probe assumes the ordinary position embedding and causal mask")
    enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**json.loads(a.persona.read_bytes()))+"问："
    a.out.mkdir(parents=True,exist_ok=False)
    registry={"model":sha(a.model),"persona":sha(a.persona),"script":sha(__file__),"torch_gpt":sha(tg.__file__),
              "torch_train":sha(tt.__file__),"manifest":sha(a.pack/"manifest.json"),"torch":str(torch.__version__)}
    results={}
    with torch.inference_mode(),(a.out/"rows.jsonl").open("x",encoding="utf8",newline="\n") as out:
        for split,file in (("selection","train.jsonl"),("open","open.jsonl")):
            path=a.pack/file
            registry[file]=sha(path)
            if manifest["files"][file]["sha256"]!=registry[file]:
                raise ValueError("changed input file")
            rows=pick(path,split)
            pred,mass,share,gold,truth=measure(rows,model,enc,prefix,tg,torch,a.device,a.full_name_spans)
            right=pred==gold[:,:,None,None]
            if split=="selection":
                means=right.mean(axis=(0,1))
                layer,head=np.unravel_index(means.argmax(),means.shape)
            results[split]={}
            for stage in ("all","direct5","two6","familiar","public_novel","width/2","width/3","width/4","width/mixed"):
                mask=np.array([stage in ("all",r["stage"],r["cohort"],"width/"+str(r["width"])) for r in rows])
                if not mask.any():
                    continue
                ok=right[mask,: ,layer,head]
                results[split][stage]={"names":int(ok.size),"correct_names":int(ok.sum()),"both_per_question":int(ok.all(1).sum()),
                    "questions":int(ok.shape[0]),"mean_attention_mass_on_correct_name_positions":float(mass[mask,:,layer,head].mean()),
                    "mean_fraction_of_candidate_mass":float(share[mask,:,layer,head].mean())}
            np.savez_compressed(a.out/(split+"-per-head.npz"),chosen_names=pred,correct=gold,attention_mass=mass,candidate_fraction=share)
            for i,r in enumerate(rows):
                record={k:r[k] for k in ("id","scene","representation","world","cell","stage","cohort","question","answer")}
                parsed=parse(r,1+len(prefix))
                names=parsed[3];record.update(split=split,names=names,gold=[names[j] for j in gold[i]],
                    retrieved=[names[j] for j in pred[i,:,layer,head]],conditional_label=LABELS[truth[i]])
                out.write(json.dumps(record,ensure_ascii=False)+"\n")
            print(split,results[split]["all"],flush=True)
    result={"layer_1based":int(layer+1),"head_1based":int(head+1),"full_name_spans":a.full_name_spans,"scores":results,"registry":registry,
            "native_rows_sha256":sha(a.out/"rows.jsonl")}
    (a.out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
