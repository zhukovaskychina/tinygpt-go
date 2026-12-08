#!/usr/bin/env python3
"""Classify unit-probe failures by final value/unit vs strict derivation/format."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_unit_diagnostics import NUM, final_answer, load_predictions, load_rows
from paraphrase_bank import canonicalize


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text.strip())


def target_quantity(text: str, question: str = ""):
    answer = final_answer(text)
    if answer is not None:
        return answer
    normalized = canonicalize(text.strip(), "units")
    normalized_question = canonicalize(question.strip(), "units")
    if any(marker in normalized_question for marker in ("谁", "哪个", "够不够")):
        return None
    found = NUM.findall(normalized)
    if not found:
        return None
    value, unit = found[-1]
    return (Fraction(value), unit)


def classify(pred: str, target: str, question: str = "") -> str:
    target_answer = target_quantity(target, question)
    pred_answer = final_answer(pred)
    if target_answer is None:
        return "target_not_quantity"
    if pred_answer is None:
        return "no_or_ambiguous_answer"
    if pred_answer == target_answer:
        return "final_correct_non_exact" if norm(pred) != norm(target) else "strict_exact"
    if pred_answer[0] == target_answer[0]:
        return "unit_error"
    if pred_answer[1] == target_answer[1]:
        return "value_calculation_error"
    return "value_and_unit_error"


def analyze(rows: list[dict], preds: list[str], label: str) -> dict:
    if len(rows) != len(preds):
        raise ValueError(f"{label}: {len(rows)} rows != {len(preds)} predictions")
    buckets = defaultdict(Counter)
    for row, pred in zip(rows, preds):
        kind = row.get("kind", "unknown")
        category = classify(pred, row["messages"][-1]["content"],
                            row["messages"][0]["content"])
        buckets[f"{label}:{kind}"][category] += 1
        buckets[f"{label}:all"][category] += 1
    return {name: dict(sorted(counts.items())) for name, counts in sorted(buckets.items())}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", type=Path, required=True)
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--raw-contains", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    rows = load_rows(args.new)
    preds = load_predictions(args.raw, args.raw_contains)
    report = analyze(rows, preds, args.label)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
