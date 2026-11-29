"""Summarize fixed free-generation outputs for the answer-span loss ablation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1"
LABELS = ("是", "否", "无法确定")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def summarize(name: str) -> dict:
    path = RUN / f"{name}.raw.json"
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = report["results"]
    predicted = {label: sum(row.get("predicted") == label for row in rows) for label in LABELS}
    classes = {}
    for gold, destinations in report["confusion"].items():
        total = sum(destinations.values())
        classes[gold] = {
            "correct": destinations.get(gold, 0),
            "total": total,
            "recall": destinations.get(gold, 0) / total if total else 0.0,
        }
    categories = {
        name: {"correct": value["correct"], "total": value["total"]}
        for name, value in report["scores"].items()
    }
    depth = {
        name: {"correct": value["correct"], "total": value["total"]}
        for name, value in report["proof_depth_scores"].items()
    }
    return {
        "raw_file": str(path.relative_to(ROOT)).replace("\\", "/"),
        "raw_sha256": sha256(path),
        "correct": sum(value["correct"] for value in report["scores"].values()),
        "total": sum(value["total"] for value in report["scores"].values()),
        "format_valid": sum(value["format"] for value in report["scores"].values()),
        "normal_stop": sum(row["stop_reason"] in ("stop", "eos") for row in rows),
        "predicted_answers": predicted,
        "class_recall": classes,
        "confusion": report["confusion"],
        "categories": categories,
        "proof_depth": depth,
        "complete_scene_groups": report["scene_consistency"],
    }


def main() -> None:
    names = (
        "control-size-dev",
        "treatment-size-dev",
        "control-information-dev",
        "treatment-information-dev",
        "control-size-opened-test",
        "treatment-size-opened-test",
        "control-information-opened-test",
        "treatment-information-opened-test",
    )
    result = {
        "schema": "v4-answer-span-balance-metrics-v1",
        "contract_sha256": sha256(RUN / "contract.json"),
        "runs": {name: summarize(name) for name in names},
        "interpretation_limits": [
            "All test outputs were previously opened and are diagnostic regressions, not blind results.",
            "A gain in row accuracy does not establish reasoning; inspect class recall and complete scene groups.",
            "The training intervention changed only per-token loss weights inside canonical final answer labels.",
        ],
    }
    output = RUN / "metrics.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
