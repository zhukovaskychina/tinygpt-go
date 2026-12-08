"""Strict greedy evaluation for an independently audited character-identity foundation pack."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import sys

from eval_binding_multihop import fraction, measure_chunk, pad_right, sha

STAGES=("echo","copy","identity","index")


def select(pack,manifest,split,stages,stats,limit,seed):
    paths=([pack/f"train-{s}.jsonl" for s in stages] if split=="train" else [pack/f"{split}.jsonl"])
    rows_by_scene=defaultdict(list)
    strata=defaultdict(list)
    seen=set()
    for path in paths:
        if sha(path)!=manifest["files"][path.name]["sha256"]:
            raise ValueError("changed split file: "+str(path))
        with path.open(encoding="utf-8") as f:
            for line in f:
                r=json.loads(line)
                if r["stage"] not in stages:
                    continue
                scene=r["scene"]
                if scene not in rows_by_scene:
                    key=(f"echo-q{stats[r['family'][0]]['source_quartile']}" if r["stage"]=="echo"
                         else r["family_kind"])
                    strata[key].append(scene)
                if r["id"] in seen:
                    raise ValueError(f"duplicate row: {r['id']}")
                seen.add(r["id"])
                rows_by_scene[scene].append(r)
    rng=random.Random(seed)
    picked=set()
    for ids in strata.values():
        picked.update(rng.sample(sorted(ids),min(limit,len(ids))) if limit else ids)
    if not picked:
        raise ValueError("requested split/stages have zero scenes")
    return [r for scene,rows in rows_by_scene.items() if scene in picked for r in rows]


def report(rows,frequencies):
    def metrics(rs):
        toks=[v for r in rs for v in r["answer_token_ce"]]
        binary = [r for r in rs if r["stage"] == "identity"]
        return {"strict":fraction([r["correct"] for r in rs]),"format":fraction([r["format_ok"] for r in rs]),
                "binary_conditional_ce":sum(r["binary_conditional_ce"] for r in binary)/len(binary) if binary else None,
                "binary_conditional_argmax":fraction([r["binary_pred"]==r["answer"] for r in binary]),
                "first_gold_token_ce":sum(r["answer_token_ce"][0] for r in rs)/len(rs),
                "all_gold_token_ce":sum(toks)/len(toks),"stops":dict(Counter(r["finish_reason"] for r in rs))}
    buckets=defaultdict(list); scenes=defaultdict(list); groups=defaultdict(dict)
    char_ce=defaultdict(list)
    for r in rows:
        stage=r["stage"]; y=r["answer"]; key=(r["variant"],r["tagged"])
        if key in groups[r["group"]]:
            raise ValueError("duplicate counterfactual variant")
        groups[r["group"]][key]=r;scenes[r["scene"]].append(r)
        for bucket in ("all",f"stage/{stage}",f"stage-kind/{stage}/{r['family_kind']}",
                       f"stage-prompt/{stage}/{'tagged' if r['tagged'] else 'plain'}",
                       f"variant/{stage}/{r['variant']}"):
            buckets[bucket].append(r)
        if stage!="identity":
            buckets[f"stage-answer-length/{stage}/{len(y)}"].append(r)
            for ch,ce in zip(y,r["answer_token_ce"],strict=True):
                char_ce[(stage,frequencies[ch]["source_quartile"])].append(ce)
        else:
            buckets["identity-gold/"+y].append(r)
    group_scores=defaultdict(list)
    for key,items in groups.items():
        first=next(iter(items.values())); stage=first["stage"]
        variants={k[0] for k in items}
        if set(items)!={(v,t) for v in variants for t in (False,True)}:
            raise ValueError(f"incomplete prompt pair {key}")
        expected={"identity":{"aa","ab","bb","ba"},"copy":{"a","b"},
                  "index":{"char-a-first","char-a-changed","char-b-first","char-b-changed",
                           "list-ab-0","list-ab-1","list-ba-0","list-ba-1"}}
        if stage!="echo" and variants!=expected[stage]:
            raise ValueError(f"incomplete counterfactual group {key}")
        if stage=="echo" and variants!=({"fit":{"literal"},"dev":{"context-0","context-1"},
            "train":{"literal","context-0","context-1"}}[first["scene"].split("/")[0]]):
            raise ValueError(f"incomplete echo group {key}")
        def add(task,keys):
            ok=all(items[k]["correct"] for k in keys)
            group_scores[task].append(ok)
        add(f"stage-all/{stage}",items)
        for t in (False,True):
            suffix="tagged" if t else "plain"
            add(f"stage-all/{stage}/{suffix}",[(v,t) for v in variants])
            if stage=="identity":
                for same,diff in (("aa","ab"),("bb","ba")):
                    add("identity-same-to-different/"+suffix,[(same,t),(diff,t)])
            if stage=="index":
                for v,w in (("char-a-first","char-a-changed"),("char-b-first","char-b-changed"),
                            ("list-ab-0","list-ab-1"),("list-ba-0","list-ba-1")):
                    add("changed-index/"+v.split("-")[0]+"/"+suffix,[(v,t),(w,t)])
            if stage=="echo" and "context-0" in variants:
                add("changed-index/echo/"+suffix,[("context-0",t),("context-1",t)])
        for v in variants:
            add(f"both-prompts/{stage}",[(v,False),(v,True)])
    return {"counts":{k:metrics(v) for k,v in sorted(buckets.items())},
            "whole_groups":{k:fraction(v) for k,v in sorted(group_scores.items())},
            "whole_scenes_all_selected_tasks":fraction([all(r["correct"] for r in members) for members in scenes.values()]),
            "mean_gold_token_ce_by_source_frequency_quartile":{
                f"{s}/q{q}":{"tokens":len(v),"mean_ce":sum(v)/len(v)} for (s,q),v in sorted(char_ce.items())}}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ("model","pack","audit","persona","out"):
        ap.add_argument("--"+k,type=Path,required=True)
    ap.add_argument("--tools",type=Path,default=Path(__file__).resolve().parents[1]/"tools")
    ap.add_argument("--split",choices=("dev","fit","train"),default="dev")
    ap.add_argument("--stage",choices=STAGES,action="append")
    ap.add_argument("--scenes-per-stratum",type=int,default=0,help="0 scores entire split; sample complete families")
    ap.add_argument("--frozen-draw",type=Path,help="verify ordered selected IDs against the prespecified sample")
    ap.add_argument("--seed",type=int,default=2026120202)
    ap.add_argument("--tokens",type=int,default=32)
    ap.add_argument("--batch-size",type=int,default=32)
    ap.add_argument("--device",default="cuda")
    ap.add_argument("--cpu-threads",type=int)
    args=ap.parse_args()
    if min(args.tokens,args.batch_size)<1 or args.scenes_per_stratum<0:
        ap.error("invalid eval budgets")
    stages=tuple(dict.fromkeys(args.stage or STAGES))
    man_path=args.pack/"manifest.json"; mf=sha(man_path)
    audit=json.loads(args.audit.read_text(encoding="utf-8"))
    if audit["verified"] is not True or audit["manifest_sha256"]!=mf:
        raise ValueError("audit does not certify this manifest")
    manifest=json.loads(man_path.read_text(encoding="utf-8"))
    freqfile=args.pack/"character-frequencies.json"
    if manifest["frequency_sha256"]!=sha(freqfile):
        raise ValueError("changed character frequency counts")
    freq=json.loads(freqfile.read_text(encoding="utf-8"))
    rows=select(args.pack,manifest,args.split,stages,freq,args.scenes_per_stratum,args.seed)
    draw_sha=hashlib.sha256("".join(r["id"]+"\n" for r in rows).encode()).hexdigest()
    if args.frozen_draw:
        draw=json.loads(args.frozen_draw.read_text(encoding="utf-8"))[args.split]
        if draw["ordered_case_id_sha256"]!=draw_sha or draw["rows"]!=len(rows) or draw["manifest_sha256"]!=mf:
            raise ValueError("selection differs from preregistered draw")
    sys.path.insert(0,str(args.tools))
    import torch
    import torch_gpt as tg
    import torch_train as training
    if args.cpu_threads:
        torch.set_num_threads(args.cpu_threads)
    cfg,vocab,flat=tg.read_checkpoint(args.model)
    model=tg.GPT(cfg).to(args.device).eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab)
    prefix=training.PREFIX.format(**json.loads(args.persona.read_text(encoding="utf-8")))
    prompts=[]
    for r in rows:
        p=[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：")
        if len(p)+max(args.tokens,len(enc.encode(r["messages"][1]["content"]))+1)>cfg["context"]:
            raise ValueError("model context too short")
        prompts.append(p)
        r.update(view="tagged" if r["tagged"] else "plain",hops=0,style=r["family_kind"],slot=r["stage"])
    args.out.mkdir(parents=True,exist_ok=False)
    policy={"split":args.split,"stages":stages,"seed":args.seed,"scenes_per_stratum":args.scenes_per_stratum,
            "ordered_case_id_sha256":draw_sha,"frozen_draw_sha256":sha(args.frozen_draw) if args.frozen_draw else None,
            "tokens":args.tokens,"batch_size":args.batch_size,"device":args.device,"torch":str(torch.__version__),
            "manifest_sha256":mf,"audit_sha256":sha(args.audit),"model_sha256":sha(args.model),
            "persona_sha256":sha(args.persona),"evaluator_sha256":sha(Path(__file__)),
            "greedy_scorer_sha256":sha(Path(__file__).with_name("eval_binding_multihop.py")),
            "torch_gpt_sha256":sha(Path(tg.__file__)),"torch_train_sha256":sha(Path(training.__file__))}
    (args.out/"inputs.json").write_text(json.dumps(policy,indent=2)+"\n",encoding="utf-8")
    recorded=[]
    with (args.out/"raw.jsonl").open("x",encoding="utf-8",newline="\n") as out,torch.inference_mode():
        for start in range(0,len(rows),args.batch_size):
            block=slice(start,start+args.batch_size)
            vals=measure_chunk(torch,tg,model,enc,prompts[block],rows[block],args.tokens,args.device)
            ix = [i for i,r in enumerate(rows[block]) if r["stage"]=="identity"]
            if ix:
                forced = [prompts[start+i]+enc.encode("答案：") for i in ix]
                model_out = model(pad_right(torch,forced,tg.EOS,args.device))
                choice = model_out[torch.arange(len(ix),device=args.device),[len(p)-1 for p in forced]]
                logp = choice[:, [enc.ids["是"],enc.ids["否"]]].float().log_softmax(-1).tolist()
                for i,lp in zip(ix,logp):
                    lab = rows[start+i]["answer"]
                    vals[i].update(binary_conditional_ce=-lp[("是","否").index(lab)],
                                   binary_pred="是" if lp[0]>=lp[1] else "否")
            for row,v in zip(rows[block],vals):
                for k in ("scene","stage","variant","family_kind","tagged"):
                    v[k]=row[k]
                if v["stage"]=="identity":
                    v["format_ok"] &= v["raw"] in ("答案：是。","答案：否。")
                out.write(json.dumps(v,ensure_ascii=False,allow_nan=False)+"\n")
            recorded.extend(vals);out.flush()
            if start//args.batch_size%20==0:
                print(f"scored={len(recorded)}/{len(rows)}",flush=True)
    result=report(recorded,freq)
    result["raw_sha256"]=sha(args.out/"raw.jsonl")
    (args.out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(result["counts"]["all"],ensure_ascii=False))


if __name__=="__main__":
    main()

