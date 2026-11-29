#!/usr/bin/env python3
"""Aggregate the pinned uniform-vs-triplet v4 development contrast."""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-counterfactual-triplets-v1"
CONTROL = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1"
LABELS = ("是", "否", "无法确定")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_raw(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def aggregate(path: Path) -> dict:
    raw = load_raw(path)
    tasks = {}
    observed = {row["case"]["task"] for row in raw["results"]}
    for task in ("size", "information"):
        cases = [row for row in raw["results"] if row["case"]["task"] == task]
        if not cases:
            continue
        counts = Counter()
        confusion = {gold: Counter() for gold in LABELS}
        groups = defaultdict(list)
        for row in cases:
            gold, pred = row["case"]["answer"], row["predicted"]
            counts["total"] += 1
            counts["correct"] += int(row["correct"])
            counts["format"] += int(row.get("format_valid", row["predicted"] in LABELS))
            counts["stop"] += int(row.get("stop_reason") == "stop")
            counts[f"gold:{gold}"] += 1
            counts[f"pred:{pred}"] += 1
            confusion[gold][pred] += 1
            groups[row["case"].get("scene_group", row["case"].get("group", row["case"]["id"]))].append(bool(row["correct"]))
        tasks[task] = {
            "correct": counts["correct"],
            "total": counts["total"],
            "accuracy": counts["correct"] / counts["total"] if counts["total"] else 0,
            "format_valid": counts["format"],
            "normal_stop": counts["stop"],
            "gold_counts": {label: counts[f"gold:{label}"] for label in LABELS},
            "predicted_counts": {label: counts[f"pred:{label}"] for label in LABELS},
            "per_label_recall": {
                label: confusion[label][label] / sum(confusion[label].values())
                for label in LABELS
            },
            "confusion_gold_by_pred": {
                label: {pred: confusion[label][pred] for pred in LABELS}
                for label in LABELS
            },
            "complete_scene_groups": sum(all(values) for values in groups.values()),
            "total_scene_groups": len(groups),
        }
    if len(observed) != 1:
        raise ValueError(f"expected one task per pinned report, got {sorted(observed)}")
    return tasks


def main() -> None:
    pairs = {
        "size": (
            RUN / "uniform-control-step1000-size-dev.raw.json",
            RUN / "triplet-step1000-size-dev.raw.json",
        ),
        "information": (
            RUN / "uniform-control-step1000-information-dev.raw.json",
            RUN / "triplet-step1000-information-dev.raw.json",
        ),
    }
    report = {
        "schema": "v4-counterfactual-triplets-comparison-v1",
        "contrast": "same init/data/persona/architecture/seed/batch/workers/lr/updates/objective/decoder; only batch sampler differs",
        "pairing_unit": "Exact final-query text across rows. The rows can come from different fact-group scenes; this is not a minimal-pair one-fact-change experiment.",
        "pairing_audit": "The v4 train split has 364 complete three-label groups by task and exact final query, but zero by task+fact group+exact final query.",
        "init_checkpoint_sha256": sha(ROOT / "out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json"),
        "uniform_control_checkpoint_sha256": sha(CONTROL / "step001000.json"),
        "training_data_sha256": sha(ROOT / "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"),
        "persona_sha256": sha(ROOT / "data/persona/rabbit.json"),
        "common_train_eval_binary_sha256": sha(RUN / "tinygpt.exe"),
        "treatment_contract_sha256": sha(RUN / "contract.json"),
        "control_raw_sha256": {},
        "treatment_raw_sha256": {},
        "control_checkpoint_sha256": sha(CONTROL / "step001000.json"),
        "treatment_checkpoint_sha256": sha(RUN / "step001000.json"),
        "tasks": {},
        "development_only": True,
        "deployment": False,
    }
    for task, (control_path, treatment_path) in pairs.items():
        control = aggregate(control_path)[task]
        treatment = aggregate(treatment_path)[task]
        report["control_raw_sha256"][task] = sha(control_path)
        report["treatment_raw_sha256"][task] = sha(treatment_path)
        report["tasks"][task] = {
            "control": control,
            "triplet_sampler": treatment,
            "accuracy_delta_pp": round((treatment["accuracy"] - control["accuracy"]) * 100, 3),
        }
    out = RUN / "comparison.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out.relative_to(ROOT))
    for task, values in report["tasks"].items():
        for arm in ("control", "triplet_sampler"):
            result = values[arm]
            print(
                f"{task}/{arm}: {result['correct']}/{result['total']} "
                f"({100*result['accuracy']:.2f}%), groups "
                f"{result['complete_scene_groups']}/{result['total_scene_groups']}, "
                f"format/stop {result['format_valid']}/{result['total']} "
                f"{result['normal_stop']}/{result['total']}, "
                f"pred={result['predicted_counts']}"
            )
        print(f"{task}/delta: {values['accuracy_delta_pp']:+.3f} pp")


if __name__ == "__main__":
    main()
