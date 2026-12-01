#!/usr/bin/env python3
"""Real-entity information-insufficiency course under the 4,161 vocabulary.

Task family is the verified one from reasoning-information-or-focus:
- premise: 每个人只能在一个地方。
- facts: X在L。 / X不在L。 / X只能在L1或L2。
- queries: X在Q吗？ / X不在Q吗？
- answers: 是 / 否 / 无法确定.

Entity names are the real NER-mined names used by the big-vocabulary comparison
course. Locations stay as 0地..9地 so the task itself is unchanged.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIG = ROOT / "data/reasoning-diagnostics/real-entity-bigvocab-v1"
OUT = ROOT / "data/reasoning-diagnostics/real-entity-information-v1"
ROWS = 20_000
SEED = 20261130
PREFIX = "请根据已知信息回答。"
PREMISE = "每个人只能在一个地方。"
LOCATIONS = [f"{i}地" for i in range(10)]
CONSTRUCTIONS = {
    "是": [("pos", False, True), ("pos", True, False), ("neg", True, True), ("or", True, False)],
    "否": [("pos", False, False), ("pos", True, True), ("neg", False, True), ("or", False, False)],
    "无法确定": [("neg", False, False), ("neg", True, False), ("or", False, True), ("or", True, True)],
}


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


def names_in_question(question: str) -> set[str]:
    body = question[len(PREFIX):] if question.startswith(PREFIX) else question
    found: set[str] = set()
    for part in body.split("。"):
        found |= set(split_pair(part))
    return found


def info_rule(kind: str, locs: tuple[str, ...], neg: bool, q: str) -> str:
    inside = q in locs
    if kind == "pos":
        return ("否" if neg else "是") if inside else ("是" if neg else "否")
    if kind == "neg":
        return ("是" if neg else "否") if inside else "无法确定"
    return "无法确定" if inside else ("是" if neg else "否")


def make_row(index: int, label: str, construction, entity: str, rng: random.Random) -> dict:
    kind, neg, inside = construction
    if kind == "or":
        l1, l2 = rng.sample(LOCATIONS, 2)
        locs = (l1, l2)
        fact = f"{entity}只能在{l1}或{l2}。"
        if inside:
            q = rng.choice(locs)
        else:
            q = rng.choice([x for x in LOCATIONS if x not in locs])
    else:
        l = rng.choice(LOCATIONS)
        locs = (l,)
        fact = f"{entity}在{l}。" if kind == "pos" else f"{entity}不在{l}。"
        if inside:
            q = l
        else:
            q = rng.choice([x for x in LOCATIONS if x != l])
    query = f"{entity}{'不在' if neg else '在'}{q}吗？"
    answer = info_rule(kind, locs, neg, q)
    if answer != label:
        raise ValueError(f"construction mismatch at {index}: {fact}{query} -> {answer}, expected {label}")
    question = PREFIX + PREMISE + fact + query
    group = f"info-scene-{index:05d}"
    return {
        "id": f"info-{index:05d}", "task": "information", "category": f"information-label-{label}",
        "difficulty": "basic", "answer": answer, "question": question,
        "group": group, "scene_group": group, "template": {"pos": 0, "neg": 1, "or": 2}[kind],
        "messages": [{"role": "user", "content": question},
                     {"role": "assistant", "content": f"答案：{answer}。"}],
    }


def make_holdout(entities: list[str], seed: int) -> list[dict]:
    rows: list[dict] = []
    labels = ["是"] * 16 + ["否"] * 16 + ["无法确定"] * 16
    random.Random(seed).shuffle(labels)
    counters = {label: 0 for label in CONSTRUCTIONS}
    for index, (entity, label) in enumerate(zip(entities * 3, labels, strict=True)):
        construction = CONSTRUCTIONS[label][counters[label] % 4]
        counters[label] += 1
        rng = random.Random(seed * 1_000_003 + index)
        row = make_row(index, label, construction, entity, rng)
        row["id"] = f"info-holdout-{index:02d}"
        row["group"] = f"info-holdout-{index:02d}"
        row["scene_group"] = row["group"]
        rows.append(row)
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
    family: set[str] = set()
    for row in read_jsonl(BIG / "train.realall.jsonl"):
        body = row["question"][len(PREFIX):]
        fact, query = body.split("。")
        family.add(fact[:-1].split("比", 1)[0])
        family.add(fact[:-1].split("比", 1)[1])
    family = sorted(family)
    random.Random(SEED).shuffle(family)
    holdout_entities = family[:16]
    pool = family[16:]

    labels = ["是"] * 6_666 + ["否"] * 6_667 + ["无法确定"] * 6_667
    random.Random(SEED).shuffle(labels)
    rows: list[dict] = []
    counters = {label: 0 for label in CONSTRUCTIONS}
    for index, label in enumerate(labels):
        construction = CONSTRUCTIONS[label][counters[label] % 4]
        counters[label] += 1
        rng = random.Random(SEED * 1_000_003 + index)
        entity = rng.choice(pool)
        rows.append(make_row(index, label, construction, entity, rng))

    holdout = make_holdout(holdout_entities, SEED)
    OUT.mkdir(parents=True)
    files = {
        "train.jsonl": write_jsonl(OUT / "train.jsonl", rows),
        "fit-probe.jsonl": write_jsonl(OUT / "fit-probe.jsonl", fit_probe(rows)),
        "holdout.direct.jsonl": write_jsonl(OUT / "holdout.direct.jsonl", holdout),
    }
    manifest = {
        "schema": "real-entity-information-v1",
        "status": "frozen-before-training",
        "hypothesis": "A 649-vocabulary information checkpoint extended to 4,161 and briefly fine-tuned on real entity names should retain the information rule and transfer to unseen real entities.",
        "seed": SEED,
        "rows": ROWS,
        "label_counts": {"是": 6666, "否": 6667, "无法确定": 6667},
        "entity_pool": len(pool),
        "holdout_entities": holdout_entities,
        "holdout_rows": len(holdout),
        "locations": LOCATIONS,
        "task_family": "reasoning-information-or-focus (verified on all 1,792 rows)",
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "pool": len(pool), "holdout": len(holdout),
                      "files": files}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
