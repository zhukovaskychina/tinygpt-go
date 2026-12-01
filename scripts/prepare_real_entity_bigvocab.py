#!/usr/bin/env python3
"""Real-entity dose series under the expanded 4,159-character vocabulary.

Every entity string is mined from the external Chinese NER corpora
(MSRA / CLUENER / Boson / Resume / Weibo / People's Daily NER). No synthetic
names and no 球-style tokens are used. Pools are nested random prefixes of one
shuffled entity family, so the only variable is how many distinct real
entities the course exposes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "data/reasoning-diagnostics/name-pool-scaling-v2"
CAP = ROOT / "data/reasoning-diagnostics/name-pool-capacity-v1"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
OUT = ROOT / "data/reasoning-diagnostics/real-entity-bigvocab-v1"
ROWS = 20_000
SEED = 20261130
PREFIX = "请根据已知信息回答。"
BLOCK = set("请根据已知信息回答。答案：比大吗是否无法确定在，；？0123456789 "
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz《》�")
PERSON = {"PER", "PERSON", "NAME", "person_name", "name"}
PLACE = {"LOC", "GPE", "LOCATION", "location", "address"}
ORG = {"ORG", "ORGANIZATION", "organization", "company", "company_name", "org_name", "government"}
SIZES = (8, 64, 256, 1024, 4096, None)  # None = all remaining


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


def usable(name: str, vocab: set[str]) -> bool:
    return (2 <= len(name) <= 4 and all("一" <= ch <= "鿿" for ch in name)
            and set(name) <= vocab and not (set(name) & BLOCK))


def mine(paths: list[Path], vocab: set[str], banned: set[str]) -> set[str]:
    names: set[str] = set()
    for path in paths:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            for ent in row.get("entity_list") or []:
                name = ent.get("entity") or ""
                etype = ent.get("entity_type") or ""
                if etype in PERSON | PLACE | ORG and usable(name, vocab) and name not in banned:
                    names.add(name)
    return names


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
        group = f"real-scene-{index:05d}"
        rows.append({
            "id": f"real-{index:05d}", "task": "size", "category": f"size-label-{label}",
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
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpora", nargs="+", required=True)
    args = parser.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    vocab = set(VOCAB.read_text(encoding="utf-8"))
    vocab.discard("﻿")
    holdout_names: set[str] = set()
    for path in (V2 / "new-name-holdout.direct.jsonl", CAP / "real-name-holdout.direct.jsonl"):
        for row in read_jsonl(path):
            holdout_names |= names_in(row["question"])
    family = sorted(mine([Path(path) for path in args.corpora], vocab, holdout_names))
    random.Random(SEED).shuffle(family)
    if len(family) < 4096:
        raise ValueError(f"need at least 4096 real entities, mined {len(family)}")

    labels = ["是"] * 6_666 + ["否"] * 6_667 + ["无法确定"] * 6_667
    random.Random(SEED).shuffle(labels)
    OUT.mkdir(parents=True)
    files: dict[str, str] = {}
    arm_info: dict[str, dict] = {}
    for size in SIZES:
        arm = "realall" if size is None else f"real{size:04d}"
        pool = family if size is None else family[:size]
        rows = generate(pool, labels)
        files[f"train.{arm}.jsonl"] = write_jsonl(OUT / f"train.{arm}.jsonl", rows)
        files[f"fit-probe.{arm}.jsonl"] = write_jsonl(OUT / f"fit-probe.{arm}.jsonl", fit_probe(rows))
        arm_info[arm] = {"pool_size": len(pool), "distinct_questions": len({row["question"] for row in rows}),
                         "distinct_names_in_rows": len({n for row in rows for n in names_in(row["question"])})}

    manifest = {
        "schema": "real-entity-bigvocab-v1",
        "status": "frozen-before-training",
        "hypothesis": "With all names drawn from real NER corpora and the vocabulary expanded to cover them, increasing the number of distinct real entities should stop name lookup and force structural binding.",
        "intervention": "Nested random prefixes of one shuffled real-entity family under the 4,159-character vocabulary; identical 20,000 rows, balanced labels, template, init and update budget.",
        "seed": SEED,
        "rows_per_arm": ROWS,
        "label_counts": {"是": 6666, "否": 6667, "无法确定": 6667},
        "vocabulary": str(VOCAB.relative_to(ROOT)).replace("\\", "/"),
        "vocabulary_chars": len(vocab),
        "family_size": len(family),
        "arms": arm_info,
        "holdouts": {
            "synthetic": str((V2 / "new-name-holdout.direct.jsonl").relative_to(ROOT)).replace("\\", "/"),
            "synthetic_sha256": sha((V2 / "new-name-holdout.direct.jsonl").read_bytes()),
            "real": str((CAP / "real-name-holdout.direct.jsonl").relative_to(ROOT)).replace("\\", "/"),
            "real_sha256": sha((CAP / "real-name-holdout.direct.jsonl").read_bytes()),
        },
        "corpora": {str(Path(path)): sha(Path(path).read_bytes()) for path in args.corpora},
        "file_hashes": files,
        "limitations": [
            "the expanded vocabulary requires a fresh random init; nothing carries over from the 649-character checkpoints",
            "entity strings are 2-4 characters, so sequence lengths differ from the earlier 2-character courses",
            "the source NER corpora carry their own upstream licences, which this repository does not restate; the corpora are not committed",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"family_size": len(family), "arms": arm_info}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
