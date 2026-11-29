"""Compare the answer-only target arm to the fixed proof-target control."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-direct-target-contrast-v1"
DATA_AUDIT = ROOT / "data/reasoning-expansion/v4-direct-target-contrast-v1/data-audit.json"
CONTROL = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/metrics.json"
LABELS = ("是", "否", "无法确定")


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def summarize(path: Path, task: str | None = None) -> dict:
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = [row for row in report["results"] if task is None or row["case"]["task"] == task]
    groups: dict[str, list[dict]] = defaultdict(list)
    predicted = Counter()
    for row in rows:
        case = row["case"]
        groups[case.get("group", case["id"])].append(row)
        predicted[row.get("predicted")] += 1
    complete = sum(all(r.get("predicted") == r["case"].get("answer") for r in group) for group in groups.values())
    pair_total = pair_correct = 0
    for group in groups.values():
        for a, b in combinations(group, 2):
            if a["case"].get("answer") == b["case"].get("answer"):
                continue
            pair_total += 1
            pair_correct += int(
                a.get("predicted") == a["case"].get("answer")
                and b.get("predicted") == b["case"].get("answer")
            )
    per_gold = {}
    for label in LABELS:
        gold_rows = [row for row in rows if row["case"].get("answer") == label]
        total = len(gold_rows)
        correct = sum(row.get("predicted") == label for row in gold_rows)
        per_gold[label] = {"correct": correct, "total": total, "recall": correct / total if total else 0.0}
    return {
        "task": task,
        "raw_sha256": sha(path),
        "correct": sum(bool(row.get("correct")) for row in rows),
        "total": len(rows),
        "format_valid": sum(not row.get("error") for row in rows),
        "normal_stop": sum(row.get("stop_reason") in ("stop", "eos") for row in rows),
        "predicted_answers": {label: predicted.get(label, 0) for label in LABELS},
        "per_gold": per_gold,
        "macro_class_recall": sum(v["recall"] for v in per_gold.values()) / len(LABELS),
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": pair_correct, "total": pair_total},
    }


def main() -> None:
    control = json.loads(CONTROL.read_text(encoding="utf-8-sig"))
    result = {
        "schema": "v4-direct-target-contrast-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "data_audit_sha256": sha(DATA_AUDIT),
        "checkpoint_sha256": sha(RUN / "step001000.json"),
        "runs": {
            "proof-control-step1000-size-dev": control["runs"]["lr003-step1000-size-dev"],
            "proof-control-step1000-information-dev": control["runs"]["lr003-step1000-information-dev"],
            "direct-treatment-size-dev": summarize(RUN / "size-dev.raw.json"),
            "direct-treatment-information-dev": summarize(RUN / "information-dev.raw.json"),
            "direct-treatment-training": summarize(RUN / "train.raw.json"),
        },
        "direct_training_by_task": {
            task: summarize(RUN / "train.raw.json", task)
            for task in ("size", "information")
        },
        "interpretation_limits": [
            "Only the assistant target format changed; all training rows, prompts, gold labels, metadata and order were verified unchanged.",
            "The treatment is trained to produce an answer only. It does not meet the separate requirement to generate a verifiable explanation.",
            "Development sets have been opened in previous diagnosis and are not blind evidence.",
            "Rows within a counterfactual group are dependent observations.",
        ],
    }
    (RUN / "metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
