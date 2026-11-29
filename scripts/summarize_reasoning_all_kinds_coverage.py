#!/usr/bin/env python3
"""Summarize immutable Go eval-reasoning outputs for one coverage intervention."""

import argparse
import hashlib
import json
from pathlib import Path


REPORTS = (
    "control-size-holdout.raw.json",
    "treatment-size-holdout.raw.json",
    "control-information-holdout.raw.json",
    "treatment-information-holdout.raw.json",
    "treatment-size-old-public-regression.raw.json",
    "treatment-information-old-public-regression.raw.json",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(path: Path) -> dict:
    report = json.loads(path.read_text(encoding="utf-8"))
    tasks = {}
    for task in ("size", "information"):
        rows = {key.rsplit("/", 1)[-1]: value for key, value in report["scores"].items() if key.startswith(task + "/")}
        if not rows:
            continue
        tasks[task] = {
            "correct": sum(row["correct"] for row in rows.values()),
            "total": sum(row["total"] for row in rows.values()),
            "format": sum(row["format"] for row in rows.values()),
            "unknown_chars": sum(row["unknown_chars"] for row in rows.values()),
            "by_difficulty": {kind: {key: rows[kind][key] for key in ("correct", "total", "format", "unknown_chars")} for kind in sorted(rows)},
            "counterfactual_groups": report["scene_consistency"][task],
            "confusion": report["confusion"],
        }
    return {
        "file": path.name,
        "sha256": sha(path),
        "checkpoint": report["model"],
        "cases": report["cases"],
        "decode": report["decode"],
        "seconds": report["seconds"],
        "tasks": tasks,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, default=Path("out/reasoning-expansion/v4-all-kinds-coverage-v1"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    output = args.out or (args.run_dir / "analysis.json")
    if output.exists():
        raise FileExistsError(f"preserving existing analysis: {output}")
    reports = [args.run_dir / name for name in REPORTS]
    missing = [path for path in reports if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing reports: {missing}")
    analysis = {
        "schema": "reasoning-all-kinds-coverage-analysis-v1",
        "purpose": "fixed-step offline aggregation; no checkpoint selection or model execution",
        "reports": [summarize(path) for path in reports],
    }
    output.write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(analysis, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
