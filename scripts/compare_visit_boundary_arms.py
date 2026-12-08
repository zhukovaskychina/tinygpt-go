"""Compare matched per-visit optimizer doses, using native boundary pairs and the 17 signed gates."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from run_visit_name_boundary_gate import read
from visit_name_boundary_loss import require, sha


def measure(root, step, paired):
    reg=read(root/"inputs.json")
    gate=root/"evaluations"/f"step-{step}"
    visit=read(gate/"visit-gate.json")
    basic=read(gate/"report.json")
    weight=visit["identity"]["checkpoint_sha256"]
    require(basic["step"]==step and basic["checkpoint_sha256"]==weight and visit["k_report_sha256"]==sha(gate/"report.json"),
            "wrong dose or incomplete signed gates")
    if paired is None:
        d=root/"name-ending-gates"/f"step-{step}"
        completed=sorted(d.glob("attempt-*/complete.json"))
        require(len(completed)==1,"provide a completed boundary gate for this dose")
        paired=completed[0].parent/"paired"
    info=read(paired/"summary.json")
    require(info["model_sha256"]==weight and info["paired_raw_sha256"]==sha(paired/"pairs.jsonl"),"boundary evidence and checkpoint disagree")
    pairs={}
    families=defaultdict(list)
    for r in map(json.loads,(paired/"pairs.jsonl").read_bytes().splitlines()):
        require(r["id"] not in pairs,"duplicated pair")
        pairs[r["id"]]=r
        families[r["family"]].append(r["both_free"])
    require(len(families)==96 and len(pairs)==2304 and all(len(v)==24 for v in families.values()),"incomplete 96-family gate")
    metrics={"all48":[sum(all(x) for x in families.values()),96]}
    collect=defaultdict(list)
    for r in pairs.values():
        collect[f"{r['change']}/{r['task']}/{r['short_length']}"].append(r["both_free"])
    metrics.update({k:[sum(v),len(v)] for k,v in collect.items()})
    for k,v in basic["matrix"].items():
        metrics["matrix/"+k]=[v["cases_correct"],v["cases"]]
    for k,v in basic["expanded_names"]["metrics"].items():
        if k.startswith("mixed-length/dev-novel/"):
            metrics[k]=[v["correct"],v["n"]]
    metrics["paired-open/all12"]=[basic["paired"]["open"]["all12"],basic["paired"]["open"]["n"]]
    h2=basic["independent_h2"]["h2/all24-both-cohorts"]
    metrics["degree-h2/all24"]=[h2["correct"],h2["n"]]
    for name in ("all12","fixed_query_all3","rows","format_and_stop"):
        metrics["small-open/"+name]=visit["panels"]["small-open"][name]
    ck="candidate.json" if step==6000 else f"candidate.step{step}.json"
    side=read(root/"train"/(ck+".meta.json")) if step else {}
    if step:
        require(side["checkpoint_sha256"]==weight,"wrong optimizer trace")
    return (reg,side,info,metrics,pairs,visit)


def compare(control,candidate,step,old_pairs=None,new_pairs=None):
    a,b=[measure(root,step,p) for root,p in ((control,old_pairs),(candidate,new_pairs))]
    for k in ("parent","source_sha256","teacher_sha256","original_triad_sha256","visit_files"):
        require(a[0][k]==b[0][k],"unmatched run registration: "+k)
    require(a[0]["extra_objective"]==0 and b[0]["extra_objective"]==.25 and b[0].get("schema")=="per-visit-name-end-next-token-v1",
            "expected per-visit zero and boundary-only arms")
    if step:
        for k in ("draw_hashes","logical_draw_hashes","teacher_total_tokens","source_rows_consumed","scene_visits"):
            require(a[1][k]==b[1][k],"unmatched optimizer draw: "+k)
    require(a[2]["cases_sha256"]==b[2]["cases_sha256"] and a[4].keys()==b[4].keys(),"different open cases")
    differences={}
    for k,(x,n) in a[3].items():
        y,m=b[3][k]
        require(n==m,"wrong denominator: "+k)
        differences[k]=dict(zero=x,candidate=y,n=n,delta_pp=100*(y-x)/n)
    guard_names=[k for k in differences if k.startswith(("matrix/","mixed-length/dev-novel/","small-open/","paired-open/","degree-h2/","partner-control/"))]
    failures=[k for k in guard_names if differences[k]["delta_pp"] < -5]
    up=down=0
    for k,first in a[4].items():
        second=b[4][k]
        require([first[x] for x in ("short_id","long_id","task","change","family")]==
                [second[x] for x in ("short_id","long_id","task","change","family")],"changed paired row")
        if first["task"]=="copy" and first["change"]=="focus" and first["short_length"]==3:
            down+=first["both_free"] and not second["both_free"]
            up+=second["both_free"] and not first["both_free"]
    primary=differences["focus/copy/3"]
    return dict(step=step,primary_gained=up,primary_lost=down,metrics=differences,
                old_governance_failures=b[5]["hard_failures"],matched_more_than_5pp_loss=failures,
                primary_descriptive_pass=primary["candidate"]>primary["zero"] and differences["all48"]["delta_pp"]>=0
                   and not failures and not b[5]["hard_failures"],raw_sha256=[z[2]["paired_raw_sha256"] for z in (a,b)],
                open_small_three_class_ce=[z[5]["panels"]["small-open"]["conditional_ce"] for z in (a,b)],
                open_small_full_vocab_first_ce=[z[5]["panels"]["small-open"]["first_full_vocab_ce"] for z in (a,b)])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("control","candidate","out"):
        p.add_argument("--"+name,type=Path,required=True)
    for name in ("control-pairs","candidate-pairs"):
        p.add_argument("--"+name,type=Path)
    p.add_argument("--step",type=int,choices=(0,256,1000,3000,6000),required=True)
    a=p.parse_args()
    result=compare(a.control,a.candidate,a.step,a.control_pairs,a.candidate_pairs)
    with a.out.open("x",encoding="utf8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
