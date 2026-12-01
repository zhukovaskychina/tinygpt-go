#!/usr/bin/env python3
"""Independent checks for the real-entity information package."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "data/reasoning-diagnostics/real-entity-information-v1"
INIT = ROOT / "out/reasoning-expansion/real-entity-information-v1/info-warm-4161.json"
PREFIX = "请根据已知信息回答。"
PREMISE = "每个人只能在一个地方。"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse(question: str):
    body = question[len(PREFIX):]
    assert body.startswith(PREMISE), question[:60]
    body = body[len(PREMISE):]
    fact, query = body.split("。")
    fact += "。"
    if "只能在" in fact:
        kind = "or"
        ent, ls = fact[:-1].split("只能在")
        locs = tuple(ls.split("或"))
    elif "不在" in fact:
        kind = "neg"
        ent, ls = fact[:-1].split("不在")
        locs = (ls,)
    else:
        kind = "pos"
        ent, ls = fact[:-1].split("在")
        locs = (ls,)
    neg = query.startswith(ent + "不在")
    rest = query[len(ent):]
    rest = rest[2:] if rest.startswith("不在") else rest[1:]
    q = rest[:-2]
    return kind, ent, locs, neg, q


def rule(kind, locs, neg, q):
    inside = q in locs
    if kind == "pos":
        return ("否" if neg else "是") if inside else ("是" if neg else "否")
    if kind == "neg":
        return ("是" if neg else "否") if inside else "无法确定"
    return "无法确定" if inside else ("是" if neg else "否")


def main() -> None:
    manifest = json.loads((PKG / "manifest.json").read_text(encoding="utf-8-sig"))
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    assert manifest["status"] == "frozen-before-training"
    assert manifest["rows"] == 20_000
    for name, digest in manifest["file_hashes"].items():
        assert sha(PKG / name) == digest, f"hash drift: {name}"

    train = read_jsonl(PKG / "train.jsonl")
    assert len(train) == 20_000
    assert Counter(row["answer"] for row in train) == {"是": 6666, "否": 6667, "无法确定": 6667}
    train_entities: set[str] = set()
    kinds = Counter()
    for row in train:
        kind, ent, locs, neg, q = parse(row["question"])
        assert rule(kind, locs, neg, q) == row["answer"], row["id"]
        assert row["messages"][0]["content"] == row["question"]
        assert row["messages"][1]["content"] == f"答案：{row['answer']}。"
        assert set(row["question"]) <= vocab, row["id"]
        train_entities.add(ent)
        kinds[(kind, neg, q in locs)] += 1

    holdout = read_jsonl(PKG / "holdout.direct.jsonl")
    assert len(holdout) == 48
    assert Counter(row["answer"] for row in holdout) == {"是": 16, "否": 16, "无法确定": 16}
    holdout_entities = set()
    for row in holdout:
        kind, ent, locs, neg, q = parse(row["question"])
        assert rule(kind, locs, neg, q) == row["answer"], row["id"]
        assert set(row["question"]) <= vocab
        holdout_entities.add(ent)
    assert len(holdout_entities) == 16
    assert not (holdout_entities & train_entities)
    probe = read_jsonl(PKG / "fit-probe.jsonl")
    assert len(probe) == 96 and Counter(row["answer"] for row in probe) == {"是": 32, "否": 32, "无法确定": 32}
    print(json.dumps({"status": "ok", "train_entities": len(train_entities),
                      "holdout_entities": len(holdout_entities),
                      "construction_counts": {f"{k[0]}|neg={k[1]}|inside={k[2]}": v for k, v in kinds.items()}},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
