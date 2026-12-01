#!/usr/bin/env python3
"""Independent checks for the frozen name-pool scaling package."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "data/reasoning-diagnostics/name-pool-scaling-v2"
SOURCE = ROOT / "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"
INIT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"
ARMS = ("pool008", "pool0160", "pool3200", "real173")
PREFIX = "请根据已知信息回答。"
NAME_RE = re.compile(r"([一-鿿]{2})比|比([一-鿿]{2})大")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_relation(question: str) -> tuple[str, str, str, str]:
    if not question.startswith(PREFIX):
        raise ValueError(f"unexpected prompt: {question}")
    pieces = question[len(PREFIX):].split("。")
    if len(pieces) != 2:
        raise ValueError(f"expected one fact and one query: {question}")
    fm = re.fullmatch(r"(.+)比(.+)大", pieces[0])
    qm = re.fullmatch(r"(.+)比(.+)大吗？", pieces[1])
    if not fm or not qm:
        raise ValueError(f"cannot parse relation syntax: {question}")
    return fm.group(1), fm.group(2), qm.group(1), qm.group(2)


def relation_kind(question: str) -> str:
    a, b, x, y = parse_relation(question)
    if (a, b) == (x, y):
        return "是"
    if (a, b) == (y, x):
        return "否"
    return "无法确定"


def part_names(part: str) -> set[str]:
    for suffix in ("吗？", "？", "。"):
        if part.endswith(suffix):
            part = part[:-len(suffix)]
            break
    if part.endswith("大"):
        part = part[:-1]
    if "比" not in part:
        return set()
    left, right = part.split("比", 1)
    return {left, right}


def names_in(row: dict) -> set[str]:
    found: set[str] = set()
    body = row["question"]
    if body.startswith(PREFIX):
        body = body[len(PREFIX):]
    for part in body.split("。"):
        found |= part_names(part)
    for key in ("query_subject", "query_object"):
        if row.get(key):
            found.add(row[key])
    return found


def main() -> None:
    manifest = json.loads((PKG / "manifest.json").read_text(encoding="utf-8-sig"))
    source = read_jsonl(SOURCE)
    init = json.loads(INIT.read_text(encoding="utf-8-sig"))
    vocab = set(init["vocabulary"])
    source_ids = [row["id"] for row in source]
    source_names = set().union(*(names_in(row) for row in source))
    assert manifest["status"] == "frozen-before-training"
    assert sha(SOURCE) == manifest["training_source_sha256"]
    assert sha(INIT) == manifest["init_sha256"]
    assert len(source) == 1600
    assert set(manifest["file_hashes"]) == {path.name for path in PKG.glob("*.jsonl")}
    for name, digest in manifest["file_hashes"].items():
        assert sha(PKG / name) == digest, f"hash drift: {name}"

    all_arm_text: dict[str, str] = {}
    distinct: dict[str, int] = {}
    for arm in ARMS:
        rows = read_jsonl(PKG / f"train.{arm}.jsonl")
        assert len(rows) == 1600, arm
        assert [row["id"] for row in rows] == source_ids, arm
        for original, renamed in zip(source, rows, strict=True):
            assert renamed["answer"] == original["answer"]
            assert renamed["category"] == original["category"]
            assert renamed["messages"][1]["content"] == original["messages"][1]["content"]
            assert renamed["question"] == renamed["messages"][0]["content"]
            assert relation_kind(renamed["question"]) == original["answer"], (arm, original["id"])
            assert len(names_in(renamed)) == len(names_in(original)), (arm, original["id"])
        arm_names = set().union(*(names_in(row) for row in rows))
        distinct[arm] = len(arm_names)
        assert arm_names.isdisjoint(source_names) or arm == "pool008", arm
        assert all(set(name) <= vocab for name in arm_names), arm
        all_arm_text[arm] = (PKG / f"train.{arm}.jsonl").read_text(encoding="utf-8-sig")
        probe = read_jsonl(PKG / f"fit-probe.{arm}.jsonl")
        probe_ids = {row["id"] for row in probe}
        assert len(probe) == 96 and probe_ids <= set(source_ids), arm
        answer_counts = Counter(row["answer"] for row in probe)
        assert set(answer_counts) == {"是", "否", "无法确定"}, (arm, answer_counts)
        assert all(count == 32 for count in answer_counts.values()), (arm, answer_counts)

    assert distinct == {"pool008": 8, "pool0160": 160, "pool3200": 3200, "real173": 173}, distinct
    assert manifest["arms"]["real173"]["distinct_names"] == 173

    for holdout_name in ("new-name-holdout.direct.jsonl", "real-name-holdout.direct.jsonl"):
        rows = read_jsonl(PKG / holdout_name)
        assert len(rows) == 48, holdout_name
        assert len({row["group"] for row in rows}) == 8
        labels = Counter(row["answer"] for row in rows)
        assert labels == {"是": 16, "否": 16, "无法确定": 16}, (holdout_name, labels)
        for row in rows:
            assert relation_kind(row["question"]) == row["answer"], (holdout_name, row["id"])
            assert row["messages"][1]["content"] == f"答案：{row['answer']}。"
            for name in names_in(row):
                assert set(name) <= vocab
                for arm in ARMS:
                    assert name not in all_arm_text[arm], (holdout_name, name, arm)

    synthetic_holdout = {n for row in read_jsonl(PKG / "new-name-holdout.direct.jsonl") for n in names_in(row)}
    real_holdout = {n for row in read_jsonl(PKG / "real-name-holdout.direct.jsonl") for n in names_in(row)}
    assert len(synthetic_holdout) == 24 and len(real_holdout) == 24
    assert not (synthetic_holdout & real_holdout)

    real_source = read_jsonl(PKG / "real-name-source.jsonl")
    assert len(real_source) == 197
    assert all(set(entry["name"]) <= vocab for entry in real_source)
    print(json.dumps({
        "status": "ok",
        "arms": distinct,
        "synthetic_holdout_names": len(synthetic_holdout),
        "real_holdout_names": len(real_holdout),
        "real_source_names": len(real_source),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
