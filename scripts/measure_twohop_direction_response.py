"""Measure how editing one graph changes the odds of its two correct labels."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean, median
import sys


LABELS = ("是", "否", "无法确定")


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def measurements(rows):
    groups = defaultdict(dict)
    for row in rows:
        key = row["scene"], row["representation"], row["cell"]
        if row["world"] in groups[key]:
            raise ValueError("duplicate counterfactual world")
        groups[key][row["world"]] = row
    pairs = []
    for (scene, view, cell), worlds in groups.items():
        a, b = worlds["base"], worlds["cut"]
        if a["answer"] == b["answer"]:
            continue
        ga, gb = LABELS.index(a["answer"]), LABELS.index(b["answer"])
        before = a["label_logits"][gb] - a["label_logits"][ga]
        after = b["label_logits"][gb] - b["label_logits"][ga]
        pairs.append({"scene":scene, "view":view, "cell":cell, "kind":a["kind"],
                      "control":"direction" if a["direction_control"] else "rewire",
                      "from_id":a["id"], "to_id":b["id"], "from_gold":a["answer"], "to_gold":b["answer"],
                      "log_odds_change":after-before, "crosses_pair_boundary":before<0<after,
                      "same_strict_output":a["output_ids"]==b["output_ids"],
                      "both_strict_correct":a["correct"] and b["correct"]})
    if len(pairs)!=512 or len({r["scene"] for r in pairs})!=128:
        raise ValueError("full panel must have four answer-changing comparisons per scene")
    return pairs


def summarize(pairs):
    subgroups = defaultdict(list)
    for p in pairs:
        for key in ("all",p["control"],p["kind"],p["control"]+"/"+p["kind"]):
            subgroups[key].append(p)
    result = {}
    for key, group in subgroups.items():
        margins = [p["log_odds_change"] for p in group]
        scenes = defaultdict(list)
        for r in group:
            scenes[r["scene"]].append(r)
        result[key] = {"pairs":len(group),"scenes":len(scenes),"positive":sum(v>0 for v in margins),
                       "median":median(margins),"mean":mean(margins),
                       "crosses_pair_boundary":sum(p["crosses_pair_boundary"] for p in group),
                       "same_strict_output":sum(p["same_strict_output"] for p in group),
                       "both_strict_correct":sum(p["both_strict_correct"] for p in group),
                       "all_four_positive":sum(all(p["log_odds_change"]>0 for p in rs) for rs in scenes.values())}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("model","original","pack","tools","persona","out"):
        parser.add_argument("--"+key,type=Path,required=True)
    parser.add_argument("--device",choices=("cpu","cuda"),default="cuda")
    parser.add_argument("--cpu-threads",type=int,default=6)
    a = parser.parse_args()
    policy = read(a.original/"inputs.json")
    raw = a.original/"raw.jsonl"
    cases = a.pack/(policy["split"]+".jsonl")
    for key, path in (("model",a.model),("cases",cases),("persona",a.persona),("torch_gpt",a.tools/"torch_gpt.py"),
                      ("torch_train",a.tools/"torch_train.py")):
        if sha(path)!=policy[key]:
            raise ValueError("source differs from the native free-generation panel: "+key)
    if sha(raw)!=read(a.original/"summary.json")["raw_sha256"]:
        raise ValueError("free-generation output changed")
    sources = {r["id"]:r for r in map(json.loads,cases.read_bytes().splitlines())}
    rows = list(map(json.loads,raw.read_bytes().splitlines()))
    if len(rows)!=1536 or set(sources)!={r["id"] for r in rows} or len(sources)!=len(rows):
        raise ValueError("wrong case membership")
    for row in rows:
        source=sources[row["id"]]
        if any(row[k]!=source[k] for k in ("question","answer","scene","representation","world","cell","direction_control","kind")):
            raise ValueError("source labels do not match the scored prompts")
    sys.path.insert(0,str(a.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    if a.device=="cpu":
        torch.set_num_threads(a.cpu_threads)
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    encoder=tg.Encoder(vocab)
    options=[encoder.encode(v)[0] for v in LABELS]
    prefix=tt.PREFIX.format(**read(a.persona))
    a.out.mkdir(parents=True,exist_ok=False)
    max_delta=0.
    with torch.inference_mode(), (a.out/"native-logits.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for i in range(0,len(rows),16):
            part=rows[i:i+16]
            prompts=[[tg.BOS]+encoder.encode(prefix+"问："+r["question"]+"\n答：答案：") for r in part]
            lengths=[len(p) for p in prompts]
            ids=torch.tensor([p+[tg.EOS]*(max(lengths)-len(p)) for p in prompts],device=a.device)
            scores=model(ids)[torch.arange(len(part),device=a.device),torch.tensor(lengths,device=a.device)-1][:,options].float()
            probs=scores.log_softmax(-1).cpu().tolist()
            for r, logits, logprobs in zip(part,scores.cpu().tolist(),probs):
                diff=abs(-logprobs[LABELS.index(r["answer"])]-r["three_class_ce"])
                max_delta=max(max_delta,diff)
                if diff>0.001:
                    raise ValueError(f"recomputed conditional CE differs for {r['id']}: {diff}")
                r["label_logits"]=logits
                f.write(json.dumps({"id":r["id"],"label_logits":logits},ensure_ascii=False)+"\n")
    pairs=measurements(rows)
    with (a.out/"pairs.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for pair in pairs:
            f.write(json.dumps(pair,ensure_ascii=False)+"\n")
    report={"inputs":policy,"free_raw_sha256":sha(raw),"scorer_sha256":sha(__file__),"device":a.device,
            "labels":LABELS,"max_ce_delta":max_delta,"summary":summarize(pairs),
            "pairs_sha256":sha(a.out/"pairs.jsonl"),"logits_sha256":sha(a.out/"native-logits.jsonl")}
    (a.out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(report["summary"]["all"],ensure_ascii=False))


if __name__=="__main__":
    main()
