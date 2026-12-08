"""Join both weights' actual depth answers at each finished depth, preserving every original case."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from math import isfinite
from pathlib import Path
from statistics import fmean

from compare_depth_orientation_scores import CORE,inspect,OLD,DIR
from score_visit3000_depth_open_cpu import PARENT,OUT,LOCK,WEIGHT,read,sha,write


NAMES=("familiar","public_novel")


def counts(rows):
    per=defaultdict(list)
    for r in rows:per[r["scene"]].append(r)
    by=defaultdict(list)
    also=defaultdict(dict)
    for r in rows:
        by[(r["scene"],r["cohort"],r["arm"],r["world"])].append(r)
        also[(r["scene"],r["cohort"],r["arm"],r["cell"])][r["world"]]=r
    mix=Counter()
    for key,w in also.items():
        if not {"base","cut"}<=w.keys():continue
        a,b=w["base"],w["cut"]
        title="changed" if key[-1] in CORE else "stable"
        mix[title+"/total"]+=1
        mix[title+"/both"]+=int(a["correct"] and b["correct"])
        mix[title+"/same_free"]+=int(a["output_ids"]==b["output_ids"] and a["finish_reason"]==b["finish_reason"])
    return dict(n=len(rows),strict=sum(r["correct"] for r in rows),
                all_observed_rows_by_scene=[sum(all(r["correct"] for r in g) for g in per.values()),len(per)],
                scene_view_world_groups=[sum(all(r["correct"] for r in g) for g in by.values()),len(by)],
                format_stop=sum(r["format_ok"] and r["finish_reason"] in ("eos","newline") for r in rows),
                stops=dict(Counter(r["finish_reason"] for r in rows)),three_class_ce=fmean(r["three_class_ce"] for r in rows),
                first_full_vocab_ce=fmean(r["gold_token_ce"][r["answer_token_start"]] for r in rows),
                stop_newline_ce=fmean(r["gold_newline_ce"] for r in rows),
                stop_eos_after_newline_ce=fmean(r["gold_eos_after_newline_ce"] for r in rows),
                by_gold={a:{"n":len(rr),"strict":sum(r["correct"] for r in rr),"conditional_ce":fmean(r["three_class_ce"] for r in rr)}
                         for a in sorted({r["answer"] for r in rows}) if (rr:=[r for r in rows if r["answer"]==a])},
                native_world_pairs=dict(mix))


def run(h):
    lock=json.loads((PARENT/"selection.json").read_bytes())
    assert sha(PARENT/"selection.json")==LOCK
    output={}
    evidence={}
    for pack in ("tail","direction"):
        name=f"{pack}-h{h}";dest=OUT/name
        previous=PARENT/name
        sources=[]
        for folder in (previous,dest):
            raw=folder/"raw.jsonl.gz";meta=json.loads((folder/"summary.json").read_bytes())
            witness=sha(raw);assert witness==meta["raw_sha256"]
            sources.append((witness,read(raw)))
        want_input=json.loads((dest/"inputs.json").read_bytes())
        assert want_input["selection_sha256"]==LOCK and WEIGHT in want_input["sha256"].values()
        opts,figures=inspect(dest,OLD if pack=="tail" else DIR)
        old,new=[r for _,r in sources]
        assert len(old)==len(new)==768 and len({r["id"] for r in old})==768
        digest=hashlib.sha256()
        for a,b in zip(old,new,strict=True):
            assert all(a[k]==b[k] for k in ("id","scene","cohort","arm","world","cell","question","answer","gold_ids","answer_token_start"))
            for r in (a,b):
                assert r["correct"]==(r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline"))
                assert r["answer_token_ce"] and all(isfinite(v) and v>=0 for v in r["gold_token_ce"])
            digest.update(json.dumps([a["id"],a["question"],a["answer"]],ensure_ascii=False,separators=(",",":")).encode()+b"\n")
        assert digest.hexdigest()==lock["panels"][name]["rendered_rows_sha256"]
        evidence[name]=dict(S1024=sources[0][0],visit3000=sources[1][0],ordered_cases=digest.hexdigest())
        for who in (*NAMES,"both-cohorts"):
            def bins(rows):
                result=defaultdict(list)
                for r in rows:
                    if who!="both-cohorts" and r["cohort"]!=who:continue
                    for tag in ("all","arm/"+r["arm"],"world/"+r["world"],"cell/"+r["cell"]):result[tag].append(r)
                    if r["world"] in ("base","cut"):result["changed16" if r["cell"] in CORE else "stable8"].append(r)
                return result
            x,y=bins(old),bins(new)
            for k in sorted(x):
                a,b=x[k],y[k]
                node=dict(S=counts(a),visit=counts(b),gained=sum(not r["correct"] and s["correct"] for r,s in zip(a,b)),
                          lost=sum(r["correct"] and not s["correct"] for r,s in zip(a,b)))
                output[f"{pack}/{who}/{k}"]=node
                if who!="both-cohorts" and k=="all":
                    assert node["visit"]["all_observed_rows_by_scene"]==[figures[who]["all48"],8]
                if who!="both-cohorts" and k=="changed16":
                    assert node["visit"]["all_observed_rows_by_scene"]==[figures[who]["all16_changed"],8]
    report=OUT/f"same-questions-h{h}.json"
    data=dict(depth=h,selection_sha256=LOCK,scorer_sha256=sha(Path(__file__)),
              raw=evidence,comparison=output)
    if report.exists():assert json.loads(report.read_bytes())==data
    else:write(report,data)
    print("depth",h,"report_sha",sha(report),[(k,output[k]["S"]["strict"],output[k]["visit"]["strict"])
          for k in output if k in [f"{p}/{c}/all" for p in ("tail","direction") for c in NAMES]],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--depth",type=int,nargs="+",choices=range(3,10),default=list(range(3,10)))
    for h in parser.parse_args().depth:run(h)
