"""Aggregate the fixed-data seed 42 vs 43 training comparison."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-seed-contrast-v1"
LABELS = ("是", "否", "无法确定")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def summarize(path: Path) -> dict:
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = report["results"]
    groups: dict[str, list[dict]] = defaultdict(list)
    predicted = Counter()
    for row in rows:
        case = row["case"]
        groups[case.get("group", case["id"])].append(row)
        predicted[row.get("predicted")] += 1
    complete = sum(
        bool(group) and all(r.get("predicted") == r["case"].get("answer") for r in group)
        for group in groups.values()
    )
    pair_count = pair_correct = 0
    for group in groups.values():
        for a, b in combinations(group, 2):
            if a["case"].get("answer") == b["case"].get("answer"):
                continue
            pair_count += 1
            pair_correct += int(
                a.get("predicted") == a["case"].get("answer")
                and b.get("predicted") == b["case"].get("answer")
            )
    confusion = report["confusion"]
    per_gold_recall = {}
    for label in LABELS:
        row_total = sum(confusion.get(label, {}).values())
        per_gold_recall[label] = confusion.get(label, {}).get(label, 0) / row_total if row_total else 0.0
    return {
        "raw_file": str(path.relative_to(ROOT)).replace("\\", "/"),
        "raw_sha256": sha(path),
        "correct": sum(s["correct"] for s in report["scores"].values()),
        "total": len(rows),
        "format_valid": sum(s["format"] for s in report["scores"].values()),
        "normal_stop": sum(r.get("stop_reason") in ("stop", "eos") for r in rows),
        "predicted_answers": {label: predicted.get(label, 0) for label in LABELS},
        "per_gold_correct": {label: confusion.get(label, {}).get(label, 0) for label in LABELS},
        "per_gold_recall": per_gold_recall,
        "macro_class_recall": sum(per_gold_recall.values()) / len(LABELS),
        "confusion": confusion,
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": pair_correct, "total": pair_count},
    }


def main() -> None:
    root = ROOT / "out/reasoning-expansion"
    specs = {
        "seed42-direct-holdout": root / "v4-direct-fact-augmentation-v1/control-diagnostic-direct-holdout.raw.json",
        "seed43-direct-holdout": RUN / "seed43-diagnostic-direct-holdout.raw.json",
        "seed42-size-dev": root / "v4-answer-span-balance-v1/control-size-dev.raw.json",
        "seed43-size-dev": RUN / "seed43-size-dev.raw.json",
        "seed42-information-dev": root / "v4-answer-span-balance-v1/control-information-dev.raw.json",
        "seed43-information-dev": RUN / "seed43-information-dev.raw.json",
        "seed42-size-opened-test": root / "v4-answer-span-balance-v1/control-size-opened-test.raw.json",
        "seed43-size-opened-test": RUN / "seed43-size-opened-test.raw.json",
        "seed42-information-opened-test": root / "v4-answer-span-balance-v1/control-information-opened-test.raw.json",
        "seed43-information-opened-test": RUN / "seed43-information-opened-test.raw.json",
    }
    result = {
        "schema": "v4-fixed-data-seed-contrast-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "seed43_checkpoint_sha256": sha(RUN / "step000500.json"),
        "runs": {name: summarize(path) for name, path in specs.items()},
        "interpretation_limits": [
            "This is one seed contrast, not an estimate of the full training-seed distribution.",
            "Direct-holdout query pairs overlap the base training data as multi-fact prompts.",
            "The v4 test was previously opened and is regression evidence only, not blind evidence.",
            "Counterfactual rows within a group are dependent observations.",
        ],
    }
    output = RUN / "metrics.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
