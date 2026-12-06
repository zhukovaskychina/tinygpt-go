#!/usr/bin/env python3
"""Compare multihop prompt structure per answer and check exact question overlaps."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from audit_multihop_answer import PREFIX, parse_question as parse_answer_question


def parse_question(question):
    # Historical probes also have unprefixed questions and numbered facts.
    if not question.startswith(PREFIX) and not question.startswith("【"):
        question = PREFIX + question
    return parse_answer_question(question, numbered=True)


def components(facts, qa, qb):
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while x != parent[x]:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in facts:
        parent[find(a)] = find(b)
    find(qa)
    find(qb)
    return len({find(x) for x in parent})


FEATURES = ("fact_count", "names_count", "components", "query_in_evidence")


def stats(path):
    labels = Counter()
    questions = set()
    by_label = defaultdict(lambda: {f: Counter() for f in FEATURES})
    rows = 0
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            rows += 1
            label, q = row["answer"], row["question"]
            if row["messages"][0] != {"role": "user", "content": q}:
                raise ValueError(f"{path}:{rows}: question differs from training prompt")
            labels[label] += 1
            questions.add(q)
            facts, qa, qb = parse_question(q)
            fact_names = {n for edge in facts for n in edge}
            s = by_label[label]
            s["fact_count"][len(facts)] += 1
            s["names_count"][len(fact_names | {qa, qb})] += 1
            s["components"][components(facts, qa, qb)] += 1
            s["query_in_evidence"][(qa in fact_names) + (qb in fact_names)] += 1
    return {"path": str(path), "rows": rows, "labels": dict(labels),
            "by_label": dict(by_label), "questions": questions}


def tv(a, b):
    n, m = sum(a.values()), sum(b.values())
    return sum(abs(a.get(k, 0) / n - b.get(k, 0) / m) for k in set(a) | set(b)) / 2


def compare(train, evals, threshold):
    issues, comparisons = [], []
    for ds in [train, *evals]:
        if not ds["rows"] or set(ds["labels"]) != {"是", "否", "无法确定"}:
            issues.append(f"{ds['path']}: empty dataset or missing answer class")
        if len(ds["questions"]) != ds["rows"]:
            issues.append(f"{ds['path']}: duplicate questions")
    previous = [train]
    for ev in evals:
        overlap = {other["path"]: len(ev["questions"] & other["questions"]) for other in previous}
        if any(overlap.values()):
            issues.append(f"{ev['path']}: questions shared between splits: {overlap}")
        previous.append(ev)
        distances = {}
        for label in sorted(set(train["by_label"]) & set(ev["by_label"])):
            distances[label] = {}
            for feature in FEATURES:
                d = tv(train["by_label"][label][feature], ev["by_label"][label][feature])
                distances[label][feature] = round(d, 6)
                if d > threshold:
                    issues.append(f"{ev['path']}: {label} {feature} TV={d:.4f} > {threshold}")
        comparisons.append({"eval": ev["path"], "question_overlap": overlap, "tv_by_label": distances})
    return {"passed": not issues, "max_tv": threshold, "issues": issues,
            "structural_mismatches": len(issues), "comparisons": comparisons,
            "sets": [{k: v for k, v in ds.items() if k != "questions"} for ds in [train, *evals]]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--train", type=Path, required=True)
    ap.add_argument("--eval", type=Path, nargs="+", required=True)
    ap.add_argument("--max-tv", type=float, default=0.05)
    args = ap.parse_args()
    if not 0 <= args.max_tv <= 1:
        ap.error("--max-tv must be between 0 and 1")
    result = compare(stats(args.train), [stats(p) for p in args.eval], args.max_tv)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
