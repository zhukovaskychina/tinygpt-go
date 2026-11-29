"""Aggregate continuous LR=0.0003 step 1000 vs 2000 development results."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-lr003-2000step-v1"
CONTROL = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/metrics.json"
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
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": pair_correct, "total": pair_total},
    }


def main() -> None:
    checkpoint1000 = json.loads(CONTROL.read_text(encoding="utf-8-sig"))
    result = {
        "schema": "v4-lr003-2000step-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "step1000_sha256": sha(RUN / "step002000-step001000.json"),
        "step2000_sha256": sha(RUN / "step002000.json"),
        "runs": {
            "lr003-step1000-size-dev": checkpoint1000["runs"]["lr003-step1000-size-dev"],
            "lr003-step1000-information-dev": checkpoint1000["runs"]["lr003-step1000-information-dev"],
            "lr003-step2000-size-dev": summarize(RUN / "size-dev.raw.json"),
            "lr003-step2000-information-dev": summarize(RUN / "information-dev.raw.json"),
        },
        "interpretation_limits": [
            "The 1000 and 2000 checkpoints are from one continuous deterministic training trajectory.",
            "Only fixed development data are used here; opened test sets are not used for selection.",
            "Rows in each complete counterfactual group are dependent observations.",
        ],
    }
    (RUN / "metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
