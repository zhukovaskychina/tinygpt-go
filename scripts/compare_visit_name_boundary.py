"""Join S1024 and visit-1000 boundary predictions and verified logits for the identical 96 families."""
from collections import Counter,defaultdict
from pathlib import Path
from statistics import fmean

from compare_visit_mixed_name_errors import OUT,WEIGHTS
from prepare_small_query_triad import save
from verify_role_expansion import ROOT,read,records,require,sha


def panel(native,paired,model,cases):
    r=native/"dev-novel.raw.jsonl";p=paired/"pairs.jsonl";metadata=read(paired/"summary.json")
    require(metadata["model_sha256"]==WEIGHTS[model] and sha(p)==metadata["paired_raw_sha256"] and
            sha(r)==metadata["raw_scoring_sha256"]==read(native/"dev-novel.summary.json")["raw_sha256"],"wrong native pair evidence")
    raw={v["id"]:v for v in records(r)}
    require(raw.keys()==cases.keys() and len(raw)==4608,"incomplete original case join")
    for key,v in raw.items():
        require((v["question"],v["answer"])==(cases[key]["question"],cases[key]["answer"]) and
                v["correct"]==(v["gold_ids"][:-2]==v["output_ids"] and v["finish_reason"] in ("eos","newline")),"row token/termination mismatch")
    pairs={v["id"]:v for v in records(p)}
    require(len(pairs)==2304 and all(v["both_free"]==(raw[v["short_id"]]["correct"] and raw[v["long_id"]]["correct"])
             for v in pairs.values()),"paired score differs from raw")
    return pairs,dict(raw_sha256=sha(r),pairs_sha256=sha(p),max_teacher_ce_error=metadata["max_boundary_ce_abs_difference"],
                      native_stop_counts=dict(Counter(v["finish_reason"] for v in raw.values())))


def run():
    base=ROOT/"out/name-end-boundary-release-20261202-v1/S1024"
    cases={v["id"]:v for v in records(OUT/"boundary-pack/dev-novel.jsonl")}
    old,one=panel(base/"native-S1024",base/"boundary-S1024",0,cases)
    new,two=panel(OUT/"boundary-native-1000",OUT/"boundary-pairs-1000",1000,cases)
    require(old.keys()==new.keys(),"different pairs")
    orig91=ROOT/"out/name-end-boundary-independent-20261202-v1/clean-boundary-final/train-unexposed-91.txt"
    clean=set(orig91.read_text(encoding="utf8").splitlines())
    require(len(clean)==91,"incomplete conservative cohort")
    bins=defaultdict(list)
    for i,a in old.items():
        b=new[i]
        require(all(a[k]==b[k] for k in ("family","task","short_length","short_id","long_id","change")),"question pairing differs by model")
        for cohort in (("all96","historically-screened91") if a["family"] in clean else ("all96",)):
            for tags in (("all",),(a["change"],),(a["change"],a["task"]),(a["change"],str(a["short_length"])),
                         (a["change"],a["task"],str(a["short_length"]))):
                bins["/".join((cohort,*tags))].append((a,b))
    out={}
    for cell,rs in sorted(bins.items()):
        def summary(items):
            by=defaultdict(list)
            for v in items:by[v["family"]].append(v)
            obj=dict(short=sum(v["short_correct"] for v in items),long=sum(v["long_correct"] for v in items),
                both=sum(v["both_free"] for v in items),entire_family=sum(all(v["both_free"] for v in vs) for vs in by.values()))
            if all(v["change"]=="focus" for v in items):
                obj["period_to_extra_character_switch"]=sum(v["short_log_odds"]<0<v["long_log_odds"] for v in items)
                obj["mean_log_odds_change"]=fmean(v["log_odds_change"] for v in items)
            return obj
        out[cell]=dict(pairs=len(rs),families=len({v["family"] for v,_ in rs}),start=summary([v for v,_ in rs]),
                      end=summary([v for _,v in rs]),lost=sum(v["both_free"] and not w["both_free"] for v,w in rs),
                      gained=sum(w["both_free"] and not v["both_free"] for v,w in rs))
    report=OUT/"boundary-comparison.json"
    require(not report.exists(),"comparison already frozen")
    save(report,dict(start=one,end=two,case_sha256=sha(OUT/"boundary-pack/dev-novel.jsonl"),
                   screened_cohort_count=len(clean),screened_families_sha256=sha(orig91),verifier_sha256=sha(Path(__file__)),strata=out))
    print(sha(report),out["all96/all"],out["all96/focus/role/3"],out["all96/partner-control/role/3"],flush=True)


if __name__=="__main__":
    run()
