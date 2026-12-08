#!/usr/bin/env python3
"""Strict free-generation, answer-slot CE and matched-group metrics for open diagnostics."""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

LABELS = ("是", "否", "无法确定")
TRIAD = ("yes", "no", "unknown")
SLOTS = {*TRIAD, "flip", "copy", "subject", "object"}
TERMINAL_ANSWER = re.compile(r"(?:^|[；。])答案：([^。；\n]+)。$")


def terminal_answer(text):
    match = TERMINAL_ANSWER.search(text or "")
    return match.group(1) if match else None


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_rows(path, pack, hops, per_cell, group_ids=None):
    groups = defaultdict(list)
    seen_group_ids = set()
    with path.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if group_ids is not None:
                if row["group"] not in group_ids:
                    continue
                seen_group_ids.add(row["group"])
            if pack == "paired":
                depth = row.get("hops") or row.get("length")
                if depth is None:
                    m = re.search(r"(?:^|-)(\d+)hop(?:s|-|$)", row["group"])
                    if not m:
                        raise ValueError(f"missing hop length: {row['group']}")
                    depth = int(m.group(1))
                row.update(style="plain", hops=depth, view=row["kind"], slot="label")
            if not hops or row["hops"] in hops:
                groups[row["group"]].append(row)
    if group_ids is not None and seen_group_ids != group_ids:
        raise ValueError(f"{len(group_ids - seen_group_ids)} requested groups missing from cases")
    counts = Counter()
    selected = []
    expect = {(v,s) for v in ("base","rename") for s in (SLOTS if pack == "binding" else {"label"})}
    for gid, members in groups.items():
        key = members[0]["hops"],members[0]["style"]
        if len(members) != len(expect) or {(m["view"],m["slot"]) for m in members} != expect:
            raise ValueError(f"incomplete or duplicate group {gid}")
        if any((m["hops"],m["style"]) != key for m in members):
            raise ValueError(f"inconsistent stratum: {gid}")
        for m in members:
            if m["messages"] != [{"role":"user","content":m["question"]},
                                 {"role":"assistant","content":f"答案：{m['answer']}。"}]:
                raise ValueError(f"question/answer does not match the dialogue: {m['id']}")
        if not per_cell or counts[key] < per_cell:
            selected.extend(members)
            counts[key] += 1
    if not selected:
        raise ValueError("no complete groups selected")
    return selected


def pad_right(torch, seqs, eos, device):
    ids = torch.full((len(seqs),max(map(len,seqs))),eos,dtype=torch.long,device=device)
    for i,seq in enumerate(seqs):
        ids[i,:len(seq)] = torch.tensor(seq,device=device)
    return ids


def measure_chunk(torch, tg, model, enc, prompts, rows, budget, device):
    nl, eos = enc.encode("\n")[0], tg.EOS
    # generate_batch omits stop tokens. Record the actual greedy decision on that same forward pass.
    decisions = []
    def observed_model(ids, **kwargs):
        scores = model(ids, **kwargs)
        decisions.append(scores[:, -1].argmax(-1))
        return scores
    seqs = tg.generate_batch(observed_model,enc,prompts,budget,{nl},device,batch_size=len(rows))
    decisions = torch.stack(decisions).tolist()
    gold = [enc.encode(r["messages"][1]["content"]) for r in rows]
    teacher = [p + target + [nl] for p,target in zip(prompts,gold)]
    logits = model(pad_right(torch,teacher,eos,device))
    answer_start = len(enc.encode("答案："))
    choices = [enc.encode(s)[0] for s in LABELS]
    outputs = []
    for i,(r,p,seq,target) in enumerate(zip(rows,prompts,seqs,gold)):
        ids = seq[len(p):]
        text = enc.decode(ids)
        if len(ids) == budget:
            stop = "length"
        elif decisions[len(ids)][i] in (eos,nl):
            stop = "eos" if decisions[len(ids)][i] == eos else "newline"
        else:
            raise RuntimeError("decoder stopped without producing a stop token")
        teacher_targets = target + [nl,eos]
        teacher_logits = logits[i,len(p)-1:len(p)-1+len(teacher_targets)].float()
        tok_ce = -teacher_logits.log_softmax(-1).gather(
            -1,torch.tensor(teacher_targets,device=device)[:,None]).squeeze(-1)
        choice_ce = choice_pred = None
        label_task = r["slot"] in ("yes","no","unknown","flip","label")
        if label_task:
            logp = teacher_logits[answer_start,choices].log_softmax(0)
            choice_ce = -float(logp[LABELS.index(r["answer"])])
            choice_pred = LABELS[int(logp.argmax())]
        strict_form = bool(re.fullmatch(r"答案：(是|否|无法确定)。" if label_task else r"答案：[^。\s：]+。",text))
        strict_form &= ids == enc.encode(text)   # A generated BOS has zero decoded width.
        out = {k:r[k] for k in ("id","group","view","slot","style","hops","question","answer")}
        out.update(raw=text,output_ids=ids,finish_reason=stop,
                   format_ok=strict_form,correct=(ids == target and stop != "length"),
                   terminal_answer=terminal_answer(text),
                   three_class_ce=choice_ce,three_class_pred=choice_pred,
                   gold_ids=teacher_targets,gold_token_ce=tok_ce.tolist(),answer_token_start=answer_start,
                   answer_token_ce=tok_ce[answer_start:answer_start+len(enc.encode(r["answer"]))].tolist(),
                   gold_newline_ce=float(tok_ce[-2]),gold_eos_after_newline_ce=float(tok_ce[-1]))
        outputs.append(out)
    return outputs


def fraction(ok):
    n = len(ok)
    return {"correct":sum(ok),"n":n,"rate":sum(ok)/n if n else None}


def summarize(records,pack):
    def metrics(items):
        tri = [r for r in items if r["three_class_ce"] is not None]
        return {"strict_exact_and_stop":fraction([r["correct"] for r in items]),
                "terminal_answer_with_optional_explanation":fraction([
                    (r["terminal_answer"] if "terminal_answer" in r else terminal_answer(r.get("raw"))) == r["answer"]
                    for r in items]),
                "strict_format":fraction([r["format_ok"] for r in items]),
                "stop":dict(Counter(r["finish_reason"] for r in items)),
                "answer_position_conditional_ce":sum(r["three_class_ce"] for r in tri)/len(tri) if tri else None,
                "answer_position_conditional_argmax":fraction([r["three_class_pred"]==r["answer"] for r in tri]),
                "newline_ce":sum(r["gold_newline_ce"] for r in items)/len(items),
                "eos_after_newline_ce":sum(r["gold_eos_after_newline_ce"] for r in items)/len(items)}
    def rollup(key, items=records):
        buckets=defaultdict(list)
        for r in items:
            buckets[str(key(r))].append(r)
        return {k:metrics(v) for k,v in sorted(buckets.items())}
    grouped=defaultdict(dict)
    for r in records:
        grouped[r["group"]][(r["view"],r["slot"])]=r
    group_results=defaultdict(list)
    for members in grouped.values():
        row=next(iter(members.values()))
        flags={}
        def passed(keys):
            return all(members[k]["correct"] for k in keys)
        if pack == "paired":
            flags["both_views"] = passed([(v,"label") for v in ("base","rename")])
        else:
            for view in ("base","rename"):
                flags[f"all3_{view}"] = passed([(view,s) for s in TRIAD])
                flags[f"edge_flip_pair_{view}"] = passed([(view,s) for s in ("yes","flip")])
            flags["all3_both_views"] = passed([(v,s) for v in ("base","rename") for s in TRIAD])
            flags["all_bindings_both_views"] = passed([(v,s) for v in ("base","rename") for s in ("copy","subject","object")])
            flags["all14"] = passed(members)
        for k,v in flags.items():
            for bucket in ("all",f"hops={row['hops']}",f"style={row['style']}"):
                group_results[(bucket,k)].append(v)
    unique_copy = {r["question"]: r for r in records if r["slot"] == "copy"}
    confusion = defaultdict(Counter)
    for r in records:
        if r["three_class_ce"] is not None:
            generated = re.fullmatch(r"答案：(是|否|无法确定)。", r.get("raw") or "")
            label = generated.group(1) if generated and r["format_ok"] and r["finish_reason"] != "length" else "invalid"
            confusion[r["answer"]][label] += 1
    return {"all_rows":metrics(records),"by_hops":rollup(lambda r:r["hops"]),
            "by_slot":rollup(lambda r:r["slot"]),"by_view":rollup(lambda r:r["view"]),
            "by_style":rollup(lambda r:r["style"]),
            "by_style_slot":rollup(lambda r:f"{r['style']}/{r['slot']}"),
            "unique_copy_prompts":metrics(list(unique_copy.values())) if unique_copy else None,
            "strict_label_confusion":dict(confusion),
            "by_hops_slot":rollup(lambda r:f"{r['hops']}/{r['slot']}"),
            "by_gold_label":rollup(lambda r:r["answer"],[r for r in records if r["three_class_ce"] is not None]),
            "groups":{f"{b}/{k}":fraction(v) for (b,k),v in sorted(group_results.items())}}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ("model","persona","cases","out"):
        ap.add_argument("--"+key,type=Path,required=True)
    ap.add_argument("--tools",type=Path,default=Path(__file__).resolve().parents[1]/"tools")
    ap.add_argument("--pack",choices=("binding","paired"),default="binding")
    ap.add_argument("--device",default="cuda")
    ap.add_argument("--tokens",type=int,default=64)
    ap.add_argument("--batch-size",type=int,default=32)
    ap.add_argument("--groups-per-cell",type=int,default=0)
    ap.add_argument("--groups-file",type=Path,help="one exact group ID per line, e.g. exposure-audited scenes")
    ap.add_argument("--hops",default="")
    ap.add_argument("--strip-tag",action="store_true")
    ap.add_argument("--cpu-threads",type=int)
    args=ap.parse_args()
    if min(args.tokens,args.batch_size)<1 or args.groups_per_cell<0:
        ap.error("invalid budget")
    group_ids = None
    if args.groups_file:
        group_ids = set(args.groups_file.read_text(encoding="utf-8-sig").splitlines())
        if not group_ids or "" in group_ids:
            ap.error("empty group IDs")
    rows=load_rows(args.cases,args.pack,{int(x) for x in args.hops.split(",") if x},args.groups_per_cell,group_ids)
    sys.path.insert(0,str(args.tools))
    import torch
    import torch_gpt as tg
    import torch_train as training
    if args.cpu_threads:
        torch.set_num_threads(args.cpu_threads)
    cfg,vocab,flat=tg.read_checkpoint(args.model)
    model=tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    del flat
    model.eval()
    enc=tg.Encoder(vocab)
    prefix=training.PREFIX.format(**json.loads(args.persona.read_text(encoding="utf-8")))
    prompts=[]
    for r in rows:
        q=re.sub(r"^【[^】]+】","",r["question"]) if args.strip_tag else r["question"]
        ids=[tg.BOS]+enc.encode(prefix+"问："+q+"\n答：")
        if len(ids)+max(args.tokens,len(enc.encode(r["messages"][1]["content"]))+1)>cfg["context"]:
            raise ValueError(f"context exceeded: {r['id']}")
        prompts.append(ids)
    args.out.mkdir(parents=True,exist_ok=False)
    inputs={k:sha(v) for k,v in {"model":args.model,"cases":args.cases,"persona":args.persona,
            "script":Path(__file__),"torch_gpt":Path(tg.__file__),"torch_train":Path(training.__file__)}.items()}
    if args.groups_file:
        inputs["groups_file"]=sha(args.groups_file)
    policy={"pack":args.pack,"greedy":True,"tokens":args.tokens,"strip_tag":args.strip_tag,
            "groups_per_cell":args.groups_per_cell,"hops":args.hops,"batch_size":args.batch_size,
            "device":args.device,"torch_version":torch.__version__,"sha256":inputs}
    (args.out/"inputs.json").write_text(json.dumps(policy,indent=2)+"\n",encoding="utf-8")
    done=[]
    with (args.out/"raw.jsonl").open("w",encoding="utf-8",newline="\n") as f,torch.inference_mode():
        for i in range(0,len(rows),args.batch_size):
            sl=slice(i,i+args.batch_size)
            chunk=measure_chunk(torch,tg,model,enc,prompts[sl],rows[sl],args.tokens,args.device)
            for item in chunk:
                f.write(json.dumps(item,ensure_ascii=False,allow_nan=False)+"\n")
            done.extend(chunk)
            f.flush()
            if i//args.batch_size%20==0:
                print(f"scored={len(done)}/{len(rows)}",flush=True)
    summary=summarize(done,args.pack)
    summary["raw_sha256"]=sha(args.out/"raw.jsonl")
    (args.out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(summary["all_rows"],ensure_ascii=False,allow_nan=False),flush=True)


if __name__=="__main__":
    main()

