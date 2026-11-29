#!/usr/bin/env python3
"""Independent checks for the frozen entity-permutation transfer experiment."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "data/reasoning-diagnostics/entity-permutation-transfer-v1"
SOURCE = ROOT / "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"
INIT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_relation(question: str) -> tuple[str, str, str, str]:
    prefix = "请根据已知信息回答。"
    if not question.startswith(prefix):
        raise ValueError(f"unexpected prompt: {question}")
    pieces = question[len(prefix):].split("。")
    if len(pieces) != 2:
        raise ValueError(f"expected one fact and one query: {question}")
    fm = re.fullmatch(r"(.+)比(.+)大", pieces[0])
    qm = re.fullmatch(r"(.+)比(.+)大吗？", pieces[1])
    if not fm or not qm:
        raise ValueError(f"cannot parse relation syntax: {question}")
    return fm.group(1), fm.group(2), qm.group(1), qm.group(2)


def answer_for(question: str) -> str:
    a, b, x, y = parse_relation(question)
    if (a, b) == (x, y):
        return "是"
    if (a, b) == (y, x):
        return "否"
    return "无法确定"


def main() -> None:
    manifest = json.loads((PKG / "manifest.json").read_text(encoding="utf-8-sig"))
    source, train = read_jsonl(SOURCE), read_jsonl(PKG / "train.entity-permuted.jsonl")
    holdout = read_jsonl(PKG / "new-name-pair-and-unknown-holdout.direct.jsonl")
    mappings = json.loads((PKG / "entity-mappings.json").read_text(encoding="utf-8-sig"))
    init = json.loads(INIT.read_text(encoding="utf-8-sig"))
    vocab = set(init["vocabulary"])
    source_names = {name for row in source for name in (row["query_subject"], row["query_object"])}
    alias_pool = set(manifest["training_alias_pool"])
    holdout_names = set(manifest["heldout_names"])
    train_text = (PKG / "train.entity-permuted.jsonl").read_text(encoding="utf-8-sig")
    assert manifest["status"] == "frozen-before-training"
    assert len(source) == len(train) == 1600 and len(holdout) == 48
    assert sha(SOURCE) == manifest["training_source_sha256"]
    assert sha(PKG / "train.entity-permuted.jsonl") == manifest["file_hashes"]["train.entity-permuted.jsonl"]
    assert sha(PKG / "new-name-pair-and-unknown-holdout.direct.jsonl") == manifest["file_hashes"]["new-name-pair-and-unknown-holdout.direct.jsonl"]
    assert sha(PKG / "entity-mappings.json") == manifest["file_hashes"]["entity-mappings.json"]
    assert [row["id"] for row in source] == [row["id"] for row in train]
    assert [entry["id"] for entry in mappings] == [row["id"] for row in source]
    assert len(alias_pool) == 8 and len(holdout_names) == 24 and not alias_pool & holdout_names
    assert alias_pool.isdisjoint(source_names) and all(name not in SOURCE.read_text(encoding="utf-8-sig") for name in alias_pool)
    assert all(len(name) == 2 and set(name) <= vocab for name in alias_pool | holdout_names)
    assert all(name not in train_text for name in holdout_names)
    assert manifest["heldout_new_names_absent_from_treatment_train"] is True
    assert Counter(row["answer"] for row in source) == Counter(row["answer"] for row in train)

    for original, renamed, record in zip(source, train, mappings, strict=True):
        mapping = record["mapping"]
        assert set(mapping) == source_names and set(mapping.values()) == alias_pool
        assert renamed["answer"] == original["answer"] and renamed["category"] == original["category"]
        assert answer_for(renamed["question"]) == renamed["answer"]
        assert renamed["question"] == renamed["messages"][0]["content"]
        assert renamed["messages"][1]["content"] == f"答案：{renamed['answer']}。"

    groups: dict[str, list[dict]] = defaultdict(list)
    for row in holdout:
        groups[row["group"]].append(row)
        assert answer_for(row["question"]) == row["answer"]
        assert row["messages"][0]["content"] == row["question"]
    assert len(groups) == 8 and all(len(group) == 6 for group in groups.values())
    used_holdout_names: set[str] = set()
    for group in groups.values():
        labels = Counter(row["answer"] for row in group)
        assert labels == Counter({"是": 2, "否": 2, "无法确定": 2})
        names = {name for row in group for name in parse_relation(row["question"])[:2] + parse_relation(row["question"])[2:]}
        assert len(names) == 3 and names <= holdout_names
        assert not (used_holdout_names & names)
        used_holdout_names.update(names)
        facts = {parse_relation(row["question"])[:2] for row in group}
        assert facts == {(parse_relation(group[0]["question"])[0], parse_relation(group[0]["question"])[1]),
                         (parse_relation(group[2]["question"])[0], parse_relation(group[2]["question"])[1])}
    assert used_holdout_names == holdout_names

    print(json.dumps({"status": "PASS", "train_rows": len(train), "labels": dict(Counter(r["answer"] for r in train)),
                      "alias_names": len(alias_pool), "holdout_groups": len(groups), "holdout_rows": len(holdout),
                      "holdout_labels": dict(Counter(r["answer"] for r in holdout)), "OOV_chars": 0,
                      "holdout_names_in_train": sorted(n for n in holdout_names if n in train_text)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
