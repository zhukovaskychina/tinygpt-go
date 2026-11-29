"""Summarize the fixed-data direct-fact augmentation experiment."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-direct-fact-augmentation-v1"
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
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["case"]["group"]].append(row)

    complete = sum(
        bool(group) and all(row["predicted"] == row["case"]["answer"] for row in group)
        for group in grouped.values()
    )
    pair_count = pair_correct = 0
    for group in grouped.values():
        for left, right in combinations(group, 2):
            if left["case"]["answer"] == right["case"]["answer"]:
                continue
            pair_count += 1
            pair_correct += int(
                left["predicted"] == left["case"]["answer"]
                and right["predicted"] == right["case"]["answer"]
            )

    confusion = report["confusion"]
    by_gold = {
        gold: {"correct": destinations.get(gold, 0), "total": sum(destinations.values())}
        for gold, destinations in confusion.items()
    }
    predicted = Counter(row.get("predicted") for row in rows)
    return {
        "raw_file": str(path.relative_to(ROOT)).replace("\\", "/"),
        "raw_sha256": sha256(path),
        "correct": sum(value["correct"] for value in report["scores"].values()),
        "total": sum(value["total"] for value in report["scores"].values()),
        "format_valid": sum(value["format"] for value in report["scores"].values()),
        "normal_stop": sum(row["stop_reason"] in ("stop", "eos") for row in rows),
        "predicted_answers": {label: predicted.get(label, 0) for label in LABELS},
        "per_gold": by_gold,
        "confusion": confusion,
        "complete_counterfactual_groups": {"correct": complete, "total": len(grouped)},
        "different_answer_row_pairs_both_correct": {
            "correct": pair_correct,
            "total": pair_count,
        },
    }


def main() -> None:
    specs = {
        "control-diagnostic-direct-holdout": RUN / "control-diagnostic-direct-holdout.raw.json",
        "treatment-diagnostic-direct-holdout": RUN / "treatment-diagnostic-direct-holdout.raw.json",
        "control-size-dev": ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/control-size-dev.raw.json",
        "treatment-size-dev": RUN / "treatment-size-dev.raw.json",
        "control-information-dev": ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/control-information-dev.raw.json",
        "treatment-information-dev": RUN / "treatment-information-dev.raw.json",
        "control-size-opened-test": ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/control-size-opened-test.raw.json",
        "treatment-size-opened-test": RUN / "treatment-size-opened-test.raw.json",
        "control-information-opened-test": ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/control-information-opened-test.raw.json",
        "treatment-information-opened-test": RUN / "treatment-information-opened-test.raw.json",
    }
    runs = {name: summarize(path) for name, path in specs.items()}
    result = {
        "schema": "v4-direct-fact-augmentation-metrics-v1",
        "contract_sha256": sha256(RUN / "contract.json"),
        "treatment_checkpoint_sha256": sha256(RUN / "treatment-step000500.json"),
        "runs": runs,
        "interpretation_limits": [
            "The direct holdout query pairs are held out only from the added one-fact rows; the base v4 training data contains multi-fact prompts using these query pairs.",
            "The v4 dev and test are fixed regression sets; the test was already opened and is not blind evidence.",
            "Complete counterfactual groups and row pairs are clustered and are not independent statistical samples.",
            "This one-variable intervention tests direct one-fact supervision, not a general reasoning solution.",
        ],
    }
    path = RUN / "metrics.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
