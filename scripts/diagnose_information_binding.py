"""Offline strata of already generated answers. No neural calls or runtime routing."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
from score_counterfactual import summarize


def analyze(rows, report):
    checked = summarize(rows, report)
    if any(r["task"] != "information" or r["curriculum_step"] != 1 for r in rows):
        raise ValueError("this diagnostic is specific to information step1")
    results = {r["case"]["id"]: r for r in report["results"]}
    strata = collections.defaultdict(lambda: dict(correct=0, total=0, predicted=collections.Counter()))
    for row in rows:
        result = results[row["id"]]
        indices = [i for i, fact in enumerate(row["facts"]) if fact.startswith(row["query_subject"])]
        if len(indices) != 1:
            raise ValueError("expected exactly one queried-person fact")
        index = indices[0]
        own_fact = row["facts"][index]
        kind = "or" if "或" in own_fact else "not" if "不在" in own_fact else "in"
        elsewhere = any(row["query_object"] in f for i, f in enumerate(row["facts"]) if i != index)
        keys = [f"facts={len(row['facts'])}", f"target_position={index+1}/{len(row['facts'])}",
                f"kind={kind};negated={row['question_negated']};gold={row['answer']}"]
        if kind == "in" and not row["question_negated"]:
            keys.append(f"positive_known;query_place_in_other_facts={elsewhere};gold={row['answer']}")
        for key in keys:
            bucket = strata[key]
            bucket["total"] += 1
            bucket["correct"] += int(result["correct"])
            bucket["predicted"][result["predicted"] or "<invalid>"] += 1
    return dict(overall=checked["accuracy"], note="descriptive overlapping strata, not new test cases; no held data or runtime solver",
                strata={key: dict(value, predicted=dict(value["predicted"])) for key, value in sorted(strata.items())})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    source, prediction, out = map(Path, (args.cases, args.report, args.out))
    if out.exists():
        raise ValueError("preserve existing diagnostic")
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    report = json.loads(prediction.read_text(encoding="utf-8-sig"))
    diagnostic = analyze(rows, report)
    diagnostic.update(source=str(source), source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                      predictions=str(prediction), predictions_sha256=hashlib.sha256(prediction.read_bytes()).hexdigest())
    out.write_text(json.dumps(diagnostic, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(diagnostic, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
