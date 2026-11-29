"""Offline logical-step diagnostics, never an inference-time answer generator."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import prepare_logic_trace as teacher
import score_original_regression as protocol
import score_counterfactual as direct_protocol

CONTROL_MANIFESTS={
    "ef074763dc249eb887adf5a56eb6bd917cab472f735eddbd1de015c9b731abe7":"fact",
    "f26fa8e758e14cfa46b14fac916e2d11433460be71ee03ed9627197ccbce91ff":"trace",
}


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def extract_fields(text,stop,view="trace"):
    if view not in ("fact","trace"):raise ValueError("unknown supervision view")
    values={key:None for key in (("fact",) if view=="fact" else ("fact","place","comparison","negated"))}
    if stop!="stop":return values
    # The first final-answer boundary ends the rationale. Malformed final text
    # must not erase already completed, locally delimited component fields.
    reason,separator,_=text.partition("；答案：")
    if view=="fact":
        if separator and reason.startswith("推导：") and reason.count("推导：")==1:
            values["fact"]=reason.removeprefix("推导：")
        return values
    for key,start,end in (("fact","推导：","，问地："),("place","，问地：","，比："),("comparison","，比：","，否定：")):
        if key=="fact" and not reason.startswith("推导："):continue
        if reason.count(start)==1 and reason.count(end)==1:
            left=reason.index(start)+len(start);right=reason.index(end)
            if left<=right:values[key]=reason[left:right]
    if separator and reason.count("，否定：")==1:
        values["negated"]=reason.split("，否定：",1)[1]
    return values


def summarize(rows,report,view="trace"):
    if report.get("answer_format")!="proof" or any(r["task"]!="information" or r["curriculum_step"]!=1 or r["answer_format"]!="proof" for r in rows):
        raise ValueError("requires information-step1 proof control")
    results=protocol.validate(rows,report,"proof")
    families={key:collections.defaultdict(list) for key in ("parents","queries","facts","connected","supports")}
    confusion=collections.defaultdict(collections.Counter)
    components=collections.defaultdict(lambda:[0,0]);faithful_parents=collections.defaultdict(list)
    components["combination_consistent_with_generated_bits"]=[0,0]
    components["correct_given_gold_comparison_and_negation"]=[0,0]
    by_gold=collections.defaultdict(lambda:collections.defaultdict(lambda:[0,0]))
    for row in rows:
        result=results[row["id"]];parent=row["counterfactual_group"]
        families["parents"][parent].append(result)
        families["queries"][parent,row["query_subject"],row["query_object"],row["question_negated"]].append(result)
        families["facts"][parent,row["semantic_scene"]].append(result)
        families["connected"][row["group"]].append(result)
        depth=row.get("support_fact_count")
        families["supports"]["unknown" if depth is None else str(depth)].append(result)
        confusion[row["answer"]][result["predicted"] or "<invalid>"]+=1
        expected=teacher.trace_fields(row)
        target=teacher.render_trace(row) if view=="trace" else "推导："+expected["fact"]+"；答案："+row["answer"]+"。"
        if row["messages"][1]["content"]!=target:raise ValueError("source supervision annotation mismatch")
        generated=extract_fields(result["generated"],result["stop_reason"],view)
        exact={key:generated[key]==expected[key] for key in generated}
        measurements=dict(exact,all_fields=all(exact.values()),
                          all_fields_and_answer=all(exact.values()) and result["correct"],
                          fact_and_answer=exact["fact"] and result["correct"])
        for key,value in measurements.items():
            components[key][0]+=int(value);components[key][1]+=1
            by_gold[row["answer"]][key][0]+=int(value);by_gold[row["answer"]][key][1]+=1
        faithful_parents[parent].append(measurements["all_fields_and_answer"])
        if view=="trace" and generated["comparison"] in ("是","否","无") and generated["negated"] in ("是","否"):
            consistent=teacher.combine(generated["comparison"],generated["negated"])==result["predicted"]
            components["combination_consistent_with_generated_bits"][0]+=int(consistent)
            components["combination_consistent_with_generated_bits"][1]+=1
        if exact.get("comparison") and exact.get("negated"):
            components["correct_given_gold_comparison_and_negation"][0]+=int(result["correct"])
            components["correct_given_gold_comparison_and_negation"][1]+=1
    all_correct=lambda groups:[sum(all(r["correct"] for r in values) for values in groups.values()),len(groups)]
    metrics=dict(accuracy=[sum(r["correct"] for r in results.values()),len(rows)],
                 valid_fields=sum(bool(r["predicted"]) for r in results.values()),
                 valid_class_fields=sum(r["predicted"] in ("是","否","无法确定") for r in results.values()),
                 complete_parent_cohorts=all_correct(families["parents"]),
                 same_query_different_facts_all_correct=all_correct(families["queries"]),
                 same_facts_different_queries_all_correct=all_correct(families["facts"]),
                 connected_source_groups_all_correct=all_correct(families["connected"]),
                 minimum_support={depth:[sum(r["correct"] for r in values),len(values)] for depth,values in families["supports"].items()},
                 confusion={gold:dict(counts) for gold,counts in confusion.items()})
    metrics["trace"]=dict(components)
    metrics["trace"].update(view=view,fully_correct_parent_cohorts=[sum(all(v) for v in faithful_parents.values()),len(faithful_parents)],
                            by_gold={gold:dict(values) for gold,values in by_gold.items()},
                            note="normal stop and unique local boundaries; components independent of final format; bit consistency is not source semantic accuracy; no answers repaired")
    return metrics


def bind_source(source,manifest_path,report):
    if digest(manifest_path) not in CONTROL_MANIFESTS:raise ValueError("requires frozen fact/trace control manifest")
    manifest=json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    relative=source.resolve().relative_to(manifest_path.parent.resolve()).as_posix()
    entry=manifest["files"].get(relative)
    if not entry or entry.get("split") not in ("train","dev") or entry.get("format")!="proof":raise ValueError("declared train/dev proof view required, no holdout enabled")
    if report.get("answer_format")!="proof":raise ValueError("report protocol mismatch")
    actual=digest(source)
    if actual!=entry["sha256"] or report.get("sha256",{}).get(report.get("cases"))!=actual or Path(report.get("cases","")).resolve()!=source.resolve():raise ValueError("source hash/path mismatch")
    rows=[json.loads(x) for x in source.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
    if entry["rows"]!=96 or len(rows)!=96 or any(r["split"]!=entry["split"] for r in rows) or collections.Counter(r["answer"] for r in rows)!={"是":32,"否":32,"无法确定":32}:raise ValueError("incomplete control")
    for field in ("parent_id","counterfactual_group","group"):
        counts=collections.Counter(r[field] for r in rows)
        if len(counts)!=8 or set(counts.values())!={12}:raise ValueError("incomplete parent/source groups")
    for fields,n,k in ((("counterfactual_group","query_subject","query_object","question_negated"),32,3),(("counterfactual_group","semantic_scene"),24,4)):
        counts=collections.Counter(tuple(r[field] for field in fields) for r in rows)
        if len(counts)!=n or set(counts.values())!={k}:raise ValueError("incomplete query/world groups")
    if sorted({r["parent_id"] for r in rows})!=manifest["buckets"][entry["split"]]["parent_ids"]:raise ValueError("parent inventory mismatch")
    return rows,entry,manifest


def main():
    parser=argparse.ArgumentParser()
    for key in ("cases","report","manifest","out"):parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():raise ValueError("preserve existing score")
    report=json.loads(args.report.read_text(encoding="utf-8-sig"))
    rows,entry,manifest=bind_source(args.cases,args.manifest,report)
    if report.get("random_baseline") is not False or report.get("sha256",{}).get(report["model"])!=digest(Path(report["model"])):raise ValueError("model hash/mode mismatch")
    config=dict(vocab_size=649,context=4096,dim=64,heads=4,layers=3,fused=True)
    if any(report.get("config",{}).get(k)!=v for k,v in config.items()) or report["config"].get("alibi",False):raise ValueError("control architecture mismatch")
    training=manifest["files"]["curriculum/information-step1.train.proof.jsonl"]["sha256"]
    if training not in report["sha256"].values() or manifest["files"]["persona.json"]["sha256"] not in report["sha256"].values():raise ValueError("training/persona input mismatch")
    view=CONTROL_MANIFESTS[digest(args.manifest)]
    score=summarize(rows,report,view)
    score.update(cases=str(args.cases),cases_sha256=digest(args.cases),predictions=str(args.report),predictions_sha256=digest(args.report),model=report["model"],
                 manifest=str(args.manifest),manifest_sha256=digest(args.manifest),annotation_view=view,split=entry["split"],expected_rows=96,script_sha256=digest(Path(__file__)),
                 helper_sha256={Path(module.__file__).name:digest(Path(module.__file__)) for module in (teacher,protocol,direct_protocol)})
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(score,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(score,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
