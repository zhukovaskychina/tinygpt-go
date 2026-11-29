#!/usr/bin/env python3
"""Summarize the fixed same-query one-edge diagnostic for two checkpoints."""

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-triplet-minimal-fact-flip-v1"
MODELS = ("uniform-step1000", "triplet-step1000")
TASKS = ("size-direct", "information-direct")
LABELS = ("是", "否", "无法确定")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(path: Path) -> dict:
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    results = report["results"]
    groups = defaultdict(list)
    gold = Counter()
    predicted = Counter()
    confusion = {label: Counter() for label in LABELS}
    correct = 0
    for row in results:
        case = row["case"]
        expected, actual = case["answer"], row["predicted"]
        gold[expected] += 1
        predicted[actual] += 1
        confusion[expected][actual] += 1
        correct += int(expected == actual)
        groups[case["group"]].append(row)
    group_all = sum(all(row["predicted"] == row["case"]["answer"] for row in rows) for rows in groups.values())
    pair_total = pair_both_correct = 0
    for rows in groups.values():
        for left, right in combinations(rows, 2):
            pair_total += 1
            pair_both_correct += int(
                left["predicted"] == left["case"]["answer"]
                and right["predicted"] == right["case"]["answer"]
            )
    format_valid = sum(score["format"] for score in report["scores"].values())
    return {
        "raw_sha256": sha(path),
        "correct": correct,
        "total": len(results),
        "accuracy": correct / len(results) if results else 0,
        "format_valid": format_valid,
        "normal_stop": sum(row["stop_reason"] in ("stop", "eos") for row in results),
        "gold_counts": {label: gold[label] for label in LABELS},
        "predicted_counts": {label: predicted[label] for label in LABELS},
        "per_label_recall": {
            label: confusion[label][label] / gold[label] if gold[label] else 0
            for label in LABELS
        },
        "confusion_gold_by_pred": {
            label: {pred: confusion[label][pred] for pred in LABELS}
            for label in LABELS
        },
        "complete_fact_flip_groups": {"correct": group_all, "total": len(groups)},
        "different_gold_pairs_both_correct": {"correct": pair_both_correct, "total": pair_total},
    }


def main() -> None:
    runs = {}
    for model in MODELS:
        runs[model] = {}
        for task in TASKS:
            path = RUN / f"{model}-{task}.raw.json"
            runs[model][task] = summarize(path)
    deltas = {}
    for task in TASKS:
        control, treatment = runs[MODELS[0]][task], runs[MODELS[1]][task]
        deltas[task] = {
            "accuracy_delta_pp": round(100 * (treatment["accuracy"] - control["accuracy"]), 3),
            "complete_group_delta": treatment["complete_fact_flip_groups"]["correct"]
            - control["complete_fact_flip_groups"]["correct"],
        }
    result = {
        "schema": "v4-triplet-minimal-fact-flip-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "models": runs,
        "deltas": deltas,
        "interpretation_limits": [
            "The fixed minimal one-edge cases were derived from the already opened v4 test and are diagnostic, not blind or independent evidence.",
            "This evaluation tests direct same-question fact sensitivity; it does not establish multi-step reasoning.",
            "Groups are clustered counterfactual sets, so per-row counts are not independent observations.",
        ],
        "deployment": False,
    }
    output = RUN / "metrics.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output.relative_to(ROOT))
    for model in MODELS:
        for task in TASKS:
            value = runs[model][task]
            print(
                f"{model}/{task}: {value['correct']}/{value['total']} "
                f"({100*value['accuracy']:.2f}%), groups "
                f"{value['complete_fact_flip_groups']['correct']}/{value['complete_fact_flip_groups']['total']}, "
                f"format/stop {value['format_valid']}/{value['total']} "
                f"{value['normal_stop']}/{value['total']}, predicted={value['predicted_counts']}"
            )
    print("deltas:", deltas)


if __name__ == "__main__":
    main()
