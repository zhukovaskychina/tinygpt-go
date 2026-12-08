"""Recompute raw strict accuracy and direction-control statistics for the two evaluated ancestors."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import mean

from verify_role_expansion import records,read,require,sha


ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT/"out/twohop-paired-structure-k-v1/prior-model-results"
PACK=ROOT/"out/twohop-paired-structure-k-v2/extracted"
WEIGHTS={"G6k":"f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72",
         "I2k":"bde933f914c5e5dd26b85faccff997514586b8177c93e9b4623a83cc1a301bb6"}
LABELS=("是","否","无法确定")


def tally(rows):
    all12=defaultdict(list)
    conf=defaultdict(Counter)
    for r in rows:
        all12[r["scene"]].append(r["correct"])
        terminal=next((a for a in LABELS if r["raw"]=="答案："+a+"。" and r["finish_reason"] in ("newline","eos")),"other")
        conf[r["answer"]][terminal]+=1
    require(all(len(v)==12 for v in all12.values()),"partial entity graph")
    return {"rows":len(rows),"exact":sum(r["correct"] for r in rows),"scenes":len(all12),"all12":sum(all(v) for v in all12.values()),
            "strict_stop_format":sum(r["format_ok"] and r["finish_reason"] in ("eos","newline") for r in rows),
            "conditional_answer_CE":mean(r["three_class_ce"] for r in rows),
            "full_vocab_first_CE":mean(r["answer_token_ce"][0] for r in rows),"full_vocab_label_character_CE":mean(
                val for r in rows for val in r["answer_token_ce"]),"confusion":dict(conf)}


def parse_panel(folder,model,split):
    inp=read(folder/"inputs.json");summ=read(folder/"summary.json");raw=folder/"raw.jsonl"
    require(inp["model"]==WEIGHTS[model] and inp["cases"]==sha(PACK/(split+".jsonl")) and
            inp["full_panel"] and summ["full_panel"] and inp["tokens"]==32 and inp["batch_size"]==8 and
            inp["evaluator"]==sha(PACK/"eval_twohop_paired_structures.py") and sha(raw)==summ["raw_sha256"],"wrong panel receipt")
    source={r["id"]:r for r in records(PACK/(split+".jsonl"))};pred={};groups=defaultdict(list)
    for r in records(raw):
        ref=source[r["id"]]
        require(r["id"] not in pred and all(r[k]==ref[k] for k in ("scene","direction_control","blocker","answer","question","kind","edit","world","cell","representation")),
                "raw identity or gold differs")
        require(r["correct"] == (r["raw"]=="答案："+r["answer"]+"。" and r["finish_reason"] in ("eos","newline"))
                ==(r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline")),"actual text, token or stop mismatch")
        mode="direction" if r["direction_control"] else "rewire"
        for key in ("all",mode,"blocker/"+r["blocker"],r["kind"],r["kind"]+"/"+mode):groups[key].append(r)
        pred[r["id"]]=r
    require(pred.keys()==source.keys() and len(pred)==1536,"missing native predictions")
    result={}
    for label,vs in groups.items():
        data=tally(vs);official=summ["rows"][label]
        require(data["all12"]==summ["strict_groups"][label+"/all12"]["correct"] and
                data["exact"]==official["strict_exact_stop"]["correct"] and
                abs(data["conditional_answer_CE"]-official["mean_conditional_answer_CE"])<1e-8,"registered score disagrees")
        result[label]=data
    return pred,{"raw_sha256":sha(raw),"metrics":result}


def summarize(base,out):
    completion=read(base/"completion.json");pack_older=ROOT/"out/twohop-paired-structure-k-v1/extracted"
    result={"started_at":completion["started_at"],"finished_at":completion["finished_at"],"weights":WEIGHTS,"K2":{},"K1":{},"paired":{}}
    for split in ("fit","open"):
        both={}
        for model in WEIGHTS:
            key=model+"-"+split
            pred,summary=parse_panel(base/key,model,split);both[model]=pred
            require(summary["raw_sha256"]==completion["panels"][key]["raw_sha256"],"completion identity mismatch")
            result["K2"][key]=summary
            old=read(OLD/key/"summary.json");ri=read(OLD/key/"inputs.json")
            require(ri["model"]==WEIGHTS[model] and ri["cases"]==sha(pack_older/(split+".jsonl")) and
                    old["raw_sha256"]==sha(OLD/key/"raw.jsonl"),"old context changed")
            rr=old["rows"]["all"];result["K1"][key]={"raw_sha256":old["raw_sha256"],"all12":old["strict_groups"]["all/all12"],
                "strict":rr["strict_exact_stop"],"format":rr["strict_format_stop"],"conditional_CE":rr["mean_conditional_answer_CE"]}
        gl,ii=both["G6k"],both["I2k"]
        for mode in ("direction","rewire"):
            signatures=Counter(); changed=0
            for key,r in gl.items():
                if r["direction_control"]!=(mode=="direction"):continue
                signatures[f"{int(r['correct'])}/{int(ii[key]['correct'])}"]+=1
                changed+=r["raw"]!=ii[key]["raw"] or r["finish_reason"]!=ii[key]["finish_reason"]
            result["paired"][split+"/"+mode]={"G6k_correct/I2k_correct":dict(signatures),"generation_or_stop_changed":changed}
    with out.open("x",encoding="utf8",newline="\n") as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write("\n")
    print("verified",sha(out))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--results",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args();summarize(a.results,a.out)
