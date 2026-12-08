"""Retain original 12 gates and evaluate original, observed and open triads as separate populations."""
from collections import defaultdict
from contextlib import contextmanager
import copy
import json
from math import exp
from pathlib import Path
import shutil
from statistics import mean
from unittest.mock import patch

import run_anchored_graph_replay as serial
import run_small_graph_gate as baseline
import small_graph_k_evaluation as native_k
import visit_triad_course as visit


EXTRA={"small-fit","small-open","consumed-visit-fit","original-alias-2","original-alias-3"}
ALL=serial.PANELS|EXTRA


@contextmanager
def extra_members():
    original=serial.required_members
    with patch.object(serial,"required_members",lambda name:{"inputs.json","summary.json","raw.jsonl"} if name in EXTRA else original(name)):
        yield


def aggregate(path,cases,weight):
    identity=serial.load(path/"inputs.json");summary=serial.load(path/"summary.json")
    serial.require(identity["model"]==weight and identity["cases"]==serial.sha(cases) and identity["full_panel"] and
                   summary["raw_sha256"]==serial.sha(path/"raw.jsonl") and summary["full_panel"],"mismatched native triad evidence")
    with cases.open("rb") as f:source={q["id"]:q for q in map(json.loads,f)}
    groups=defaultdict(lambda:defaultdict(list));triples=defaultdict(list);strict=0;formatted=0;ces=[]
    with (path/"raw.jsonl").open("rb") as f:
        for r in map(json.loads,f):
            q=source.pop(r["id"])
            serial.require(all(q[k]==r[k] for k in ("question","answer","scene","representation","cell","world","stage")),"wrong native question")
            good=r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline")
            serial.require(good==r["correct"],"strict result disagrees with raw tokens")
            groups[q["layout"]][q["scene"]].append(good)
            triples[q["layout"],q["scene"],q["representation"],q["cell"]].append((q,r,good))
            strict+=good;formatted+=r["format_ok"] and r["finish_reason"] in ("eos","newline");ces.append(r["three_class_ce"])
    serial.require(not source and len(ces)==1440 and len(triples)==480 and sum(map(len,groups.values()))==120,"incomplete 120-scene panel")
    per_layout=defaultdict(list);all_three=0
    for (layout,_,_,_),data in triples.items():
        serial.require(len(data)==3 and len({q["question"].rsplit("。",1)[-1] for q,r,g in data})==1 and
                       {q["answer"] for q,r,g in data}=={"是","否","无法确定"},"query or gold changed across worlds")
        all_three+=all(good for q,r,good in data)
        per_layout[layout].append(100*(mean(exp(-r["three_class_ce"]) for q,r,good in data)-1/3))
    layouts={}
    for name,scenes in groups.items():
        serial.require(all(len(rows)==12 for rows in scenes.values()),"incomplete native scene")
        layouts[name]={"all12":[sum(all(rows) for rows in scenes.values()),len(scenes)],
                       "rows":[sum(sum(rows) for rows in scenes.values()),12*len(scenes)],
                       "fixed_query_above_constant_pp":mean(per_layout[name])}
    result={"all12":[sum(v["all12"][0] for v in layouts.values()),120],"fixed_query_all3":[all_three,480],
            "rows":[strict,len(ces)],"format_and_stop":[formatted,len(ces)],"conditional_ce":mean(ces),
            "first_full_vocab_ce":summary["rows"]["all"]["mean_full_vocab_first_answer_CE"],
            "fixed_query_above_constant_pp":mean(v for scores in per_layout.values() for v in scores),
            "layouts":layouts,"native_raw_sha256":summary["raw_sha256"]}
    serial.require(result["all12"][0]==summary["strict_groups"]["all/all12"]["correct"] and
                   all_three==summary["strict_groups"]["all/fixed-query/all3"]["correct"],"grouped native summary differs")
    return result


def combine_panels(records):
    def fraction(key):return [sum(r[key][n] for r in records) for n in (0,1)]
    def weighted(key):return sum(r[key]*r["rows"][1] for r in records)/sum(r["rows"][1] for r in records)
    layouts={}
    for k in {k for r in records for k in r["layouts"]}:
        cells=[r["layouts"][k] for r in records if k in r["layouts"]]
        n=sum(x["rows"][1] for x in cells)
        layouts[k]={"all12":[sum(x["all12"][j] for x in cells) for j in (0,1)],"rows":[sum(x["rows"][0] for x in cells),n],
                    "fixed_query_above_constant_pp":sum(x["fixed_query_above_constant_pp"]*x["rows"][1] for x in cells)/n}
    return {**{k:fraction(k) for k in ("all12","fixed_query_all3","rows","format_and_stop")},
            **{k:weighted(k) for k in ("conditional_ce","first_full_vocab_ce","fixed_query_above_constant_pp")},"layouts":layouts}


def checked_attempt(gate,identity,exposure,complete=False):
    if not gate.exists():return {}
    if list(gate.iterdir()):serial.require(serial.load(gate/"identity.json")==identity,"prior gate identity differs")
    receipts={p.parent.name:p.parent for p in gate.glob("*/completed.json")}
    serial.require(set(receipts)<=ALL,"unknown panel in previous gate")
    if identity["step"] and (receipts or (gate/"exposure.json").is_file()):
        serial.require(serial.load(gate/"exposure.json")==exposure,"prior gate exposure differs")
    for node in receipts.values():serial.checked_receipt(node)
    if complete:
        serial.require(set(receipts)==ALL,"incomplete registered gate")
        report=serial.load(gate/"visit-gate.json")
        core=serial.load(gate/"report.json")
        serial.require(all(core[k]==v for k,v in identity.items()) and report["hard_failures"]==core["hard_failures"] and
                       report["deployment"] is False and report["exposure"]==exposure and report.get("finished_at") and
                       report["small_report_sha256"]==serial.sha(gate/"small-graph-report.json"),"registered decisions differ")
        for tag in EXTRA:
            stamp=serial.load(receipts[tag]/"completed.json")
            serial.require(report["panels"][tag]["native_raw_sha256"]==stamp["outputs"]["raw.jsonl"],"wrong native study rows")
        serial.require(report["identity"]==identity and report["k_report_sha256"]==serial.sha(gate/"report.json") and
                       report["raw_receipts"]=={n:serial.sha(node/"completed.json") for n,node in receipts.items()},"final gate attestation differs")
    return receipts


def evaluate(a,h,gl,reg,kl,step,ck,side):
    roots=a.out/"gate-attempts"/f"step-{step}";roots.mkdir(parents=True,exist_ok=True)
    weights=serial.sha(ck)
    serial.require(side["checkpoint_sha256"]==weights,"wrong selected native model")
    identity={"step":step,"checkpoint_sha256":weights,"input_lock_sha256":serial.sha(a.out/"inputs.json")}
    exposure=visit.verify_prefix(a,reg,side,step,kl) if step else None
    canonical=a.out/"evaluations"/f"step-{step}"
    cache={}
    with extra_members():
        if canonical.is_symlink():
            serial.require(canonical.resolve().is_relative_to(roots.resolve()),"canonical gate points outside its immutable attempts")
            checked_attempt(canonical,identity,exposure,True)
            return serial.load(canonical/"visit-gate.json")
        for prior in sorted(roots.glob("attempt-*")):
            g=prior/"evaluations"/f"step-{step}"
            sources=checked_attempt(g,identity,exposure)
            for key,node in sources.items():
                if key in cache:serial.require(serial.load(node/"completed.json")["outputs"]==serial.load(cache[key]/"completed.json")["outputs"],"repeated panel differs")
                cache[key]=node
            if (g/"visit-gate.json").is_file():
                checked_attempt(g,identity,exposure,True)
                canonical.parent.mkdir(exist_ok=True)
                canonical.symlink_to(g.resolve(),target_is_directory=True)
                return serial.load(g/"visit-gate.json")
        root=roots/f"attempt-{1+len(list(roots.glob('attempt-*')))}";root.mkdir()
        tmp=copy.copy(a);tmp.out=root
        shutil.copyfile(a.out/"inputs.json",root/"inputs.json")
        if step:
            (root/"train").symlink_to((a.out/"train").resolve(),target_is_directory=True)
            zero=root/"evaluations/step-0";zero.mkdir(parents=True)
            shutil.copyfile(a.out/"evaluations/step-0/report.json",zero/"report.json")
        with serial.panel_memory_guard(h,a.memory_floor,a.memory_wait,cache),patch.object(native_k,"exposure",visit.verify_prefix):
            fail=baseline.score(tmp,h,gl,reg,kl,step,ck,side)
            gate=root/f"evaluations/step-{step}"
            extras={"consumed-visit-fit":a.visits,"original-alias-2":a.visits/"original-alias-2","original-alias-3":a.visits/"original-alias-3"}
            for tag,pack in extras.items():
                h.job(tmp,tag,[a.triad/"eval_small_query_triad.py","--model",ck,"--tools",a.a/"tools","--persona",a.persona,
                              "--pack",pack,"--split","fit","--tokens",32,"--batch-size",a.eval_batch,"--device",a.device],gate,h.RAW)
        panels={}
        targets={"small-fit":a.triad/"fit.jsonl","small-open":a.triad/"open.jsonl",**{n:p/"fit.jsonl" for n,p in extras.items()}}
        for node,source in targets.items():
            receipt=serial.checked_receipt(gate/node)
            panels[node]=aggregate(gate/node/receipt["attempt"],source,weights)
        panels["original-alias-all360"]=combine_panels([panels[n] for n in ("small-fit","original-alias-2","original-alias-3")])
        refs=checked_attempt(gate,identity,exposure)
        serial.require(set(refs)==ALL,"unscored panel in complete visit gate")
        semantics={"small-open":"unchanged public development set",
                   "small-fit":"original structures and wordings, never selected as physical graph training rows in this arm" if a.rename else "original training rows",
                   "consumed-visit-fit":("prospectively frozen first visits, no optimization yet" if not step else
                   "verified actual optimized first visits" if a.rename else "new name forms not consumed by original-name control")}
        data={"identity":identity,"hard_failures":fail,"panels":panels,"interpretation":semantics,"exposure":exposure,
              "k_report_sha256":serial.sha(gate/"report.json"),"small_report_sha256":serial.sha(gate/"small-graph-report.json"),"raw_receipts":{n:serial.sha(p/"completed.json") for n,p in refs.items()},
              "finished_at":h.now(),"deployment":False}
        serial.save(gate/"visit-gate.json",data)
        canonical.parent.mkdir(exist_ok=True)
        canonical.symlink_to(gate.resolve(),target_is_directory=True)
        return data
