#!/usr/bin/env python3
"""Compare the difficulty-order-only run with its pinned v4 control."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-difficulty-curriculum-v1"
BASELINE = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/metrics.json"
BASELINE_RUN = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1"
OUT = RUN / "metrics.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def score(raw_path: Path, task: str | None = None) -> dict:
    raw = json.loads(raw_path.read_text(encoding="utf-8-sig"))
    rows = raw["results"]
    if task is not None:
        rows = [row for row in rows if row["case"].get("task") == task]
    correct = sum(bool(row.get("correct")) for row in rows)
    valid = sum(not row.get("error") for row in rows)
    stopped = sum(row.get("stop_reason") == "stop" for row in rows)
    by_gold: Counter[str] = Counter()
    total_gold: Counter[str] = Counter()
    predicted: Counter[str] = Counter()
    groups: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    scene_rows: dict[str, list[dict]] = defaultdict(list)
    questions: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        case = row["case"]
        gold, pred = case["answer"], row.get("predicted", "")
        total_gold[gold] += 1
        predicted[pred or "<invalid>"] += 1
        if row.get("correct"):
            by_gold[gold] += 1
        group = case.get("group", "")
        if group:
            groups[group][1] += 1
            groups[group][0] += bool(row.get("correct"))
            scene_rows[group].append(row)
        query = case.get("question", "").rsplit("。", 1)[-1]
        questions[(group, query)].append(row)
    complete_groups = sum(ok == total and total > 0 for ok, total in groups.values())
    query_pairs = query_both_correct = 0
    for pair in questions.values():
        if len({row["case"]["answer"] for row in pair}) < 2:
            continue
        for i, left in enumerate(pair):
            for right in pair[i + 1 :]:
                if left["case"]["answer"] == right["case"]["answer"]:
                    continue
                query_pairs += 1
                query_both_correct += bool(left.get("correct") and right.get("correct"))
    scene_pairs = scene_both_correct = 0
    for pair in scene_rows.values():
        for i, left in enumerate(pair):
            for right in pair[i + 1 :]:
                if left["case"]["answer"] == right["case"]["answer"]:
                    continue
                scene_pairs += 1
                scene_both_correct += bool(left.get("correct") and right.get("correct"))
    return {
        "raw_sha256": sha(raw_path),
        "correct": correct,
        "total": len(rows),
        "format_valid": valid,
        "normal_stop": stopped,
        "predicted_answers": dict(predicted),
        "per_gold": {
            label: {"correct": by_gold[label], "total": total, "recall": by_gold[label] / total if total else 0.0}
            for label, total in sorted(total_gold.items())
        },
        "macro_class_recall": sum(by_gold[label] / total for label, total in total_gold.items()) / len(total_gold) if total_gold else 0.0,
        "complete_counterfactual_groups": {"correct": complete_groups, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": scene_both_correct, "total": scene_pairs},
        "same_query_different_answer_pairs_both_correct": {"correct": query_both_correct, "total": query_pairs},
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing metrics: {OUT}")
    run_summary = json.loads((RUN / "summary.json").read_text(encoding="utf-8-sig"))
    if sha(RUN / "contract.json") != run_summary["contract_sha256"]:
        raise ValueError("contract hash differs from run summary")
    if sha(RUN / "step001000.json") != run_summary["checkpoint_sha256"]:
        raise ValueError("checkpoint hash differs from run summary")
    baseline_file = json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    metrics = {
        "schema": "v4-difficulty-curriculum-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "baseline_metrics_sha256": sha(BASELINE),
        "checkpoint_sha256": sha(RUN / "step001000.json"),
        "runs": {},
    }
    for task in ("size", "information"):
        baseline_raw = BASELINE_RUN / f"lr003-step1000-{task}-dev.raw.json"
        baseline = score(baseline_raw)
        treatment = score(RUN / f"{task}-dev.raw.json")
        previous_baseline = baseline_file["runs"]["lr003-step1000-" + task + "-dev"]
        if previous_baseline["raw_sha256"] != baseline["raw_sha256"]:
            raise ValueError(f"{task} pinned baseline raw hash differs from its prior metrics")
        baseline_cases = json.loads(baseline_raw.read_text(encoding="utf-8-sig"))["results"]
        treatment_cases = json.loads((RUN / f"{task}-dev.raw.json").read_text(encoding="utf-8-sig"))["results"]
        if [row["case"] for row in baseline_cases] != [row["case"] for row in treatment_cases]:
            raise ValueError(f"{task} treatment cases differ from the fixed baseline cases")
        metrics["runs"][task] = {
            "uniform_control": baseline,
            "previous_scene_pair_metric_matches_raw": previous_baseline["different_answer_pairs_both_correct"] == baseline["different_answer_pairs_both_correct"],
            "staged_curriculum": treatment,
            "delta_correct": treatment["correct"] - baseline["correct"],
            "delta_groups": treatment["complete_counterfactual_groups"]["correct"] - baseline["complete_counterfactual_groups"]["correct"],
        }
    train_baseline_raw = BASELINE_RUN / "lr003-step1000-train.raw.json"
    train_treatment_raw = RUN / "train.raw.json"
    training_metrics = {}
    baseline_training_rows = json.loads(train_baseline_raw.read_text(encoding="utf-8-sig"))["results"]
    treatment_training_rows = json.loads(train_treatment_raw.read_text(encoding="utf-8-sig"))["results"]
    for task in ("size", "information"):
        baseline_cases = [row["case"] for row in baseline_training_rows if row["case"].get("task") == task]
        treatment_cases = [row["case"] for row in treatment_training_rows if row["case"].get("task") == task]
        if baseline_cases != treatment_cases:
            raise ValueError(f"{task} treatment training cases differ from the fixed baseline cases")
        baseline = score(train_baseline_raw, task)
        treatment = score(train_treatment_raw, task)
        training_metrics[task] = {
            "uniform_control": baseline,
            "staged_curriculum": treatment,
            "delta_correct": treatment["correct"] - baseline["correct"],
            "delta_groups": treatment["complete_counterfactual_groups"]["correct"] - baseline["complete_counterfactual_groups"]["correct"],
        }
    metrics["training_rows"] = training_metrics
    OUT.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({task: {
        "uniform": run["uniform_control"]["correct"],
        "staged": run["staged_curriculum"]["correct"],
        "delta_correct": run["delta_correct"],
        "groups": run["staged_curriculum"]["complete_counterfactual_groups"],
        "predicted": run["staged_curriculum"]["predicted_answers"],
    } for task, run in metrics["runs"].items()}, ensure_ascii=False, indent=2))
    print("training_rows", json.dumps({task: {
        "uniform": run["uniform_control"]["correct"],
        "staged": run["staged_curriculum"]["correct"],
        "delta_correct": run["delta_correct"],
        "groups": run["staged_curriculum"]["complete_counterfactual_groups"],
    } for task, run in training_metrics.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
