"""Offline direct/proof scoring for the information grounding control only."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import score_original_regression as protocol
import score_counterfactual as direct_protocol

CONTROL_MANIFEST="ef074763dc249eb887adf5a56eb6bd917cab472f735eddbd1de015c9b731abe7"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bind_source(source, manifest_path, report):
    if digest(manifest_path)!=CONTROL_MANIFEST:
        raise ValueError("requires frozen v2-grounded control manifest")
    manifest=json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    relative=source.resolve().relative_to(manifest_path.parent.resolve()).as_posix()
    entry=manifest["files"].get(relative)
    if not entry or entry.get("split") not in ("train","dev") or entry.get("format") not in ("direct","proof"):
        raise ValueError("requires declared train/dev format entry; holdout is not enabled")
    actual=digest(source)
    if actual!=entry["sha256"] or report.get("sha256",{}).get(report.get("cases"))!=actual or Path(report.get("cases","")).resolve()!=source.resolve():
        raise ValueError("source bytes or Go source hash/path mismatch")
    if report.get("answer_format")!=entry["format"]:
        raise ValueError("report format mismatch")
    rows=[json.loads(line) for line in source.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if entry["rows"]!=96 or len(rows)!=96 or any(r["split"]!=entry["split"] for r in rows) or collections.Counter(r["answer"] for r in rows)!={"是":32,"否":32,"无法确定":32}:
        raise ValueError("incomplete or unbalanced frozen control")
    for field in ("parent_id","counterfactual_group","group"):
        counts=collections.Counter(r[field] for r in rows)
        if len(counts)!=8 or set(counts.values())!={12}:raise ValueError("incomplete parent/connected groups")
    for fields,groups,per_group in ((("counterfactual_group","query_subject","query_object","question_negated"),32,3),(("counterfactual_group","semantic_scene"),24,4)):
        counts=collections.Counter(tuple(r[field] for field in fields) for r in rows)
        if len(counts)!=groups or set(counts.values())!={per_group}:raise ValueError("incomplete query/world groups")
    if sorted({r["parent_id"] for r in rows})!=manifest["buckets"][entry["split"]]["parent_ids"]:
        raise ValueError("parent inventory mismatch")
    return rows,entry,manifest


def summarize(rows, report):
    mode=report.get("answer_format")
    if mode not in ("direct","proof") or any(r["task"]!="information" or r["curriculum_step"]!=1 or r["answer"] not in ("是","否","无法确定") or r["answer_format"]!=mode for r in rows):
        raise ValueError("requires matching information-step1 protocol and canonical labels")
    results=protocol.validate(rows,report,mode)
    families={key:collections.defaultdict(list) for key in ("parents","queries","facts","connected","supports")}
    confusion=collections.defaultdict(collections.Counter)
    grounding=collections.defaultdict(lambda:[0,0])
    for row in rows:
        result=results[row["id"]];parent=row["counterfactual_group"]
        query=(row["query_subject"],row["query_object"],row.get("question_negated",False))
        families["parents"][parent].append(result)
        families["queries"][parent,query].append(result)
        families["facts"][parent,row["semantic_scene"]].append(result)
        families["connected"][row["group"]].append(result)
        depth=row.get("support_fact_count")
        families["supports"]["unknown" if depth is None else str(depth)].append(result)
        confusion[row["answer"]][result["predicted"] or "<invalid>"]+=1
        if mode=="proof":
            clauses=[fact for fact in row["facts"] if fact.startswith(row["query_subject"])]
            if len(clauses)!=1:raise ValueError("expected sole queried-person constraint")
            expected=clauses[0].removesuffix("。")
            target="推导："+expected+"；答案："+row["answer"]+"。"
            if row["messages"][1]["content"]!=target:
                raise ValueError("source is not the grounded supervision view")
            text=result["generated"]
            bounded=result["stop_reason"]=="stop" and text.startswith("推导：") and text.count("推导：")==1 and text.count("；答案：")==1 and text.count("答案：")==1 and not any(c in text for c in "\r\n")
            exact=bounded and text.split("；答案：",1)[0]=="推导："+expected
            for key,value in (("exact_related_fact",exact),("exact_fact_and_correct_answer",exact and result["correct"]),("gold="+row["answer"],exact)):
                grounding[key][0]+=int(value);grounding[key][1]+=1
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
    if mode=="proof":
        metrics["grounding"]=dict(grounding, note="literal relevant-fact generation with normal stop and unique boundaries; independent of final-answer format; not full deductive proof; all cases in denominator")
    return metrics


def main():
    parser=argparse.ArgumentParser()
    for field in ("cases","report","out","manifest"):parser.add_argument("--"+field,required=True,type=Path)
    args=parser.parse_args()
    if args.out.exists():raise ValueError("preserve existing score artifact")
    report=json.loads(args.report.read_text(encoding="utf-8-sig"))
    rows,entry,manifest=bind_source(args.cases,args.manifest,report)
    model=Path(report["model"])
    if report.get("random_baseline") is not False or report.get("sha256",{}).get(report["model"])!=digest(model):
        raise ValueError("model hash or evaluation mode mismatch")
    expected_config=dict(vocab_size=649,context=4096,dim=64,heads=4,layers=3,fused=True)
    if any(report.get("config",{}).get(k)!=v for k,v in expected_config.items()) or report["config"].get("alibi",False):
        raise ValueError("control model architecture mismatch")
    training=manifest["files"][f"curriculum/information-step1.train.{entry['format']}.jsonl"]["sha256"]
    if training not in report["sha256"].values() or manifest["files"]["persona.json"]["sha256"] not in report["sha256"].values():
        raise ValueError("training/persona evaluation inputs mismatch")
    result=summarize(rows,report)
    result.update(cases=str(args.cases),cases_sha256=digest(args.cases),predictions=str(args.report),predictions_sha256=digest(args.report),
                  model=report["model"],script_sha256=digest(Path(__file__)),
                  manifest=str(args.manifest),manifest_sha256=digest(args.manifest),split=entry["split"],expected_rows=96,
                  helper_sha256={Path(module.__file__).name:digest(Path(module.__file__)) for module in (protocol,direct_protocol)})
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
