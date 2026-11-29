#!/usr/bin/env python3
"""Score the existing 1000- and 2000-step checkpoints on identical train rows."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-training-exposure-probe-v1"
BASELINE = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/lr003-step1000-train.raw.json"
TREATMENT = RUN / "step2000-train.raw.json"
OUT = RUN / "metrics.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8-sig"))["results"]


def score(rows: list[dict], task: str) -> dict:
    selected = [row for row in rows if row["case"].get("task") == task]
    predicted: Counter[str] = Counter()
    correct_by_label: Counter[str] = Counter()
    total_by_label: Counter[str] = Counter()
    groups: dict[str, list[bool]] = defaultdict(list)
    valid = stops = correct = 0
    for row in selected:
        case = row["case"]
        gold = case["answer"]
        prediction = row.get("predicted", "")
        predicted[prediction or "<invalid>"] += 1
        total_by_label[gold] += 1
        hit = bool(row.get("correct"))
        correct += hit
        correct_by_label[gold] += hit
        valid += not bool(row.get("error"))
        stops += row.get("stop_reason") == "stop"
        groups[case.get("group", case["id"])].append(hit)
    complete = sum(bool(values) and all(values) for values in groups.values())
    return {
        "correct": correct,
        "total": len(selected),
        "format_valid": valid,
        "normal_stop": stops,
        "predicted_answers": dict(predicted),
        "per_gold_recall": {
            label: correct_by_label[label] / count if count else 0.0
            for label, count in sorted(total_by_label.items())
        },
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing metrics: {OUT}")
    summary = json.loads((RUN / "summary.json").read_text(encoding="utf-8-sig"))
    contract_path = RUN / "contract.json"
    if sha(contract_path) != summary["contract_sha256"]:
        raise ValueError("contract hash mismatch")
    if sha(BASELINE) != summary["baseline_raw_sha256"]:
        raise ValueError("baseline training raw hash mismatch")
    if sha(TREATMENT) != summary["treatment_raw_sha256"]:
        raise ValueError("treatment raw hash mismatch")
    baseline_rows, treatment_rows = load(BASELINE), load(TREATMENT)
    if [row["case"] for row in baseline_rows] != [row["case"] for row in treatment_rows]:
        raise ValueError("1000- and 2000-step training questions differ")
    metrics = {
        "schema": "v4-training-exposure-metrics-v1",
        "contract_sha256": sha(contract_path),
        "baseline_raw_sha256": sha(BASELINE),
        "treatment_raw_sha256": sha(TREATMENT),
        "training": {},
    }
    for task in ("size", "information"):
        base = score(baseline_rows, task)
        treatment = score(treatment_rows, task)
        metrics["training"][task] = {
            "step1000": base,
            "step2000": treatment,
            "delta_correct": treatment["correct"] - base["correct"],
            "delta_complete_groups": treatment["complete_counterfactual_groups"]["correct"] - base["complete_counterfactual_groups"]["correct"],
        }
    OUT.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({task: {
        "step1000": row["step1000"]["correct"],
        "step2000": row["step2000"]["correct"],
        "delta": row["delta_correct"],
        "complete_groups": row["step2000"]["complete_counterfactual_groups"],
        "predicted": row["step2000"]["predicted_answers"],
    } for task, row in metrics["training"].items()}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
