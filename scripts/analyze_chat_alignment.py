#!/usr/bin/env python3
"""Align chat outputs across checkpoints and classify exact-match failures."""
from __future__ import annotations

import argparse
import difflib
import json
import re
from collections import Counter
from pathlib import Path

REFUSAL = ("没学过", "没学", "不会", "不懂", "不太懂", "不知道", "还没学", "没接触")


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text.strip())


def longest_common(a: str, b: str) -> str:
    matcher = difflib.SequenceMatcher(None, a, b)
    block = matcher.find_longest_match(0, len(a), 0, len(b))
    return a[block.a:block.a + block.size]


def classify(pred: str, gold: str) -> str:
    p, g = norm(pred), norm(gold)
    if p == g:
        return "exact"
    if not p:
        return "empty"
    if len(p) < len(g) * 0.5:
        return "short/early-stop"
    if p.rstrip("。！？!?") in g or g.rstrip("。！？!?") in p:
        return "containment"
    if any(marker in p for marker in REFUSAL) and any(marker in g for marker in REFUSAL):
        return "refusal_variation"
    common = longest_common(p, g)
    if len(common) >= 3:
        return "key_fragment_variation"
    if difflib.SequenceMatcher(None, p, g).ratio() >= 0.6:
        return "near_variation"
    return "content"


def load_preds(path: Path) -> list[str]:
    return [json.loads(line.split(" | ", 1)[1])[-1]
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.startswith("chat | ")]


def analyze(gold_rows: list[dict], outputs: dict[str, list[str]]) -> dict:
    gold = [row["messages"][-1]["content"] for row in gold_rows]
    result = {"rows": len(gold), "checkpoints": {}}
    for name, preds in outputs.items():
        if len(preds) != len(gold):
            raise ValueError(f"{name}: {len(preds)} predictions != {len(gold)} gold rows")
        counter = Counter(classify(p, g) for p, g in zip(preds, gold))
        result["checkpoints"][name] = dict(sorted(counter.items()))
    regressions = []
    for index, gold_row in enumerate(gold_rows):
        baseline = outputs["run1"][index]
        if norm(baseline) != norm(gold[index]):
            continue
        for name, preds in outputs.items():
            if name == "run1":
                continue
            if norm(preds[index]) != norm(gold[index]):
                regressions.append({
                    "index": index,
                    "question": gold_row["messages"][0]["content"],
                    "gold": gold[index],
                    "run1": baseline,
                    "candidate": preds[index],
                    "candidate_name": name,
                    "class": classify(preds[index], gold[index]),
                })
    result["run1_exact_candidate_miss"] = regressions
    result["run1_exact_candidate_miss_classes"] = dict(
        sorted(Counter(row["class"] for row in regressions).items()))
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--run1", type=Path, required=True)
    ap.add_argument("--candidate", type=Path, action="append", required=True)
    args = ap.parse_args()
    rows = [json.loads(line) for line in args.gold.read_text(encoding="utf-8").splitlines()
            if line.strip()][:100]
    outputs = {"run1": load_preds(args.run1)}
    for path in args.candidate:
        outputs[path.stem] = load_preds(path)
    report = analyze(rows, outputs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "run1_exact_candidate_miss"},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
