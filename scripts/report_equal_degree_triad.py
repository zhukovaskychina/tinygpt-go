"""Read finished native scores and report fixed-query, reordering and paired-weight movement."""
import argparse
from collections import Counter
from pathlib import Path
from itertools import product
import json
from statistics import fmean

from verify_role_expansion import read,records,require,sha
from score_equal_degree_triad import STAGES,REPS,WORLDS,CELLS


def load(p):
    m=read(p/"inputs.json")
    s=read(p/"summary.json")
    require(sha(p/"raw.jsonl")==s["raw_sha256"] and m["full_panel"] and s["full_panel"] and
            m["split"]=="open" and (s["scenes"],s["rows"])==(80,1440),"wrong or partial score")
    rows=list(records(p/"raw.jsonl"))
    return m,{r["id"]:r for r in rows},s["raw_sha256"]


def count(field,members):
    return dict(correct=sum(r[field] for r in members),n=len(members))


def case_groups(rows):
    groups={}
    for r in rows.values():
        groups.setdefault(r["scene"],{})[r["representation"],r["world"],r["cell"]]=r
    complete={}
    for scene,g in groups.items():
        require(set(g)==set(product(REPS,WORLDS,CELLS)),"incomplete scene")
        r0=next(iter(g.values()))
        state=dict(stage=r0["stage"],cohort=r0["cohort"],main12=all(g[k]["correct"] for k in product(REPS[:2],WORLDS,CELLS)),
                   sham12=all(g[k]["correct"] for k in product(("base","sham"),WORLDS,CELLS)))
        complete[scene]=state
    return groups,complete


def table(rows):
    groups,scenes=case_groups(rows)
    out={}
    for stage in ("all",*STAGES):
        for cohort in ("all","familiar","public_novel"):
            names=[s for s,r in scenes.items() if (stage=="all" or r["stage"]==stage) and (cohort=="all" or r["cohort"]==cohort)]
            primary=[groups[s][k] for s in names for k in product(REPS[:2],WORLDS,CELLS)]
            swaps=[(groups[s]["base",w,c],groups[s]["sham",w,c]) for s,w,c in product(names,WORLDS,CELLS)]
            triads=[[groups[s][rep,w,c] for w in WORLDS] for s,rep,c in product(names,REPS[:2],CELLS)]
            known=[(tri[0],tri[1]) for tri in triads]
            affected=[(tri[i],tri[2]) for tri in triads for i in (0,1)]
            ss=[scenes[s] for s in names]
            out[stage+"/"+cohort]=dict(primary_exact=count("correct",primary),primary_all12=count("main12",ss),
               order_control_all12=count("sham12",ss),triads_all3=dict(correct=sum(all(r["correct"] for r in tri) for tri in triads),n=len(triads)),
               positive_negative_both=dict(correct=sum(a["correct"] and b["correct"] for a,b in known),n=len(known)),
               known_unknown_both=dict(correct=sum(a["correct"] and b["correct"] for a,b in affected),n=len(affected)),
               all_three_outputs_identical=dict(count=sum(len({(tuple(r["output_ids"]),r["finish_reason"]) for r in tri})==1 for tri in triads),n=len(triads)),
               order_control_both=dict(correct=sum(a["correct"] and b["correct"] for a,b in swaps),n=len(swaps)),
               order_control_identical=dict(count=sum(a["output_ids"]==b["output_ids"] and a["finish_reason"]==b["finish_reason"] for a,b in swaps),n=len(swaps)),
               answer_CE=fmean(r["three_class_ce"] for r in primary),format_stop=sum(r["format_ok"] and r["finish_reason"] in ("eos","newline") for r in primary),
               strict_by_gold={k:dict(correct=sum(r["correct"] for r in primary if r["answer"]==k),n=sum(r["answer"]==k for r in primary)) for k in ("是","否","无法确定")},
               terminal_outputs=dict(Counter(r["terminal_answer"] or "(other)" for r in primary)))
    return out


def compare(a,b):
    require(a.keys()==b.keys(),"models scored different rows")
    counters={}
    for k,r in a.items():
        other=b[k]
        require(all(r[f]==other[f] for f in ("question","answer","world","representation","cohort","stage","id")),"different printed prompt")
        group=r["stage"]+"/"+r["cohort"]+"/"+("sham" if r["representation"]=="sham" else "main")
        counters.setdefault(group,Counter())["both" if r["correct"] and other["correct"] else "lost" if r["correct"] else
                                             "gained" if other["correct"] else "neither"]+=1
    return counters


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scores",type=Path,required=True)
    p.add_argument("--reference",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    manifest,r,digest=load(a.scores)
    result=dict(model=manifest["model"],cases=manifest["cases"],raw_sha256=digest,groups=table(r))
    if a.reference:
        oldm,old,oldraw=load(a.reference)
        require(oldm["cases"]==manifest["cases"] and oldm["persona"]==manifest["persona"] and oldm["scorer"]==manifest["scorer"],"panel contract differs")
        result.update(reference_model=oldm["model"],reference_raw_sha256=oldraw,paired_changes=compare(old,r))
    with a.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
        f.write("\n")


if __name__=="__main__":
    main()
