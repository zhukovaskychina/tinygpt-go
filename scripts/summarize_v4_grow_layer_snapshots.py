#!/usr/bin/env python3
"""Pair the already saved 500/1000 layer-growth snapshots with fixed controls."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from summarize_v4_grow_one_layer import score

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-grow-one-layer-v1"
BASELINE = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/metrics.json"
OUT = RUN / "metrics-snapshots.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing snapshot metrics: {OUT}")
    control = json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    contract = json.loads((RUN / "contract.json").read_text(encoding="utf-8-sig"))
    metrics = {
        "schema": "v4-grow-one-layer-snapshot-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "checkpoint_sha256": {"step500": sha(RUN / "step001000-step000500.json"), "step1000": sha(RUN / "step001000.json")},
        "baseline_metrics_sha256": sha(BASELINE),
        "configuration": {"seed": contract["seed"], "data_sha256": contract["training_sha256"], "updates": contract["updates"]},
        "tasks": {},
    }
    for task in ("size", "information"):
        metrics["tasks"][task] = {}
        for step in (500, 1000):
            if step == 500:
                raw = RUN / f"step500-{task}-dev.raw.json"
                baseline_name = f"lr003-step500-{task}-dev"
            else:
                raw = RUN / f"{task}-dev.raw.json"
                baseline_name = f"lr003-step1000-{task}-dev"
            treatment = score(raw)
            base = control["runs"][baseline_name]
            metrics["tasks"][task][str(step)] = {
                "three_layer_control": base,
                "four_layer_treatment": treatment,
                "delta_correct": treatment["correct"] - base["correct"],
                "delta_complete_groups": treatment["complete_counterfactual_groups"]["correct"] - base["complete_counterfactual_groups"]["correct"],
            }
    OUT.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({task: {step: {"control": item["three_layer_control"]["correct"], "treatment": item["four_layer_treatment"]["correct"],
                                    "groups": item["four_layer_treatment"]["complete_counterfactual_groups"]}
                            for step, item in steps.items()}
                      for task, steps in metrics["tasks"].items()}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
