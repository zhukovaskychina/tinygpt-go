#!/usr/bin/env python3
"""Report strict proof validity and exact-label diagnostics for few-shot prompts."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = {
    "multi_turn_history": ROOT / "out/reasoning-expansion/v4-fewshot-prompt-probe-v1/report.json",
    "single_user_message": ROOT / "out/reasoning-expansion/v4-single-message-fewshot-probe-v1/report.json",
}
OUT = ROOT / "out/reasoning-expansion/v4-fewshot-prompt-probe-v1/metrics.json"
DIRECT = {"是。": "是", "否。": "否", "无法确定。": "无法确定"}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def direct_score(rows: list[dict]) -> dict:
    pred = Counter()
    correct = Counter()
    total = Counter()
    groups = defaultdict(lambda: [0, 0])
    valid = 0
    for row in rows:
        gold = row["answer"]
        total[gold] += 1
        guessed = DIRECT.get(row["fewshot_generated"])
        if guessed is not None:
            valid += 1
            pred[guessed] += 1
            if guessed == gold:
                correct[gold] += 1
        group = groups[row["group"]]
        group[1] += 1
        if guessed == gold:
            group[0] += 1
    return {
        "correct": sum(correct.values()),
        "total": len(rows),
        "recognized_exact_direct_label": valid,
        "predicted_answers": dict(pred),
        "per_gold": {gold: {"correct": correct[gold], "total": n, "recall": correct[gold] / n if n else 0.0} for gold, n in sorted(total.items())},
        "complete_counterfactual_groups": {"correct": sum(ok == n for ok, n in groups.values()), "total": len(groups)},
        "interpretation": "Answer-only diagnostic parse; it does not meet the required proof output format and is not a reasoning success metric.",
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing summary: {OUT}")
    result = {"schema": "v4-fewshot-prompt-probe-metrics-v1", "conditions": {}}
    for condition, path in RUNS.items():
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        condition_result = {"raw_report_sha256": sha(path), "tasks": {}}
        for task in ("size", "information"):
            rows = [row for row in raw["rows"] if row["task"] == task]
            strict = raw["scores"][task]
            condition_result["tasks"][task] = {
                "strict_proof": {name: {"correct": metric["correct"], "total": metric["total"], "format_valid": metric["format_valid"], "normal_stop": metric["normal_stop"], "groups": metric["complete_counterfactual_groups"]} for name, metric in strict.items()},
                "fewshot_exact_label_only": direct_score(rows),
                "paired_strict_proof": raw["paired_by_task"][task],
            }
        result["conditions"][condition] = condition_result
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    for condition, data in result["conditions"].items():
        print(condition)
        for task, metrics in data["tasks"].items():
            m = metrics["fewshot_exact_label_only"]
            print(task, "direct-label", m["correct"], "/", m["total"], "pred", m["predicted_answers"], "groups", m["complete_counterfactual_groups"])


if __name__ == "__main__":
    main()
