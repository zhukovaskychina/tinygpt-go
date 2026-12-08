"""Join native G0 and K256 outputs and three-label logits on the same frozen graph edit."""
import argparse
from collections import Counter,defaultdict
import gzip
import json
import math
from pathlib import Path
from statistics import mean,median
import struct

from measure_twohop_direction_response import LABELS,measurements
from verify_role_expansion import ROOT,read,records,require,sha

BASE=ROOT/"out/ordinary-G-K256-answer-change-20261202-v1"
PACK=ROOT/"out/twohop-paired-structure-k-v2/extracted"
TRACE=ROOT/"out/ordinary-twohop-G-256-audit-20261202-v1"
G0_RAW=ROOT/"out/twohop-paired-structure-k-v2/ancestor-baselines/twohop-paired-K-v2-ancestor-baselines-20261202-v1"
G0_LOG=ROOT/"out/reasoning-expansion/clean-goal-20261201/twohop-answer-change-v1/G6k"
WEIGHTS={"G0":"f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72",
         "K256":"32234c66e61a10d4abecf2fa0a80d43e09905297898e3b0631188af08a82bbd8"}
SCORE="f081d12acdb00ba406e1a3a65bbf72c24bf4fafc3c78f493379a84c35208dafc"


def exposure():
    side=read(TRACE/"snapshot.json");prefix=TRACE/"prefix.bin";m=read(TRACE/"prefix.json")
    require(sha(prefix)==side["draw_sha256"]==m["draw_sha256"]=="185aa9971e4d3899c17a4013bd9b3d4526dc7dcf9de8616b3b60a7a339e4bf8a" and
            m["checkpoint_sha256"]==WEIGHTS["K256"] and side["source_order"][0]=="graph","wrong ordinary-K trajectory")
    graph=list(records(PACK/"train.jsonl"));trace=list(struct.iter_unpack("<BI",prefix.read_bytes()))
    require(len(trace)==256*120,"wrong optimizer prefix length")
    draws=read(TRACE/"scene-draws.json");seen=Counter();selected=set()
    for step,entry in enumerate(draws):
        ids=[i for src,i in trace[step*120:(step+1)*120] if src==0]
        scenes=Counter(graph[i]["scene"] for i in ids);require(set(ids).isdisjoint(selected),"replayed graph individual")
        require(entry["step"]==step+1 and len(ids)==len(set(ids))==24 and set(scenes)==set(entry["scenes"]) and
                len(scenes)==2 and set(scenes.values())=={12},"unexpected actual graph sampling")
        seen.update(scenes);selected.update(ids)
    fit={r["scene"] for r in records(PACK/"fit.jsonl")};used=fit&set(seen)
    require(len(selected)==6144 and len(seen)==512 and len(used)==31 and len(fit-used)==97 and used==set(m["seen_fit"]),
            "incorrect fit strata")
    return used,{"trace_sha256":sha(prefix),"scene_order_sha256":sha(TRACE/"scene-draws.json"),"fit":len(fit),"fit_seen":sorted(used),
                 "fit_unseen":sorted(fit-used),"trained_graph_scenes":len(seen),"graph_rows":len(selected)}


def probabilities(logits):
    mx=max(logits);ev=[math.exp(x-mx) for x in logits];return [a/sum(ev) for a in ev]


def load_one(model,split,raw,extra):
    source=PACK/(split+".jsonl");official=read(raw/"summary.json");inputs=read(raw/"inputs.json");report=read(extra/"summary.json")
    require(inputs["model"]==WEIGHTS[model] and inputs["cases"]==sha(source) and report["inputs"]==inputs and
            report["scorer_sha256"]==SCORE and report["free_raw_sha256"]==official["raw_sha256"]==sha(raw/"raw.jsonl") and
            report["logits_sha256"]==sha(extra/"native-logits.jsonl") and report["pairs_sha256"]==sha(extra/"pairs.jsonl") and
            inputs["full_panel"] and inputs["tokens"]==32 and report["max_ce_delta"]<.001,"inconsistent native/logit receipt")
    rr={r["id"]:r for r in records(raw/"raw.jsonl")};gold={r["id"]:r for r in records(source)}
    ll={r["id"]:r["label_logits"] for r in records(extra/"native-logits.jsonl")}
    require(len(ll)==1536 and ll.keys()==rr.keys()==gold.keys(),"wrong panel identity")
    for i,r in rr.items():
        z=gold[i]
        require(r["question"]==z["question"] and r["answer"]==z["answer"] and
                r["correct"]==(r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline")) and
                abs(-math.log(probabilities(ll[i])[LABELS.index(r["answer"])])-r["three_class_ce"])<.001,"invalid native text or probabilities")
        r["label_logits"]=ll[i]
    given={(r["from_id"],r["to_id"]):r for r in records(extra/"pairs.jsonl")}
    out={}
    for p in measurements(rr.values()):
        a,b=rr[p["from_id"]],rr[p["to_id"]];key=(a["id"],b["id"])
        require(p==given[key],"measured pair differs")
        select=LABELS.index(p["to_gold"]);pi,pj=probabilities(ll[key[0]]),probabilities(ll[key[1]])
        p.update(P_to_before=pi[select],P_to_after=pj[select],delta_P_to=pj[select]-pi[select],
                 same_tokens_and_stop=bool(p["same_strict_output"] and a["finish_reason"]==b["finish_reason"]),
                 switched_full_three_way=(pi.index(max(pi))==LABELS.index(a["answer"]) and pj.index(max(pj))==select))
        out[key]=p
    require(len(out)==len(given)==512,"missing matched comparison")
    return out,{"raw_sha256":sha(raw/"raw.jsonl"),"logits_sha256":report["logits_sha256"],"pairs_sha256":report["pairs_sha256"],
                "max_ce_delta":report["max_ce_delta"],"device":report["device"],"full_all12":official["strict_groups"]["all/all12"]}


def metrics(xs):
    result={"pairs":len(xs),"scenes":len({a["scene"] for a,b in xs})}
    for pos,model in enumerate(("G0","K256")):
        items=[row[pos] for row in xs];by_scene=defaultdict(list)
        for x in items:by_scene[x["scene"]].append(x)
        d=[r["log_odds_change"] for r in items];p=[r["delta_P_to"] for r in items]
        group={k:sum(r[k] for r in items) for k in ("same_strict_output","same_tokens_and_stop","both_strict_correct","crosses_pair_boundary","switched_full_three_way")}
        group.update(mean_delta_conditional_p_to=mean(p),median_delta_conditional_p_to=median(p),p_to_increased=sum(v>0 for v in p),
                     p_to_increased_one_percentage_point=sum(v>=.01 for v in p),
                     p_to_decreased_one_percentage_point=sum(v<=-.01 for v in p),
                     mean_absolute_delta_conditional_p_to=mean(abs(v) for v in p),
                     mean_delta_log_odds=mean(d),median_delta_log_odds=median(d),log_odds_increased=sum(v>0 for v in d),
                     mean_p_to_before=mean(r["P_to_before"] for r in items),mean_p_to_after=mean(r["P_to_after"] for r in items),
                     all_four_pairs_strict=sum(all(x["both_strict_correct"] for x in rs) for rs in by_scene.values()))
        result[model]=group
    for k in ("both_strict_correct","same_strict_output","crosses_pair_boundary"):
        result[k+"_G0_K256"]=dict(Counter(f"{int(a[k])}/{int(b[k])}" for a,b in xs))
    result["mean_difference_in_delta_p_to"]=mean(b["delta_P_to"]-a["delta_P_to"] for a,b in xs)
    return result


def run(remote,dest):
    used,trace=exposure();report={"ancestry":WEIGHTS,"exposure":trace,"panels":{},"raw_receipts":{}}
    dest.mkdir(parents=True,exist_ok=False)
    annotation=dest/"same-query-model-comparisons.jsonl.gz"
    with gzip.GzipFile(filename=annotation,mode="xb",mtime=0) as out:
        for split in ("fit","open"):
            g,gr=load_one("G0",split,G0_RAW/("G6k-"+split),BASE/"G0-fit" if split=="fit" else G0_LOG)
            k,kr=load_one("K256",split,remote/("native-"+split),remote/("K256-"+split))
            require(k.keys()==g.keys(),"different graph changes");report["raw_receipts"][split]={"G0":gr,"K256":kr}
            groups=defaultdict(list)
            for key,a in g.items():
                b=k[key];co=a["control"];cat="seen" if a["scene"] in used else "unseen"
                require(all(a[t]==b[t] for t in ("scene","view","kind","cell","from_id","to_id","from_gold","to_gold","control")),"semantic comparison drift")
                proof_edit="lost-comparability" if a["to_gold"]=="无法确定" else "gained-comparability"
                buckets=["all",co,a["kind"],proof_edit,co+"/"+proof_edit]
                if split=="fit":buckets.extend((cat,cat+"/"+co))
                for bucket in buckets:groups[bucket].append((a,b))
                data={"split":split,"exposure":cat if split=="fit" else "opened","G0":a,"K256":b}
                out.write((json.dumps(data,ensure_ascii=False)+"\n").encode())
            report["panels"][split]={g:metrics(v) for g,v in groups.items()}
    require(report["panels"]["open"]["all"]["G0"]["same_strict_output"]==465 and report["panels"]["open"]["all"]["G0"]["both_strict_correct"]==6,
            "incorrect G0 reference")
    report.update(paired_predictions_sha256=sha(annotation),analyzer_sha256=sha(Path(__file__)))
    (dest/"summary.json").write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+"\n").encode())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--remote",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.remote,a.out)
