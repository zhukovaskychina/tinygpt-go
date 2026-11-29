#!/usr/bin/env python3
"""Compare exact free-generation outputs at reasoning steps 1000 and 2000."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


FILES = {
    1000: (
        "out/reasoning-expansion/v4-all-kinds-1000-step-v1",
        "size-dev.raw.json",
        "information-dev.raw.json",
        "size-test-diagnostic.raw.json",
        "information-test-diagnostic.raw.json",
    ),
    2000: (
        "out/reasoning-expansion/v4-all-kinds-2000-step-v1",
        "size-dev.raw.json",
        "information-dev.raw.json",
        "size-test-diagnostic.raw.json",
        "information-test-diagnostic.raw.json",
    ),
}


def summarize(path: Path, task: str) -> dict:
    raw = path.read_bytes()
    report = json.loads(raw.decode("utf-8-sig"))
    slices = {
        key.rsplit("/", 1)[-1]: value
        for key, value in report["scores"].items()
        if key.startswith(task + "/")
    }
    query_groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for result in report["results"]:
        case = result["case"]
        question = case["question"].rsplit("。", 1)[-1].strip()
        query_groups[(case["group"], question)].append(result)
    counterfactual_sets = [
        rows
        for rows in query_groups.values()
        if len(rows) >= 2 and len({row["case"]["answer"] for row in rows}) > 1
    ]
    stop_reasons = Counter(row["stop_reason"] for row in report["results"])
    predictions = Counter(row["predicted"] for row in report["results"])
    return {
        "report": str(path),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "checkpoint": report["model"],
        "checkpoint_sha256": report["sha256"].get(report["model"]),
        "task": task,
        "cases": len(report["results"]),
        "correct": sum(value["correct"] for value in slices.values()),
        "format": sum(value["format"] for value in slices.values()),
        "by_difficulty": {
            kind: {
                metric: slices[kind][metric]
                for metric in ("correct", "total", "format", "unknown_chars")
            }
            for kind in sorted(slices)
        },
        "confusion": report["confusion"],
        "predicted_answers": dict(sorted(predictions.items())),
        "stop_reasons": dict(sorted(stop_reasons.items())),
        "complete_scene_groups": report["scene_consistency"][task],
        "same_query_counterfactual_sets": {
            "sets": len(counterfactual_sets),
            "rows": sum(len(rows) for rows in counterfactual_sets),
            "correct_rows": sum(row["correct"] for rows in counterfactual_sets for row in rows),
            "all_rows_correct_sets": sum(all(row["correct"] for row in rows) for rows in counterfactual_sets),
            "sets_with_any_prediction_change": sum(
                len({row["predicted"] for row in rows}) > 1 for rows in counterfactual_sets
            ),
            "sets_with_correct_prediction_change": sum(
                len({row["predicted"] for row in rows}) > 1
                and all(row["correct"] for row in rows)
                for rows in counterfactual_sets
            ),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("out/reasoning-expansion/v4-all-kinds-2000-step-v1/analysis.json"),
    )
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"preserving existing analysis: {args.out}")
    reports = []
    for step, (directory, *names) in FILES.items():
        for name in names:
            path = Path(directory) / name
            task = "size" if name.startswith("size") else "information"
            item = summarize(path, task)
            item["training_step"] = step
            reports.append(item)
    analysis = {
        "schema": "reasoning-step-continuation-analysis-v1",
        "comparison": "same all-kinds dataset and exact optimizer continuation; step 1000 vs 2000",
        "query_pairing": "within each fact-scene group, use final sentence after the last Chinese full stop as query key; keep only same-query sets with different gold labels",
        "test_policy": "v4 test was previously opened and is diagnostic, not blind",
        "reports": reports,
    }
    args.out.write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(analysis, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
