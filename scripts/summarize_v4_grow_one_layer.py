#!/usr/bin/env python3
"""Summarize the one-layer growth run against its pinned three-layer control."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-grow-one-layer-v1"
BASELINE = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/metrics.json"
OUT = RUN / "metrics.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def score(raw_path: Path) -> dict:
    raw = json.loads(raw_path.read_text(encoding="utf-8-sig"))
    rows = raw["results"]
    correct = sum(bool(r.get("correct")) for r in rows)
    valid = sum(not r.get("error") for r in rows)
    stopped = sum(r.get("stop_reason") == "stop" for r in rows)
    by_gold = Counter()
    total_gold = Counter()
    predicted = Counter()
    groups = defaultdict(lambda: [0, 0])
    questions = defaultdict(list)
    for r in rows:
        c = r["case"]
        gold = c["answer"]
        pred = r.get("predicted", "")
        total_gold[gold] += 1
        predicted[pred or "<invalid>"] += 1
        if r.get("correct"):
            by_gold[gold] += 1
        group = c.get("group", "")
        if group:
            groups[group][1] += 1
            groups[group][0] += bool(r.get("correct"))
        query = c.get("question", "").rsplit("。", 1)[-1]
        questions[(group, query)].append(r)
    complete_groups = sum(n > 0 and ok == n for ok, n in groups.values())
    diff_pairs = both_correct = 0
    for pair in questions.values():
        if len({r["case"]["answer"] for r in pair}) < 2:
            continue
        for i, left in enumerate(pair):
            for right in pair[i + 1 :]:
                if left["case"]["answer"] == right["case"]["answer"]:
                    continue
                diff_pairs += 1
                both_correct += bool(left.get("correct") and right.get("correct"))
    return {
        "raw_sha256": sha(raw_path),
        "correct": correct,
        "total": len(rows),
        "format_valid": valid,
        "normal_stop": stopped,
        "predicted_answers": dict(predicted),
        "per_gold": {label: {"correct": by_gold[label], "total": n, "recall": by_gold[label] / n if n else 0.0} for label, n in sorted(total_gold.items())},
        "macro_class_recall": sum(by_gold[label] / n for label, n in total_gold.items()) / len(total_gold) if total_gold else 0.0,
        "complete_counterfactual_groups": {"correct": complete_groups, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": both_correct, "total": diff_pairs},
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing metrics: {OUT}")
    contract = json.loads((RUN / "contract.json").read_text(encoding="utf-8-sig"))
    baseline_file = json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    if sha(RUN / "step001000.json") != json.loads((RUN / "summary.json").read_text(encoding="utf-8-sig"))["checkpoint_sha256"]:
        raise ValueError("treatment checkpoint hash differs from run summary")
    metrics = {"schema": "v4-grow-one-layer-metrics-v1", "contract_sha256": sha(RUN / "contract.json"), "baseline_metrics_sha256": sha(BASELINE), "checkpoint_sha256": sha(RUN / "step001000.json"), "runs": {}}
    for task in ("size", "information"):
        baseline_key = "lr003-step1000-" + task + "-dev"
        baseline = baseline_file["runs"][baseline_key]
        treatment = score(RUN / f"{task}-dev.raw.json")
        metrics["runs"][task] = {"three_layer_control": baseline, "four_layer_treatment": treatment,
                                  "delta_correct": treatment["correct"] - baseline["correct"],
                                  "delta_groups": treatment["complete_counterfactual_groups"]["correct"] - baseline["complete_counterfactual_groups"]["correct"]}
    OUT.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({task: {"control": run["three_layer_control"]["correct"], "treatment": run["four_layer_treatment"]["correct"],
                             "groups": run["four_layer_treatment"]["complete_counterfactual_groups"],
                             "treatment_classes": run["four_layer_treatment"]["predicted_answers"]}
                      for task, run in metrics["runs"].items()}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
