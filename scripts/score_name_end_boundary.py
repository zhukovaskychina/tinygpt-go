"""Measure native continuation versus punctuation when only the last source glyph changes."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean
import sys

from measure_twohop_direction_response import read, sha


def report(pairs):
    cells = defaultdict(list)
    for r in pairs:
        for key in ("all",r["task"],str(r["short_length"])+"-to-"+str(r["short_length"]+1)):
            cells[r["change"]+"/"+key].append(r)
    result = {}
    for key,rs in cells.items():
        scenes = defaultdict(list)
        for r in rs:
            scenes[r["family"]].append(r)
        obj = {"n":len(rs),"both_free":sum(r["both_free"] for r in rs),
               "short_correct":sum(r["short_correct"] for r in rs),"long_correct":sum(r["long_correct"] for r in rs),
               "families":len(scenes),"family_all_free":sum(all(r["both_free"] for r in same) for same in scenes.values())}
        if rs[0]["change"]=="focus":
            obj.update(positive=sum(r["log_odds_change"]>0 for r in rs),mean_log_odds_change=mean(r["log_odds_change"] for r in rs),
                       switches=sum(r["short_log_odds"]<0<r["long_log_odds"] for r in rs))
        result[key]=obj
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("pack","model","tools","native","out"):
        p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--device",choices=("cpu","cuda"),default="cuda")
    p.add_argument("--split",choices=("train","dev-novel"),default="dev-novel")
    a=p.parse_args()
    casefile=a.pack/(a.split+".jsonl")
    raw=a.native/(a.split+".raw.jsonl")
    manifest=read(a.pack/"manifest.json")
    native=read(a.native/"inputs.json")
    if (sha(a.model)!=native["model_sha256"] or sha(a.pack/"manifest.json")!=native["manifest"] or
            sha(casefile)!=manifest["files"][casefile.name]["sha256"] or sha(raw)!=read(a.native/(a.split+".summary.json"))["raw_sha256"]):
        raise ValueError("native case or model identity changed")
    cases={r["id"]:r for r in map(json.loads,casefile.read_bytes().splitlines())}
    rawrows={r["id"]:r for r in map(json.loads,raw.read_bytes().splitlines())}
    if cases.keys()!=rawrows.keys() or len(cases)!=manifest["files"][casefile.name]["rows"]:
        raise ValueError("native panel did not score every case")
    for k,r in cases.items():
        rr=rawrows[k]
        if (rr["question"]!=r["question"] or rr["answer"]!=r["answer"] or rr["correct"]!=
                (rr["output_ids"]==rr["gold_ids"][:-2] and rr["finish_reason"] in ("eos","newline"))):
            raise ValueError("invalid native strict response")
    sys.path.insert(0,str(a.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    for f,key in ((tg.__file__,"torch_gpt"),(tt.__file__,"torch_train"),(a.pack/"persona.json","persona")):
        if sha(f)!=native[key]:
            raise ValueError("native scoring inputs differ")
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    enc=tg.Encoder(vocab)
    prefix=tt.PREFIX.format(**read(a.pack/"persona.json"))
    groups=defaultdict(dict)
    for s in cases.values():
        groups[s["counterfactual_group"]][s["boundary_variant"]]=s
    scores, jobs = [], []
    for pairid,v in groups.items():
        lo,hi=v["short"],v["long"]
        if hi["boundary_focus"][:-1]!=lo["boundary_focus"] or hi["question"].replace(hi["boundary_focus"],lo["boundary_focus"])!=lo["question"]:
            raise ValueError("unmatched printed boundary pair")
        focus=lo["answer"]!=hi["answer"]
        gold=lo["boundary_focus"]
        gold_length=len(enc.encode(gold))
        if focus and (lo["answer"]!=gold or hi["answer"]!=hi["boundary_focus"] or gold_length!=len(gold)):
            raise ValueError("inconsistent gold at boundary")
        lr,hr=rawrows[lo["id"]],rawrows[hi["id"]]
        slot=lo["slot"]
        task="role" if slot in ("larger","smaller") else ("copy" if slot.startswith("copy") else "position")
        entry={"id":pairid,"family":lo["boundary_family"],"task":task,"short_length":len(gold),"short_id":lo["id"],"long_id":hi["id"],
               "change":"focus" if focus else "partner-control","short_correct":lr["correct"],"long_correct":hr["correct"],
               "both_free":lr["correct"] and hr["correct"]}
        scores.append(entry)
        if focus:
            for variant,row,native_row in (("short",lo,lr),("long",hi,hr)):
                ids=[tg.BOS]+enc.encode(prefix+"问："+row["question"]+"\n答：答案："+gold)
                reference=native_row["gold_token_ce"][native_row["answer_token_start"]+gold_length]
                jobs.append((entry,variant,ids,enc.encode(hi["boundary_focus"][-1])[0],reference))
    max_error=0.
    period=enc.encode("。")[0]
    with torch.inference_mode():
        for i in range(0,len(jobs),16):
            chunk=jobs[i:i+16]
            size=max(len(j[2]) for j in chunk)
            ids=torch.tensor([j[2]+[tg.EOS]*(size-len(j[2])) for j in chunk],device=a.device)
            indices=torch.tensor([len(j[2])-1 for j in chunk],device=a.device)
            logits=model(ids)[torch.arange(len(chunk),device=a.device),indices].float().log_softmax(-1).cpu()
            for row,(entry,variant,_,suffix,expected_ce) in zip(logits,chunk):
                error=abs(float(-row[period if variant=="short" else suffix])-expected_ce)
                max_error=max(max_error,error)
                if error>0.001:
                    raise ValueError(f"teacher-forced boundary CE differs by {error}")
                entry[variant+"_log_odds"]=float(row[suffix]-row[period])
    for r in scores:
        if r["change"]=="focus":
            r["log_odds_change"]=r["long_log_odds"]-r["short_log_odds"]
    a.out.mkdir(parents=True,exist_ok=False)
    path=a.out/"pairs.jsonl"
    with path.open("x",encoding="utf8",newline="\n") as f:
        for r in scores:
            f.write(json.dumps(r,ensure_ascii=False)+"\n")
    summary={"model_sha256":native["model_sha256"],"raw_scoring_sha256":sha(raw),"cases_sha256":sha(casefile),
             "script_sha256":sha(__file__),"paired_raw_sha256":sha(path),"max_boundary_ce_abs_difference":max_error,
             "metrics":report(scores)}
    (a.out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(summary["metrics"]["focus/role"]),flush=True)


if __name__=="__main__":
    main()
