"""Manifest-bound wrapper around the frozen logical-trace scoring kernel."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import score_logic_trace as kernel
import prepare_logic_trace as teacher
import score_original_regression as protocol
import score_counterfactual as direct_protocol

MANIFEST="235eccf1cbd67ba78a2108b681b92f5878b60df5b760802d49352bf17fbcda55"
KERNEL="f8a42ad41806efab01df8d44e4d84ef1e2748c7bac04e3bffcdaaf813d2456eb"


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def bind_source(source,manifest_path,report,arm):
    if arm not in ("small","wide") or digest(manifest_path)!=MANIFEST:raise ValueError("frozen coverage manifest and explicit arm required")
    manifest=json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    relative=source.resolve().relative_to(manifest_path.parent.resolve()).as_posix()
    entry=manifest["files"].get(relative)
    if not entry or entry.get("split") not in ("train","dev") or entry.get("format")!="proof":raise ValueError("declared train/dev source required, no holdout enabled")
    if entry["arm"] not in (arm,"common"):raise ValueError("training view and arm differ")
    actual=digest(source)
    if actual!=entry["sha256"] or report.get("answer_format")!="proof" or report.get("sha256",{}).get(report.get("cases"))!=actual or Path(report.get("cases","")).resolve()!=source.resolve():raise ValueError("source bytes/hash/path/protocol mismatch")
    training=manifest["files"][arm+"/train.proof.jsonl"]["sha256"]
    inputs=report.get("sha256",{})
    model_hash=inputs.get(report.get("model"))
    expected={actual,training,manifest["files"]["persona.json"]["sha256"],model_hash}
    if not isinstance(model_hash,str) or len(model_hash)!=64 or set(inputs.values())!=expected:raise ValueError("Go input hashes differ from declared arm/cases/model/persona")
    rows=[json.loads(x) for x in source.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
    n=entry["rows"]
    if n not in (96,384,768) or len(rows)!=n or len({r["id"] for r in rows})!=n or any(r["split"]!=entry["split"] for r in rows) or collections.Counter(r["answer"] for r in rows)!={"是":n//3,"否":n//3,"无法确定":n//3}:raise ValueError("incomplete source/labels")
    if dict(collections.Counter(r["counterfactual_group"] for r in rows))!=entry["counterfactual_group_counts"] or dict(collections.Counter(r["group"] for r in rows))!=entry["connected_group_counts"]:raise ValueError("group distribution mismatch")
    if sorted({r["parent_id"] for r in rows})!=entry["parent_ids"]:raise ValueError("parent IDs mismatch")
    for fields,groups,size in ((("counterfactual_group","query_subject","query_object","question_negated"),entry["query_groups"],3),(("counterfactual_group","semantic_scene"),entry["world_groups"],4)):
        counts=collections.Counter(tuple(r[field] for field in fields) for r in rows)
        if len(counts)!=groups or set(counts.values())!={size}:raise ValueError("incomplete query/world groups")
    return rows,entry,manifest


def main():
    parser=argparse.ArgumentParser()
    for field in ("cases","report","manifest","out"):parser.add_argument("--"+field,required=True,type=Path)
    parser.add_argument("--arm",required=True,choices=("small","wide"))
    args=parser.parse_args()
    if args.out.exists():raise ValueError("preserve existing score")
    if digest(Path(kernel.__file__))!=KERNEL:raise ValueError("frozen scoring kernel changed")
    report=json.loads(args.report.read_text(encoding="utf-8-sig"));rows,entry,manifest=bind_source(args.cases,args.manifest,report,args.arm)
    frozen_helpers={teacher:manifest["renderer_sha256"],protocol:"253f90f63fc68e241d75656f79e2742aeeb428b87bb1fed205c983b469e50a21",direct_protocol:"945dbe41efa64b5f63964b407c0fdf61da2ede29e5f12260f3e6b672317671cd"}
    if any(digest(Path(module.__file__))!=expected for module,expected in frozen_helpers.items()):raise ValueError("frozen renderer/parser helper changed")
    if report.get("random_baseline") is not False or report.get("sha256",{}).get(report["model"])!=digest(Path(report["model"])):raise ValueError("model hash/mode mismatch")
    config=dict(vocab_size=649,context=4096,dim=64,heads=4,layers=3,fused=True)
    if any(report.get("config",{}).get(k)!=v for k,v in config.items()) or report["config"].get("alibi",False):raise ValueError("control architecture mismatch")
    if manifest["files"]["persona.json"]["sha256"] not in report["sha256"].values():raise ValueError("persona input mismatch")
    score=kernel.summarize(rows,report,view="trace")
    score.update(arm=args.arm,cases=str(args.cases),cases_sha256=digest(args.cases),predictions=str(args.report),predictions_sha256=digest(args.report),model=report["model"],
                 manifest=str(args.manifest),manifest_sha256=digest(args.manifest),split=entry["split"],expected_rows=entry["rows"],script_sha256=digest(Path(__file__)),
                 helper_sha256={Path(module.__file__).name:digest(Path(module.__file__)) for module in (kernel,teacher,protocol,direct_protocol)})
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(score,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(score,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
