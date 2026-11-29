"""Summarize paired-sampling v4 generation against the matched control."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-counterfactual-pair-sampling-v1"
CONTROL = ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/metrics.json"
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
    classes = {}
    for gold, destinations in report["confusion"].items():
        total = sum(destinations.values())
        classes[gold] = {
            "correct": destinations.get(gold, 0),
            "total": total,
            "recall": destinations.get(gold, 0) / total if total else 0.0,
        }
    return {
        "raw_file": str(path.relative_to(ROOT)).replace("\\", "/"),
        "raw_sha256": sha256(path),
        "correct": sum(item["correct"] for item in report["scores"].values()),
        "total": sum(item["total"] for item in report["scores"].values()),
        "format_valid": sum(item["format"] for item in report["scores"].values()),
        "normal_stop": sum(row["stop_reason"] in ("stop", "eos") for row in rows),
        "predicted_answers": predicted,
        "class_recall": classes,
        "confusion": report["confusion"],
        "categories": {key: {"correct": v["correct"], "total": v["total"]} for key, v in report["scores"].items()},
        "proof_depth": {key: {"correct": v["correct"], "total": v["total"]} for key, v in report["proof_depth_scores"].items()},
        "complete_scene_groups": report["scene_consistency"],
    }


def main() -> None:
    controls = json.loads(CONTROL.read_text(encoding="utf-8-sig"))["runs"]
    result = {
        "schema": "v4-counterfactual-pair-sampling-metrics-v1",
        "contract_sha256": sha256(RUN / "contract.json"),
        "control_metrics_sha256": sha256(CONTROL),
        "runs": {},
        "interpretation_limits": [
            "Control and treatment use the same exact initialization, data, optimizer reset, and update budget.",
            "The only changed training factor is sampling; no ranking loss is used.",
            "The v4 test was previously opened; results are diagnostics, not blind evidence.",
        ],
    }
    for task in ("size", "information"):
        for split in ("dev", "opened-test"):
            key = f"{task}-{split}"
            treatment = summarize(RUN / f"treatment-{key}.raw.json")
            control = controls[f"control-{key}"]
            result["runs"][key] = {
                "control": control,
                "treatment": treatment,
                "delta_correct": treatment["correct"] - control["correct"],
            }
    output = RUN / "metrics.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
