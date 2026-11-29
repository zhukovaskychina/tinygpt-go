"""Summarize dev-only 500 vs 1000 update evaluation at LR 0.0003."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1"
LABELS = ("是", "否", "无法确定")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def evaluate(path: Path) -> dict:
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
    per_label = {}
    for label in LABELS:
        total = sum(confusion.get(label, {}).values())
        correct = confusion.get(label, {}).get(label, 0)
        per_label[label] = {"correct": correct, "total": total, "recall": correct / total if total else 0.0}
    return {
        "raw_sha256": digest(path),
        "correct": sum(s["correct"] for s in report["scores"].values()),
        "total": len(rows),
        "format_valid": sum(s["format"] for s in report["scores"].values()),
        "normal_stop": sum(r.get("stop_reason") in ("stop", "eos") for r in rows),
        "predicted_answers": {label: predicted.get(label, 0) for label in LABELS},
        "per_gold": per_label,
        "macro_class_recall": sum(v["recall"] for v in per_label.values()) / len(LABELS),
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": pair_correct, "total": pair_total},
    }


def main() -> None:
    report = {
        "schema": "v4-lr003-1000step-metrics-v1",
        "contract_sha256": digest(RUN / "contract.json"),
        "step500_sha256": digest(RUN / "step001000-step000500.json"),
        "step1000_sha256": digest(RUN / "step001000.json"),
        "runs": {},
    }
    names = (
        "lr003-step500-size-dev",
        "lr003-step500-information-dev",
        "lr003-step1000-size-dev",
        "lr003-step1000-information-dev",
    )
    for name in names:
        report["runs"][name] = evaluate(RUN / f"{name}.raw.json")
    (RUN / "metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
