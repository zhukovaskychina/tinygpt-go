"""Aggregate model generations for the evaluation-only fact-flip diagnostic."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/minimal-fact-flip-eval-v1"
MODELS = ("original-33", "v4-step2000", "paired-sampler", "paired-ranking")
TASKS = ("size-direct", "information-direct")
LABELS = ("是", "否", "无法确定")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def summarize(path: Path) -> dict:
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = report["results"]
    predicted = {label: sum(row.get("predicted") == label for row in rows) for label in LABELS}
    by_gold = {}
    for gold, destinations in report["confusion"].items():
        total = sum(destinations.values())
        by_gold[gold] = {"correct": destinations.get(gold, 0), "total": total}
    group_rows: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        group_rows[row["case"]["group"]].append(row)
    complete_groups = 0
    pair_total = pair_correct = 0
    for group in group_rows.values():
        if all(row["predicted"] == row["case"]["answer"] for row in group):
            complete_groups += 1
        for left, right in combinations(group, 2):
            pair_total += 1
            if left["predicted"] == left["case"]["answer"] and right["predicted"] == right["case"]["answer"]:
                pair_correct += 1
    return {
        "raw_file": str(path.relative_to(ROOT)).replace("\\", "/"),
        "raw_sha256": sha256(path),
        "correct": sum(v["correct"] for v in report["scores"].values()),
        "total": sum(v["total"] for v in report["scores"].values()),
        "format_valid": sum(v["format"] for v in report["scores"].values()),
        "normal_stop": sum(row["stop_reason"] in ("stop", "eos") for row in rows),
        "predicted_answers": predicted,
        "per_gold": by_gold,
        "confusion": report["confusion"],
        "complete_counterfactual_groups": {"correct": complete_groups, "total": len(group_rows)},
        "all_different_answer_row_pairs_both_correct": {"correct": pair_correct, "total": pair_total},
    }


def main() -> None:
    raw = {}
    for model in MODELS:
        raw[model] = {}
        for task in TASKS:
            path = RUN / f"{model}-{task}.raw.json"
            raw[model][task] = summarize(path)
    result = {
        "schema": "minimal-fact-flip-evaluation-metrics-v1",
        "contract_sha256": sha256(RUN / "contract.json"),
        "runs": raw,
        "interpretation_limits": [
            "Evaluation-only, derived from queries and symbols in an already opened v4 test; not a blind benchmark.",
            "Direct one-edge retrieval is necessary but insufficient for multi-step reasoning.",
            "All three class variants share a query group; paired row counts are clustered and should not be treated as independent samples.",
        ],
    }
    output = RUN / "metrics.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
