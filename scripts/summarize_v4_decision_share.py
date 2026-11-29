"""Compare the answer-decision loss treatment against its fixed v4 control."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-answer-decision-share-v1"
CONTROL_METRICS = ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/metrics.json"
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
        "categories": {
            key: {"correct": value["correct"], "total": value["total"]}
            for key, value in report["scores"].items()
        },
        "proof_depth": {
            key: {"correct": value["correct"], "total": value["total"]}
            for key, value in report["proof_depth_scores"].items()
        },
        "complete_scene_groups": report["scene_consistency"],
    }


def main() -> None:
    controls = json.loads(CONTROL_METRICS.read_text(encoding="utf-8-sig"))["runs"]
    result = {
        "schema": "v4-answer-decision-share-metrics-v1",
        "contract_sha256": sha256(RUN / "contract.json"),
        "control_metrics_sha256": sha256(CONTROL_METRICS),
        "runs": {},
        "interpretation_limits": [
            "Control uses the exact matched run with decision-loss-share=0 and same initial checkpoint/configuration.",
            "The v4 test was already opened; only a diagnostic regression, not blind evidence.",
            "Row accuracy is insufficient; class recall and complete counterfactual scene groups are required.",
        ],
    }
    for task in ("size", "information"):
        for split in ("dev", "opened-test"):
            key = f"{task}-{split}"
            treatment_path = RUN / f"treatment-{key}.raw.json"
            control = controls[f"control-{key}"]
            treatment = summarize(treatment_path)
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
