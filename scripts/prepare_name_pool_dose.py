#!/usr/bin/env python3
"""Nested name-pool dose series at fixed 20,000 rows.

Pools are nested subsets of the same 3200-name synthetic family, so the only
variable between arms is how many distinct entity names the course exposes.
Rows, template, balanced labels and update budget are identical across arms.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "data/reasoning-diagnostics/name-pool-scaling-v2"
CAP = ROOT / "data/reasoning-diagnostics/name-pool-capacity-v1"
OUT = ROOT / "data/reasoning-diagnostics/name-pool-dose-v1"
ROWS = 20_000
SEED = 20261130
PREFIX = "请根据已知信息回答。"
SIZES = (8, 40, 160, 640, 3200)
ARMS = {f"dose{size:03d}": size for size in SIZES}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def split_pair(part: str) -> tuple[str, str]:
    for suffix in ("吗？", "？", "。"):
        if part.endswith(suffix):
            part = part[:-len(suffix)]
            break
    if part.endswith("大"):
        part = part[:-1]
    left, right = part.split("比", 1)
    return left, right


def names_in(question: str) -> set[str]:
    body = question[len(PREFIX):] if question.startswith(PREFIX) else question
    found: set[str] = set()
    for part in body.split("。"):
        found |= set(split_pair(part))
    return found


def relation(question: str) -> str:
    body = question[len(PREFIX):]
    fact, query = body.split("。")
    fa, fb = split_pair(fact)
    qa, qb = split_pair(query)
    if (fa, fb) == (qa, qb):
        return "是"
    if (fa, fb) == (qb, qa):
        return "否"
    return "无法确定"


def generate(pool: list[str], labels: list[str]) -> list[dict]:
    rows: list[dict] = []
    for index, label in enumerate(labels):
        rng = random.Random(SEED * 1_000_003 + index)
        a, b, c = rng.sample(pool, 3)
        fact = f"{a}比{b}大。"
        if label == "是":
            query = f"{a}比{b}大吗？"
        elif label == "否":
            query = f"{b}比{a}大吗？"
        else:
            query = f"{a}比{c}大吗？" if index % 2 == 0 else f"{c}比{a}大吗？"
        question = PREFIX + fact + query
        if relation(question) != label:
            raise ValueError(f"label mismatch at row {index}")
        group = f"dose-scene-{index:05d}"
        rows.append({
            "id": f"dose-{index:05d}", "task": "size", "category": f"size-label-{label}",
            "difficulty": "basic", "answer": label, "question": question,
            "group": group, "scene_group": group,
            "messages": [{"role": "user", "content": question},
                         {"role": "assistant", "content": f"答案：{label}。"}],
        })
    return rows


def fit_probe(rows: list[dict], per_label: int = 32) -> list[dict]:
    by_label: dict[str, list[dict]] = {}
    for row in rows:
        by_label.setdefault(row["answer"], []).append(row)
    picked: list[dict] = []
    for label in sorted(by_label):
        pool = by_label[label]
        step = len(pool) / per_label
        picked.extend(pool[int(i * step)] for i in range(per_label))
    return picked


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    base: set[str] = set()
    for row in read_jsonl(V2 / "train.pool3200.jsonl"):
        base |= names_in(row["question"])
    if len(base) != 3200:
        raise ValueError(f"expected 3200 family names, got {len(base)}")
    family = sorted(base)
    random.Random(SEED).shuffle(family)
    synthetic_holdout = set().union(*(names_in(row["question"]) for row in read_jsonl(V2 / "new-name-holdout.direct.jsonl")))
    real_holdout = set().union(*(names_in(row["question"]) for row in read_jsonl(CAP / "real-name-holdout.direct.jsonl")))
    if set(family) & synthetic_holdout or set(family) & real_holdout:
        raise ValueError("holdout name inside the dose family")

    labels = ["是"] * 6_666 + ["否"] * 6_667 + ["无法确定"] * 6_667
    random.Random(SEED).shuffle(labels)
    OUT.mkdir(parents=True)
    files: dict[str, str] = {}
    arm_info: dict[str, dict] = {}
    for arm, size in ARMS.items():
        pool = family[:size]
        rows = generate(pool, labels)
        files[f"train.{arm}.jsonl"] = write_jsonl(OUT / f"train.{arm}.jsonl", rows)
        files[f"fit-probe.{arm}.jsonl"] = write_jsonl(OUT / f"fit-probe.{arm}.jsonl", fit_probe(rows))
        arm_info[arm] = {"pool_size": size, "distinct_questions": len({row["question"] for row in rows}),
                         "distinct_names_in_rows": len({n for row in rows for n in names_in(row["question"])})}

    manifest = {
        "schema": "name-pool-dose-v1",
        "status": "frozen-before-training",
        "hypothesis": "Holding rows, labels and budget fixed, holdout transfer should improve with pool size until the pool stops being fittable, then decline.",
        "intervention": "Nested subsets of one 3200-name synthetic family; identical 20,000 rows, balanced labels, template, init and update budget.",
        "seed": SEED,
        "rows_per_arm": ROWS,
        "label_counts": {"是": 6666, "否": 6667, "无法确定": 6667},
        "pool_family": "sorted distinct names of name-pool-scaling-v2 train.pool3200.jsonl",
        "arms": arm_info,
        "holdouts": {
            "synthetic": str((V2 / "new-name-holdout.direct.jsonl").relative_to(ROOT)).replace("\\", "/"),
            "synthetic_sha256": sha((V2 / "new-name-holdout.direct.jsonl").read_bytes()),
            "real": str((CAP / "real-name-holdout.direct.jsonl").relative_to(ROOT)).replace("\\", "/"),
            "real_sha256": sha((CAP / "real-name-holdout.direct.jsonl").read_bytes()),
        },
        "file_hashes": files,
        "limitations": [
            "the family is shuffled once with the package seed; prefixes are nested random subsets",
            "the loss profile must match the name-pool-capacity GPU run (torch full-target CE) for comparability",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"arms": arm_info}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
