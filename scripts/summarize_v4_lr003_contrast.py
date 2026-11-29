"""Aggregate fixed-seed v4 LR=0.0008 vs 0.0003 contrast."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-lr003-contrast-v1"
CONTROL = ROOT / "out/reasoning-expansion/v4-seed-contrast-v1/metrics.json"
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
    complete = sum(bool(g) and all(r.get("predicted") == r["case"].get("answer") for r in g) for g in groups.values())
    pair_total = pair_correct = 0
    for group in groups.values():
        for a, b in combinations(group, 2):
            if a["case"].get("answer") != b["case"].get("answer"):
                pair_total += 1
                pair_correct += int(
                    a.get("predicted") == a["case"].get("answer")
                    and b.get("predicted") == b["case"].get("answer")
                )
    confusion = report["confusion"]
    per_gold = {}
    for label in LABELS:
        label_total = sum(confusion.get(label, {}).values())
        correct = confusion.get(label, {}).get(label, 0)
        per_gold[label] = {
            "correct": correct,
            "total": label_total,
            "recall": correct / label_total if label_total else 0.0,
        }
    scores = report["scores"]
    valid = sum(s["format"] for s in scores.values())
    normal = sum(r.get("stop_reason") in ("stop", "eos") for r in rows)
    return {
        "raw_sha256": sha(path),
        "correct": sum(s["correct"] for s in scores.values()),
        "total": len(rows),
        "format_valid": valid,
        "normal_stop": normal,
        "predicted_answers": dict(predicted),
        "per_gold": per_gold,
        "macro_class_recall": sum(per_gold[l]["recall"] or 0 for l in LABELS) / len(LABELS),
        "confusion": confusion,
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": pair_correct, "total": pair_total},
    }


def main() -> None:
    control = json.loads(CONTROL.read_text(encoding="utf-8-sig"))["runs"]
    summary = {
        "schema": "v4-lr003-contrast-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "treatment_checkpoint_sha256": sha(RUN / "step000500.json"),
        "fixed_input_hashes": {
            "training": "8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd",
            "initial_checkpoint": "f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b",
        },
        "runs": {},
    }
    specs = (
        ("diagnostic-direct-holdout", "direct-holdout"),
        ("size-dev", "size-dev"),
        ("information-dev", "information-dev"),
        ("size-opened-test", "size-opened-test"),
        ("information-opened-test", "information-opened-test"),
    )
    for local, control_name in specs:
        summary["runs"][f"lr0008-{control_name}"] = control[f"seed42-{control_name}"]
        summary["runs"][f"lr0003-{control_name}"] = summarize(RUN / f"lr003-{local}.raw.json")
    (RUN / "metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
