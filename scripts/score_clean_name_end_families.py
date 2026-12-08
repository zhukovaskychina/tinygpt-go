"""Independently join immutable native outputs and boundary logits on the conservative opened cohort."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean

from audit_name_end_boundary import BOUND, RELEASE
from verify_role_expansion import read,records,require,sha

WEIGHTS={"G6k":"f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72",
         "I2k":"bde933f914c5e5dd26b85faccff997514586b8177c93e9b4623a83cc1a301bb6",
         "S512":"fccaf4a0eeb496eb86b06b24eaee1199fcd6e7ed327e97a4046620680cdc6a13",
         "S1024":"8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b"}


def scores(rows):
    groups=defaultdict(list)
    for r in rows:groups[r["family"]].append(r)
    obj={"pairs":len(rows),"short":sum(r["sok"] for r in rows),"long":sum(r["lok"] for r in rows),
         "both":sum(r["sok"] and r["lok"] for r in rows),"families":len(groups),
         "all_pairs_per_family":sum(all(r["sok"] and r["lok"] for r in v) for v in groups.values()),
         "strict_format_stop_rows":sum(r["format"] for r in rows),
         "gold_last_char_CE_short":mean(r["last_ce_s"] for r in rows),"gold_last_char_CE_long":mean(r["last_ce_l"] for r in rows)}
    if all(r["change"]=="focus" for r in rows):
        obj.update(short_gold_period_CE=mean(r["period_ce_s"] for r in rows),positive_change=sum(r["delta"]>0 for r in rows),
                   switches=sum(r["switch"] for r in rows),mean_suffix_vs_period_log_odds_delta=mean(r["delta"] for r in rows))
    return obj


def score(audit,output):
    f=BOUND/"dev-novel.jsonl";cases={r["id"]:r for r in records(f)}
    require(sha(RELEASE/"S1024-scores.tar.xz")=="d30029216e7d076373c655d0e6a2ed654c4d7b96d4101d3d155d5486cf5e032f",
            "wrong selected S1024 result archive")
    exposure=read(audit)["historical_open_term_exposure_by_word"]
    identified={r["boundary_family"]:r["boundary_focus"] for r in cases.values() if r["boundary_variant"]=="short"}
    bad={family for family,n in identified.items() if n in exposure}
    clean=set(identified)-bad
    require(len(clean)==91 and all(len(identified[g])==2 for g in bad),"unexpected exposure cohorts")
    results={}
    for label,weight in WEIGHTS.items():
        native=RELEASE/label/("native-"+label) if label.startswith("S") else RELEASE/"scores/native"/label
        pair=RELEASE/label/("boundary-"+label) if label.startswith("S") else RELEASE/"scores/boundary-scores"/label
        rs=native/"dev-novel.raw.jsonl";ps=pair/"pairs.jsonl"
        ni=read(native/"inputs.json");q=read(pair/"summary.json")
        require(ni["model_sha256"]==q["model_sha256"]==weight and q["cases_sha256"]==sha(f) and
                ni["source_files"]["dev-novel"]==sha(f) and q["paired_raw_sha256"]==sha(ps) and
                q["raw_scoring_sha256"]==sha(rs)==read(native/"dev-novel.summary.json")["raw_sha256"],"model or source mismatch")
        raw={r["id"]:r for r in records(rs)}
        require(len(raw)==len(cases)==4608 and raw.keys()==cases.keys(),"incomplete native outputs")
        for i,r in raw.items():
            s=cases[i];stopped=r["finish_reason"] in ("eos","newline")
            require(s["question"]==r["question"] and s["answer"]==r["answer"] and
                    r["correct"]==(r["output_ids"]==r["gold_ids"][:-2] and stopped)==(r["raw"]==s["messages"][1]["content"] and stopped),
                    "wrong raw join or stop")
        bins=defaultdict(list);keys=set()
        for o in records(ps):
            a,b=(raw[o[v+"_id"]] for v in ("short","long"))
            x,y=(cases[o[v+"_id"]] for v in ("short","long"))
            family=x["boundary_family"];width=len(x["boundary_focus"])
            require(x["counterfactual_group"]==y["counterfactual_group"]==o["id"] and family==y["boundary_family"]==o["family"] and
                    x["boundary_variant"]=="short" and y["boundary_variant"]=="long" and o["id"] not in keys,"wrong pair")
            keys.add(o["id"])
            changed=x["answer"]!=y["answer"];task="copy" if x["slot"].startswith("copy") else "role" if x["slot"] in ("larger","smaller") else "position"
            c="focus" if changed else "stable";w=f"{width}-to-{width+1}"
            require(o["task"]==task and changed==(o["change"]=="focus") and o["both_free"]==(a["correct"] and b["correct"]),"paired prediction differs")
            r={"family":family,"change":c,"sok":a["correct"],"lok":b["correct"],
               "format":sum(z["format_ok"] and z["finish_reason"] in ("eos","newline") for z in (a,b)),
               "last_ce_s":a["answer_token_ce"][-1],"last_ce_l":b["answer_token_ce"][-1],
               "period_ce_s":a["gold_token_ce"][a["answer_token_start"]+len(a["answer_token_ce"])]}
            if changed:
                r["delta"]=o["long_log_odds"]-o["short_log_odds"];r["switch"]=o["short_log_odds"]<0<o["long_log_odds"]
                require(abs(o["log_odds_change"]-r["delta"])<1e-8,"stored contrast inconsistent")
            for subset in ("all96","clean91" if family in clean else "historical5"):
                for key in ("all",w,c,c+"/"+w,c+"/"+task,c+"/"+w+"/"+task):
                    bins[subset+"/"+key].append(r)
        require(len(keys)==2304,"incomplete contrasts")
        results[label]={"weight_sha256":weight,"raw_sha256":sha(rs),"paired_sha256":sha(ps),"native_inputs_sha256":sha(native/"inputs.json"),
                        "max_legacy_teacher_ce_recheck_error":q["max_boundary_ce_abs_difference"],
                        "strata":{k:scores(v) for k,v in bins.items()}}
    output.mkdir(parents=True,exist_ok=False)
    for filename,subset in (("train-unexposed-91.txt",clean),("historically-exposed-5.txt",bad)):
        (output/filename).write_text("\n".join(sorted(subset))+"\n",encoding="utf8",newline="\n")
    report={"source_sha256":sha(Path(__file__)),"audit_sha256":sha(audit),"cases_sha256":sha(f),
            "clean_family_list_sha256":sha(output/"train-unexposed-91.txt"),"models":results}
    (output/"summary.json").write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+"\n").encode())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--audit",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();score(a.audit,a.out)
