#!/usr/bin/env python3
"""Create a reproducible combined training view for the all-kinds intervention."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path):
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if len(row.get("messages", [])) != 2 or row["messages"][1]["role"] != "assistant":
            raise ValueError(f"{path}:{line_no}: expected one user/assistant pair")
        rows.append((line, row))
    return rows


def merge(dataset: Path) -> dict:
    output = dataset / "combined-train.proof.jsonl"
    manifest_path = dataset / "combined-train-manifest.json"
    if output.exists() or manifest_path.exists():
        raise FileExistsError("refusing to overwrite combined training artifacts")

    inputs = [dataset / "size-train.proof.jsonl", dataset / "information-train.proof.jsonl"]
    rows_by_task = {path.name.removesuffix("-train.proof.jsonl"): read_rows(path) for path in inputs}
    group_sets = {}
    for split in ("train", "dev", "test"):
        for task in ("size", "information"):
            path = dataset / f"{task}-{split}.proof.jsonl"
            rows = rows_by_task[task] if split == "train" else read_rows(path)
            groups = {row["group"] for _, row in rows}
            previous = group_sets.setdefault(task, {})
            if split in previous:
                raise AssertionError(f"duplicate split {task}/{split}")
            previous[split] = groups
        for task in ("size", "information"):
            previous = group_sets[task]
            for other_split, other_groups in previous.items():
                if other_split != split and previous[split] & other_groups:
                    raise ValueError(f"counterfactual group leakage: {task} {split}/{other_split}")

    records = [item for task in ("size", "information") for item in rows_by_task[task]]
    ids = [row["id"] for _, row in records]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate training record IDs")
    task_counts = Counter(row["task"] for _, row in records)
    difficulty_counts = Counter((row["task"], row["difficulty"]) for _, row in records)
    expected_kinds = {"basic": 504, "two": 504, "three": 504, "variation": 504}
    if task_counts != {"size": 2016, "information": 2016}:
        raise ValueError(f"unexpected task row counts: {task_counts}")
    for task in ("size", "information"):
        for difficulty, expected in expected_kinds.items():
            if difficulty_counts[task, difficulty] != expected:
                raise ValueError(f"unexpected {task}/{difficulty} count: {difficulty_counts[task, difficulty]}")

    dataset.mkdir(parents=True, exist_ok=True)
    output.write_text("".join(line + "\n" for line, _ in records), encoding="utf-8", newline="\n")
    manifest = {
        "schema": "reasoning-all-kinds-combined-train-v1",
        "purpose": "single training file assembled from the versioned size and information proof training splits",
        "inputs": {str(path.name): {"sha256": sha(path), "rows": len(rows_by_task[path.name.removesuffix("-train.proof.jsonl")])} for path in inputs},
        "output": {"path": output.name, "sha256": sha(output), "rows": len(records)},
        "task_rows": dict(task_counts),
        "task_difficulty_rows": {f"{task}/{difficulty}": count for (task, difficulty), count in sorted(difficulty_counts.items())},
        "disjoint_counterfactual_groups_across_train_dev_test": True,
        "runtime_solver": False,
        "model_training_performed": False,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-dir", type=Path, default=Path("data/reasoning-expansion/v4-all-kinds-v2"))
    args = parser.parse_args()
    print(json.dumps(merge(args.dataset_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
