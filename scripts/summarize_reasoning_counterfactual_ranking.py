#!/usr/bin/env python3
"""Aggregate the paired control/treatment free-generation reports."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


REPORTS = (
    ("control", "size-dev.raw.json", "size"),
    ("control", "information-dev.raw.json", "information"),
    ("control", "size-test-diagnostic.raw.json", "size"),
    ("control", "information-test-diagnostic.raw.json", "information"),
    ("treatment", "size-dev.raw.json", "size"),
    ("treatment", "information-dev.raw.json", "information"),
    ("treatment", "size-test-diagnostic.raw.json", "size"),
    ("treatment", "information-test-diagnostic.raw.json", "information"),
)


def summarize(path: Path, task: str) -> dict:
    raw = path.read_bytes()
    report = json.loads(raw.decode("utf-8-sig"))
    slices = {
        name.rsplit("/", 1)[-1]: score
        for name, score in report["scores"].items()
        if name.startswith(task + "/")
    }
    if not slices:
        raise ValueError(f"{path}: no {task} scores")
    stop_reasons = Counter(result["stop_reason"] for result in report["results"])
    predicted = Counter(result["predicted"] for result in report["results"])
    return {
        "file": str(path),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "checkpoint": report["model"],
        "checkpoint_sha256": report["sha256"].get(report["model"]),
        "cases": report["cases"],
        "task": task,
        "correct": sum(score["correct"] for score in slices.values()),
        "total": sum(score["total"] for score in slices.values()),
        "format": sum(score["format"] for score in slices.values()),
        "unknown_chars": sum(score["unknown_chars"] for score in slices.values()),
        "by_difficulty": {
            kind: {
                key: slices[kind][key]
                for key in ("correct", "total", "format", "unknown_chars")
            }
            for kind in sorted(slices)
        },
        "counterfactual_groups": report["scene_consistency"][task],
        "predicted_answers": dict(sorted(predicted.items())),
        "stop_reasons": dict(sorted(stop_reasons.items())),
        "confusion": report["confusion"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("out/reasoning-expansion/original-33-counterfactual-ranking-v1"),
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    output = args.out or (args.run_dir / "analysis.json")
    if output.exists():
        raise FileExistsError(f"preserving existing analysis: {output}")
    reports = [
        summarize(args.run_dir / arm / name, task)
        for arm, name, task in REPORTS
    ]
    analysis = {
        "schema": "counterfactual-answer-ranking-diagnostic-v1",
        "purpose": "offline aggregation of fixed control and treatment generations",
        "ranking_intervention": {
            "margin": 1.0,
            "weight": 0.1,
            "formula": "0.5 * [softplus(margin - (logP(yA|xA)-logP(yA|xB))) + softplus(margin - (logP(yB|xB)-logP(yB|xA)))]",
        },
        "reports": reports,
        "test_policy": "v4 test was previously opened; all scores are diagnostic, not blind-test results",
    }
    output.write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(analysis, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
