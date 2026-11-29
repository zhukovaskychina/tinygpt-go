"""Aggregate the fixed low-LR decision-loss-share contrast."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-lr003-decision-share-v1"
CONTROL = ROOT / "out/reasoning-expansion/v4-lr003-contrast-v1/metrics.json"
LABELS = ("是", "否", "无法确定")


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def summarize(path: Path) -> dict:
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = report["results"]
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
    confusion = report["confusion"]
    per_gold = {}
    for label in LABELS:
        total = sum(confusion.get(label, {}).values())
        correct = confusion.get(label, {}).get(label, 0)
        per_gold[label] = {"correct": correct, "total": total, "recall": correct / total if total else 0.0}
    return {
        "raw_sha256": sha(path),
        "correct": sum(s["correct"] for s in report["scores"].values()),
        "total": len(rows),
        "format_valid": sum(s["format"] for s in report["scores"].values()),
        "normal_stop": sum(r.get("stop_reason") in ("stop", "eos") for r in rows),
        "predicted_answers": {label: predicted.get(label, 0) for label in LABELS},
        "per_gold": per_gold,
        "macro_class_recall": sum(v["recall"] for v in per_gold.values()) / len(LABELS),
        "confusion": confusion,
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": pair_correct, "total": pair_total},
    }


def main() -> None:
    control = json.loads(CONTROL.read_text(encoding="utf-8-sig"))["runs"]
    result = {
        "schema": "v4-lr003-decision-share-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "treatment_checkpoint_sha256": sha(RUN / "step000500.json"),
        "fixed_data_sha256": "8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd",
        "runs": {
            "lr0003-share0-size-dev": control["lr0003-size-dev"],
            "lr0003-share05-size-dev": summarize(RUN / "size-dev.raw.json"),
            "lr0003-share0-information-dev": control["lr0003-information-dev"],
            "lr0003-share05-information-dev": summarize(RUN / "information-dev.raw.json"),
        },
        "interpretation_limits": [
            "This is one predeclared loss-share contrast at fixed data and configuration, not a weight sweep.",
            "The v4 opened test was not run here; development scores are for diagnosis/selection only.",
            "Rows in each complete counterfactual group are dependent observations.",
        ],
    }
    (RUN / "metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
