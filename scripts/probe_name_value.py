"""Read-only isolated V/O and attended-head readouts alongside ordinary teacher-forced GPT logits."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import statistics
import sys

import torch

from name_value_identity import value_logits
from probe_name_attention import geometry, samples
from train_binding_course import sha


def measurements(logits,labels):
    gold=logits.gather(1,labels[:,None])
    return zip((-logits.log_softmax(-1).gather(1,labels[:,None])[:,0]).tolist(),
               (1+(logits>gold).sum(1)).tolist(),logits.argmax(1).tolist(),strict=True)


def probe(model,enc,defs,layer,head,device,eos):
    sequences,chars=zip(*defs)
    ids=torch.full((len(defs),max(map(len,sequences))),eos,device=device)
    for i,seq in enumerate(sequences):
        ids[i,:len(seq)]=torch.tensor(seq,device=device)
    block=model.blocks[layer]
    cap={}
    def v_hook(module,args,out):
        cap["v"]=out
    def out_pre(module,args):
        cap["a"]=args[0]
    with block.v.register_forward_hook(v_hook),block.out.register_forward_pre_hook(out_pre):
        normal=model(ids)
    meta=[dict(c) for row in chars for c in row]
    source=[i for i,row in enumerate(chars) for c in row]
    def ix(x):
        return torch.as_tensor(x,device=device)
    idx,query=ix(source),ix([r["query_position"] for r in meta])
    gold=ix([r["gold_id"] for r in meta])
    lo=head*block.width
    feats=slice(lo,lo+block.width)
    pool=[(i,p) for i,r in enumerate(meta) for p in r["target_keys"]]
    char_index,key=zip(*pool)
    char_index=ix(char_index)
    oracle_logits=value_logits(model,block,head,cap["v"][idx[char_index],ix(key),feats])
    attn_logits=value_logits(model,block,head,cap["a"][idx,query,feats])
    for r,base,attended in zip(meta,measurements(normal[idx,query].float(),gold),measurements(attn_logits,gold),strict=True):
        r["normal"]=base
        r["attended_head"]=attended
        r["gold_source_mentions"]=[]
    for (i,_),scores in zip(pool,measurements(oracle_logits,gold[char_index]),strict=True):
        meta[i]["gold_source_mentions"].append(scores)
    return meta


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("model","selection","persona","out"):
        p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--tools",type=Path,default=Path(__file__).resolve().parents[1]/"tools")
    p.add_argument("--layer",type=int,default=-2)
    p.add_argument("--head",type=int,default=0)
    p.add_argument("--batch-size",type=int,default=10)
    p.add_argument("--cpu-threads",type=int,default=4)
    p.add_argument("--device",default="cpu")
    p.add_argument("--limit-scenes",type=int,default=0)
    args=p.parse_args()
    if args.batch_size<1 or args.cpu_threads<1 or not 0<=args.limit_scenes<=100:
        p.error("invalid probe configuration")
    torch.set_num_threads(args.cpu_threads)
    sys.path.insert(0,str(args.tools))
    import torch_gpt as tg
    import torch_train as tt
    import name_value_identity as val
    import name_attention_objective as att
    import probe_name_attention as geo
    rows=samples(args.selection,args.limit_scenes)
    cfg,vocab,flat=tg.read_checkpoint(args.model)
    model=tg.GPT(cfg).to(args.device).eval()
    model.load_flat(flat)
    del flat
    if not -len(model.blocks)<=args.layer<len(model.blocks) or not 0<=args.head<cfg["heads"]:
        p.error("selected head does not exist")
    enc=tg.Encoder(vocab)
    prefix=tt.PREFIX.format(**json.loads(args.persona.read_bytes()))
    defs=[geometry(r,enc,prefix,tt.encode_row) for r in rows]
    if any(len(s)>cfg["context"] for s,_ in defs):
        raise ValueError("probe rows exceed model context")
    args.out.mkdir(parents=True,exist_ok=False)
    inputs={"sha256":{k:sha(v) for k,v in {"model":args.model,"selection":args.selection/"selection.json",
            "cases":args.selection/"train-binding.jsonl","persona":args.persona,"probe":Path(__file__),
            "readout":Path(val.__file__),"source_geometry":Path(att.__file__),"geometry_probe":Path(geo.__file__),
            "torch_gpt":Path(tg.__file__),"torch_train":Path(tt.__file__)}.items()},
            "device":args.device,"torch":str(torch.__version__),"batch_size":args.batch_size,"limit_scenes":args.limit_scenes,
            "layer":args.layer%len(model.blocks),"head":args.head,"vocab_size":cfg["vocab_size"],
            "readout_tuple":"[full-vocabulary CE, 1+number of logits strictly above gold, argmax token ID]",
            "denominator":"per answer character; each complete source mention equal weight inside character"}
    def save(name,obj):
        (args.out/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf8")
    save("inputs.json",inputs)
    done=[]
    with torch.inference_mode(),(args.out/"raw.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for i in range(0,len(defs),args.batch_size):
            records=probe(model,enc,defs[i:i+args.batch_size],args.layer,args.head,args.device,tg.EOS)
            done.extend(records)
            for r in records:
                f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
            if i%(10*args.batch_size)==0:
                print(f"rows={min(i+args.batch_size,len(defs))}/{len(defs)}",flush=True)
    buckets=defaultdict(list)
    for r in done:
        fam=r["kind"] if r["kind"] in ("copy","ordinal") else "role"
        phase="first" if r["char_offset"]==0 else "next"
        for label in {"all",r["kind"],fam+"/"+phase,"phase/"+phase}:
            buckets[label].append(r)
    out={}
    for label,group in buckets.items():
        cell={"characters":len(group),"scenes":len({r["scene"] for r in group}),"rows":len({r["id"] for r in group})}
        for mode in ("normal","attended_head","gold_source_mentions"):
            ce,ranks,hits,top10=[],[],[],[]
            for r in group:
                values=r[mode] if mode=="gold_source_mentions" else [r[mode]]
                ce.append(statistics.mean(x[0] for x in values))
                ranks.append(statistics.mean(x[1] for x in values))
                hits.append(statistics.mean(x[2]==r["gold_id"] for x in values))
                top10.append(statistics.mean(x[1]<=10 for x in values))
            cell[mode]={"ce":statistics.mean(ce),"mean_rank":statistics.mean(ranks),"median_rank":statistics.median(ranks),
                        "top1":statistics.mean(hits),"rank_le_10":statistics.mean(top10)}
        out[label]=cell
    save("summary.json",{"by_condition":out,"raw_sha256":sha(args.out/"raw.jsonl"),"inputs_sha256":sha(args.out/"inputs.json")})
    print(json.dumps(out["all"],ensure_ascii=False),flush=True)


if __name__=="__main__":
    main()
