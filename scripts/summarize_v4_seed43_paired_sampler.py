"""Aggregate seed43 uniform-row vs counterfactual-pair sampling."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-seed43-paired-sampler-v1"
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
    pair_n = pair_correct = 0
    for group in groups.values():
        for a, b in combinations(group, 2):
            if a["case"].get("answer") == b["case"].get("answer"):
                continue
            pair_n += 1
            pair_correct += int(
                a.get("predicted") == a["case"].get("answer")
                and b.get("predicted") == b["case"].get("answer")
            )
    confusion = report["confusion"]
    per_gold = {}
    for label in LABELS:
        total = sum(confusion.get(label, {}).values())
        per_gold[label] = {
            "correct": confusion.get(label, {}).get(label, 0),
            "total": total,
            "recall": confusion.get(label, {}).get(label, 0) / total if total else 0.0,
        }
    return {
        "raw_file": str(path.relative_to(ROOT)).replace("\\", "/"),
        "raw_sha256": sha(path),
        "correct": sum(x["correct"] for x in report["scores"].values()),
        "total": len(rows),
        "format_valid": sum(x["format"] for x in report["scores"].values()),
        "normal_stop": sum(r.get("stop_reason") in ("stop", "eos") for r in rows),
        "predicted_answers": {label: predicted.get(label, 0) for label in LABELS},
        "per_gold": per_gold,
        "macro_class_recall": sum(item["recall"] for item in per_gold.values()) / len(LABELS),
        "confusion": confusion,
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": pair_correct, "total": pair_n},
    }


def main() -> None:
    baseline = ROOT / "out/reasoning-expansion/v4-seed-contrast-v1"
    tests = ROOT / "data/reasoning-expansion/v4-all-kinds-v2"
    diagnostic = ROOT / "data/reasoning-expansion/direct-fact-augmentation-v1/direct-holdout.jsonl"
    specs = {
        "seed43-uniform-direct-holdout": baseline / "seed43-diagnostic-direct-holdout.raw.json",
        "seed43-paired-direct-holdout": RUN / "paired-diagnostic-direct-holdout.raw.json",
        "seed43-uniform-size-dev": baseline / "seed43-size-dev.raw.json",
        "seed43-paired-size-dev": RUN / "paired-size-dev.raw.json",
        "seed43-uniform-information-dev": baseline / "seed43-information-dev.raw.json",
        "seed43-paired-information-dev": RUN / "paired-information-dev.raw.json",
        "seed43-uniform-size-opened-test": baseline / "seed43-size-opened-test.raw.json",
        "seed43-paired-size-opened-test": RUN / "paired-size-opened-test.raw.json",
        "seed43-uniform-information-opened-test": baseline / "seed43-information-opened-test.raw.json",
        "seed43-paired-information-opened-test": RUN / "paired-information-opened-test.raw.json",
    }
    result = {
        "schema": "v4-seed43-paired-sampler-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "treatment_checkpoint_sha256": sha(RUN / "step000500.json"),
        "fixed_input_hashes": {
            "training": sha(ROOT / "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"),
            "initial_checkpoint": sha(ROOT / "out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json"),
            "direct_diagnostic": sha(diagnostic),
        },
        "runs": {name: summarize(path) for name, path in specs.items()},
        "interpretation_limits": [
            "The only treatment change is batch sampling; the training data bytes and labels are unchanged.",
            "Direct diagnostic pairs overlap the base data as multi-fact prompts and are not blind.",
            "The v4 test was previously opened; regression evidence only.",
            "A one-seed paired contrast is not a general variance estimate.",
        ],
    }
    out = RUN / "metrics.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
