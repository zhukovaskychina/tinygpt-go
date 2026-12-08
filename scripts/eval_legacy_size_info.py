#!/usr/bin/env python3
"""Compare checkpoints on historical size and information prompts using the frozen portable packet."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import sys

from eval_binding_multihop import LABELS, fraction, pad_right, sha, terminal_answer


def legacy_label(text):
    # Historical dev_size2_20m.py prioritizes these substrings even with no answer field.
    tail=text.strip().split("答案：")[-1]
    return next((x for x in ("无法确定","是","否") if x in tail),"")


def parse(protocol, records):
    lines="".join(json.dumps({"Text":r["raw"],"Stop":r["finish_reason"]!="length" and r["roundtrip"]})+"\n" for r in records)
    p=subprocess.run([str(protocol.resolve())],input=lines,capture_output=True,encoding="utf8",check=True)
    for r,s in zip(records,map(json.loads,p.stdout.splitlines()),strict=True):
        r["direct"],r["proof"]=s["direct"],s["proof"]
        term=terminal_answer(r["raw"])
        r["terminal"]=term if term in LABELS and r["finish_reason"]!="length" and r["roundtrip"] else ""
        r["legacy_substring"]=legacy_label(r["raw"])


def stats(rows, field):
    dist=Counter(r[field] if r[field] in LABELS else "<invalid>" for r in rows)
    gold=Counter(r["answer"] for r in rows)
    conf={k:dict(Counter(r[field] if r[field] in LABELS else "<invalid>" for r in rows if r["answer"]==k)) for k in LABELS}
    label=max(LABELS,key=lambda k:dist[k])
    return {"score":fraction([r[field]==r["answer"] for r in rows]),"predictions":dict(dist),
            "gold":dict(gold),"confusion":conf,"largest_predicted_label":label,
            "largest_predicted_label_share":dist[label]/len(rows),"all_rows_same_valid_label":dist[label]==len(rows),
            "majority_gold_baseline":max(gold.values())/len(rows)}


def summarize(rows):
    protocols=("legacy_substring","direct","proof","terminal")
    by=defaultdict(list)
    for r in rows:
        by[r["pack"]].append(r)
    packs={}
    for name,items in by.items():
        unique={}
        for r in items:
            if r["question"] in unique and unique[r["question"]]["answer"]!=r["answer"]:
                raise ValueError("same prompt, conflicting gold in "+name)
            unique.setdefault(r["question"],r)
        groups=defaultdict(list)
        for r in items:
            if r.get("group"):
                groups[r["group"]].append(r)
        def all_groups(field,triads):
            return fraction([all(r[field]==r['answer'] for r in members) for members in groups.values()
                            if not triads or {r['answer'] for r in members}==set(LABELS)])
        packs[name]={"protocols":{k:stats(items,k) for k in protocols},
              "unique_questions":{k:stats(list(unique.values()),k) for k in protocols},
              "finish_reasons":dict(Counter(r["finish_reason"] for r in items)),
              "mean_conditional_three_class_ce_after_gold_prefix":sum(r["three_class_ce"] for r in items)/len(items),
              "mean_full_vocab_first_label_ce_after_gold_prefix":sum(r["gold_first_token_ce"] for r in items)/len(items),
              "whole_groups_in_frozen_pack":{k:all_groups(k,False) for k in protocols},
              "groups_containing_all_three_labels":{k:all_groups(k,True) for k in protocols}}
    pairs={}
    for a,b in (("dev-size2-native","dev-size2-renamed"),("size2-new-entities","size2-familiar-names")):
        zipped=list(zip(by[a],by[b],strict=True))
        if any(x["id"]!=y["id"] or x["row"]!=y["row"] or x["answer"]!=y["answer"] for x,y in zipped):
            raise ValueError("paired row mismatch")
        pairs[a+"/"+b]={k:{"both_correct":fraction([x[k]==y[k]==x["answer"] for x,y in zipped]),
                            "same_valid_prediction":fraction([x[k] in LABELS and x[k]==y[k] for x,y in zipped])} for k in protocols}
    return {"packs":packs,"paired_renames":pairs}


def score_chunk(torch,tg,model,enc,persona,rows,budget,exclude_bos,device):
    prompts=[[tg.BOS]+enc.encode(persona+"问："+r["question"]+"\n答：") for r in rows]
    nl=enc.ids["\n"]
    decisions=[]
    def observed(x,**kwargs):
        logits=model(x,**kwargs)
        if exclude_bos:
            logits[:,-1,tg.BOS]=float("-inf")
        decisions.append(logits[:,-1].argmax(-1))
        return logits
    teachers=[p+enc.encode(r["gold_prefix"]) for r,p in zip(rows,prompts)]
    if any(len(p)+budget>model.cfg["context"] or len(t)>model.cfg["context"] for p,t in zip(prompts,teachers)):
        raise ValueError("model context exceeded")
    seqs=tg.generate_batch(observed,enc,prompts,budget,{nl},device,batch_size=len(rows))
    decisions=torch.stack(decisions).tolist()
    logits=model(pad_right(torch,teachers,tg.EOS,device))[torch.arange(len(rows)),[len(t)-1 for t in teachers]].float()
    choices=[enc.ids[s[0]] for s in LABELS]
    cp,lp=logits[:,choices].log_softmax(-1).tolist(),logits.log_softmax(-1)
    out=[]
    for i,(r,p,s) in enumerate(zip(rows,prompts,seqs,strict=True)):
        ids=s[len(p):]
        if len(ids)==budget:
            stop="length"
        else:
            stop={nl:"newline",tg.EOS:"eos"}[decisions[len(ids)][i]]
        text=enc.decode(ids)
        gold=r["answer"]
        out.append(dict(r,raw=text,output_ids=ids,roundtrip=enc.encode(text)==ids,finish_reason=stop,
                        three_class_ce=-cp[i][LABELS.index(gold)],three_class_prediction=LABELS[max(range(3),key=cp[i].__getitem__)],
                        gold_first_token_ce=-float(lp[i,enc.ids[gold[0]]])))
    return out


def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out",type=Path)
    ap.add_argument("models",type=Path,nargs="+",help="baseline first, then candidate(s)")
    ap.add_argument("--packet",type=Path,default=Path(__file__).resolve().parent)
    ap.add_argument("--parser",type=Path,help="local platform parser override for CPU smoke")
    ap.add_argument("--device",default="cuda")
    ap.add_argument("--batch-size",type=int,default=16)
    ap.add_argument("--limit",type=int,default=0,help="smoke only, first N rows of each source")
    a=ap.parse_args()
    if a.limit<0 or a.batch_size<1:
        ap.error("invalid smoke limit or batch size")
    packet=a.packet
    manifest=json.loads((packet/"manifest.json").read_bytes())
    if any(sha(packet/f)!=h for f,h in manifest["files"].items()):
        raise ValueError("packet checksum mismatch")
    sys.path.insert(0,str(packet))
    import torch
    import torch_gpt as tg
    import torch_train as training
    parser=a.parser or packet/"strict-labels"
    persona=training.PREFIX.format(**json.loads((packet/"persona.json").read_bytes()))
    rows=[json.loads(line) for line in (packet/"cases.jsonl").read_bytes().splitlines()]
    packs=defaultdict(list)
    for r in rows:
        packs[r["pack"]].append(r)
    if {k:len(v) for k,v in packs.items()}!=manifest["counts"]:
        raise ValueError("packet row counts differ")
    a.out.mkdir(parents=True,exist_ok=False)
    loc={"manifest":sha(packet/"manifest.json"),"parser":sha(parser),"eval_script":sha(Path(__file__)),
         "torch":str(torch.__version__),"limit":a.limit,"device":a.device,"batch_size":a.batch_size,
         "models":[{"path":str(m),"sha256":sha(m)} for m in a.models]}
    write(a.out/"inputs.json",loc)
    summaries=[]
    with torch.inference_mode():
        for model_no,path in enumerate(a.models):
            cfg,vocab,flat=tg.read_checkpoint(path)
            model=tg.GPT(cfg).to(a.device).eval()
            model.load_flat(flat)
            del flat
            enc=tg.Encoder(vocab)
            done=[]
            raw=a.out/f"m{model_no}.jsonl"
            with raw.open("x",encoding="utf8",newline="\n") as f:
                for k,items in packs.items():
                    if a.limit:
                        items=items[:a.limit]
                    scores=[]
                    for i in range(0,len(items),a.batch_size):
                        scores.extend(score_chunk(torch,tg,model,enc,persona,items[i:i+a.batch_size],
                                      items[0]["tokens"],items[0]["go_exclude_bos"],a.device))
                    parse(parser,scores)
                    for r in scores:
                        f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
                    f.flush()
                    done.extend(scores)
                    print(f"m{model_no} {k} rows={len(scores)}",flush=True)
            result=summarize(done)
            result["raw_sha256"]=sha(raw)
            write(a.out/f"m{model_no}.summary.json",result)
            summaries.append(result)
            del model
    comparisons={}
    for i,other in enumerate(summaries[1:],1):
        comparisons[f"m{i}-m0"]={k:{field:100*(other["packs"][k]["protocols"][field]["score"]["rate"]-
                              val["score"]["rate"]) for field,val in cell["protocols"].items()}
                              for k,cell in summaries[0]["packs"].items()}
    write(a.out/"delta_percentage_points.json",comparisons)


if __name__=="__main__":
    main()
