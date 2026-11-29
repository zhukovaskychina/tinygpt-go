#!/usr/bin/env python3
"""Prepare one bounded, training-only matched fact-flip augmentation pilot.

Only symbols from v4 train rows are read. Query-pair keys are split before
examples are generated; held-out keys are removed from both control and
treatment base training rows. No dev/test source file is opened.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"
OUT = ROOT / "data/reasoning-expansion/v4-matched-flips-v1"
TRAIN_GROUPS_PER_TASK = 36
DEV_GROUPS_PER_TASK = 12
LABELS = ("是", "否", "无法确定")


def sha_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def pair_digest(task: str, pair: tuple[str, str]) -> str:
    return hashlib.sha256((task + "\0" + "\0".join(pair)).encode("utf-8")).hexdigest()


def make_row(task: str, difficulty: str, pair: tuple[str, str], label: str, facts: list[str], rules: list[str], group: str) -> dict:
    if task == "size":
        a, b = pair
        question = f"请根据已知信息回答。{'。'.join(facts)}。{a}比{b}大吗？"
    else:
        person, place = pair
        question = f"请根据已知信息回答。{'。'.join(rules)}。{'。'.join(facts)}。{person}在{place}吗？"
    answer = f"推导：根据已知信息判断；答案：{label}。"
    row_id = f"matched-{task}-{group.rsplit('-', 1)[-1]}-{label}"
    return {
        "id": row_id,
        "task": task,
        "category": task,
        "difficulty": difficulty,
        "question": question,
        "answer": label,
        "group": group,
        "scene_group": group,
        "query_a": pair[0],
        "query_b": pair[1],
        "facts": facts,
        "rules": rules,
        "support": ["f1"],
        "proof_depth": 1 if label != "无法确定" else 0,
        "source": "matched-fact-flip-derived-from-v4-train-symbols-v1",
        "source_version": "v4-matched-flips-v1",
        "license": "project-original; no external text copied",
        "split": "train" if difficulty == "matched-train" else "dev",
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": answer},
        ],
    }


def build_task_rows(task: str, source_rows: list[dict]) -> tuple[list[dict], list[dict], set[tuple[str, str]]]:
    if task == "size":
        entities = sorted({row[key] for row in source_rows for key in ("query_a", "query_b") if row.get(key)})
        pairs = {tuple(sorted((row["query_a"], row["query_b"]))) for row in source_rows if row.get("query_a") and row.get("query_b") and row["query_a"] != row["query_b"]}
    else:
        entities = sorted({row["query_a"] for row in source_rows if row.get("query_a")})
        pairs = {(row["query_a"], row["query_b"]) for row in source_rows if row.get("query_a") and row.get("query_b")}
    keys = sorted(pairs, key=lambda pair: pair_digest(task, pair))
    required = TRAIN_GROUPS_PER_TASK + DEV_GROUPS_PER_TASK
    if len(keys) < required:
        raise ValueError(f"{task} has only {len(keys)} query-pair keys; need {required}")
    heldout = keys[:DEV_GROUPS_PER_TASK]
    training = keys[DEV_GROUPS_PER_TASK:required]
    train_rows, dev_rows = [], []
    for split_name, chosen, target in (("matched-train", training, train_rows), ("matched-dev", heldout, dev_rows)):
        for pair in chosen:
            suffix = pair_digest(task, pair)[:24]
            group = f"matched-{task}-{split_name}-{suffix}"
            if task == "size":
                a, b = pair
                third = next((entity for entity in entities if entity not in pair), None)
                if third is None:
                    raise ValueError("size task needs a third distinct object")
                worlds = [
                    ("是", [f"{a}比{b}大"], []),
                    ("否", [f"{b}比{a}大"], []),
                    ("无法确定", [f"{a}比{third}大"], []),
                ]
            else:
                person, place = pair
                other_place = next((value for value in sorted({row["query_b"] for row in source_rows if row.get("query_b")}) if value != place), None)
                other_person = next((value for value in entities if value != person), None)
                if other_place is None or other_person is None:
                    raise ValueError("information task needs another place and person")
                rule = "每个人只能在一个地方"
                worlds = [
                    ("是", [f"{person}在{place}"], [rule]),
                    ("否", [f"{person}在{other_place}"], [rule]),
                    ("无法确定", [f"{other_person}在{place}"], [rule]),
                ]
            for label, facts, rules in worlds:
                target.append(make_row(task, split_name, pair, label, facts, rules, group))
    return train_rows, dev_rows, set(heldout)


def size_judge(row: dict) -> str:
    a, b = row["query_a"], row["query_b"]
    edges = set()
    for fact in row["facts"]:
        left, right = fact.removesuffix("大").split("比", 1)
        edges.add((left, right))
    if (a, b) in edges:
        return "是"
    if (b, a) in edges:
        return "否"
    return "无法确定"


def information_judge(row: dict) -> str:
    person, place = row["query_a"], row["query_b"]
    locations = {}
    for fact in row["facts"]:
        subject, location = fact.split("在", 1)
        locations.setdefault(subject, set()).add(location)
    if place in locations.get(person, set()):
        return "是"
    if locations.get(person) and place not in locations[person]:
        return "否"
    return "无法确定"


def write_rows(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows), encoding="utf-8", newline="\n")


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing output: {OUT}")
    source_rows = read_rows(SOURCE)
    if any(row.get("split") != "train" for row in source_rows):
        raise ValueError("source combined file must contain train split only")
    task_source = {task: [row for row in source_rows if row["task"] == task] for task in ("size", "information")}
    aug_train, aug_dev, heldout_pairs = {}, {}, {}
    for task in ("size", "information"):
        aug_train[task], aug_dev[task], heldout_pairs[task] = build_task_rows(task, task_source[task])
        judge = size_judge if task == "size" else information_judge
        for row in aug_train[task] + aug_dev[task]:
            if judge(row) != row["answer"]:
                raise AssertionError(f"offline label audit failed: {row['id']}")

    base_rows = {"size": [], "information": []}
    removed = Counter()
    for row in source_rows:
        task = row["task"]
        pair = (row.get("query_a", ""), row.get("query_b", ""))
        key = tuple(sorted(pair)) if task == "size" else pair
        if key in heldout_pairs[task]:
            removed[task] += 1
            continue
        base_rows[task].append(row)
    control_rows = base_rows["size"] + base_rows["information"]
    treatment_rows = control_rows + aug_train["size"] + aug_train["information"]
    dev_rows = aug_dev["size"] + aug_dev["information"]

    ids = [row["id"] for row in treatment_rows + dev_rows]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate row IDs")
    if any(row["group"] in {r["group"] for r in treatment_rows} for row in dev_rows):
        raise ValueError("matched train/dev group leakage")
    for task in ("size", "information"):
        if len(aug_train[task]) != TRAIN_GROUPS_PER_TASK * 3 or len(aug_dev[task]) != DEV_GROUPS_PER_TASK * 3:
            raise AssertionError(f"unexpected augmentation row count for {task}")

    OUT.mkdir(parents=True)
    write_rows(OUT / "control-train.proof.jsonl", control_rows)
    write_rows(OUT / "treatment-train.proof.jsonl", treatment_rows)
    write_rows(OUT / "matched-dev.proof.jsonl", dev_rows)
    manifest = {
        "schema": "v4-matched-fact-flips-v1",
        "purpose": "one controlled training-data augmentation using exact same-query three-label minimal worlds",
        "source_train_file": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
        "source_train_sha256": sha_file(SOURCE),
        "source_test_or_dev_opened_by_generator": False,
        "selection": {
            "method": "sort train-only query-pair keys by sha256(task + NUL + key); first 12 pairs per task reserved for matched-dev, next 36 for augmentation train",
            "train_query_groups_per_task": TRAIN_GROUPS_PER_TASK,
            "dev_query_groups_per_task": DEV_GROUPS_PER_TASK,
            "heldout_pair_keys": {task: sorted([list(pair) for pair in pairs]) for task, pairs in heldout_pairs.items()},
            "heldout_original_rows_removed_from_both_arms": dict(removed),
        },
        "design": {
            "control": "original train rows after removing all rows for the held-out query-pair keys",
            "treatment": "identical control rows plus 36 training-only matched three-label query groups per task",
            "changed_factor": "matched fact-flip training rows only; same base checkpoint, architecture, optimizer rule, seed, update count, batch, workers, learning rate, loss and sampler",
            "size_worlds": "A>B, B>A, or A>C while query A>B is byte-identical",
            "information_worlds": "fixed one-place-per-person rule and query A@P; change one location fact to A@P, A@Q, or B@P",
            "runtime_solver": False,
        },
        "counts": {
            "source_train_rows": len(source_rows),
            "control_train_rows": len(control_rows),
            "treatment_train_rows": len(treatment_rows),
            "matched_train_rows": {task: len(aug_train[task]) for task in aug_train},
            "matched_dev_rows": {task: len(aug_dev[task]) for task in aug_dev},
            "control_rows_by_task": dict(Counter(row["task"] for row in control_rows)),
            "treatment_rows_by_task": dict(Counter(row["task"] for row in treatment_rows)),
            "dev_rows_by_task": dict(Counter(row["task"] for row in dev_rows)),
        },
        "files": {},
        "labels_independently_audited": True,
        "training_performed": False,
    }
    for name in ("control-train.proof.jsonl", "treatment-train.proof.jsonl", "matched-dev.proof.jsonl"):
        path = OUT / name
        manifest["files"][name] = {"rows": sum(1 for _ in path.open(encoding="utf-8")), "sha256": sha_file(path)}
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
