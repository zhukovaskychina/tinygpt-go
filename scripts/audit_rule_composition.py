#!/usr/bin/env python3
"""Independent checks for the E06 rule-composition package."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "data/reasoning-diagnostics/rule-composition-v1"
INIT = ROOT / "out/reasoning-expansion/real-bigvocab-v1/init-bigvocab-warm.json"
OPS = (">", "=", "<")
HELDOUT = {">=", "=<"}
BLOCK = set("已知比大小和一样是什么关系？大于等于无法确定，。：")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def split_pair(part: str) -> tuple[str, str]:
    for suffix in ("吗？", "？", "。"):
        if part.endswith(suffix):
            part = part[:-len(suffix)]
            break
    if part.endswith(("大", "小")):
        part = part[:-1]
    left, right = part.split("比", 1)
    return left, right


def names_in(question: str) -> set[str]:
    body = question[len("已知"):] if question.startswith("已知") else question
    if body.endswith("是什么关系？"):
        body = body[:-len("是什么关系？")]
    parts = body.split("。")
    found: set[str] = set()
    for part in parts[:-1]:
        if "比" in part:
            found |= set(split_pair(part))
        elif part.endswith("一样大") and "和" in part:
            left, right = part[:-3].split("和", 1)
            found |= {left, right}
    query = parts[-1]
    if "和" in query:
        found |= set(query.split("和", 1))
    return found


def compose(op1: str, op2: str) -> str:
    labels = {">": "大于", "=": "等于", "<": "小于"}
    if op1 == "=":
        return labels[op2]
    if op2 == "=":
        return labels[op1]
    if op1 == op2:
        return labels[op1]
    return "无法确定"


def main() -> None:
    manifest = json.loads((PKG / "manifest.json").read_text(encoding="utf-8-sig"))
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    assert manifest["status"] == "frozen-before-training"
    assert set(manifest["file_hashes"]) == {p.name for p in PKG.glob("*.jsonl")}
    for name, digest in manifest["file_hashes"].items():
        assert sha(PKG / name) == digest, f"hash drift: {name}"

    train = read_jsonl(PKG / "train.jsonl")
    assert len(train) == 20_000
    assert Counter(r["answer"] for r in train) == {"大于": 5000, "小于": 5000, "等于": 5000, "无法确定": 5000}
    assert all(r["combo"] not in HELDOUT for r in train), "held-out combo in training"
    assert set(r["combo"] for r in train) == {"".join(c) for c in
                                                 [(a, b) for a in OPS for b in OPS if a + b not in HELDOUT]}
    train_names: set[str] = set()
    for r in train:
        ops = r["combo"]
        assert compose(ops[0], ops[1]) == r["answer"], r["id"]
        assert r["messages"][0]["content"] == r["question"]
        assert r["messages"][1]["content"] == f"答案：{r['answer']}。"
        names = names_in(r["question"])
        assert names and all(2 <= len(n) <= 4 and set(n) <= vocab and not (set(n) & BLOCK) for n in names), r["id"]
        train_names |= names

    for name, expected_combos in (("seen-combos.test.jsonl", 7), ("heldout-combos.test.jsonl", 2)):
        rows = read_jsonl(PKG / name)
        test_names: set[str] = set()
        combos = set()
        for r in rows:
            ops = r["combo"]
            assert compose(ops[0], ops[1]) == r["answer"], (name, r["id"])
            combos.add(ops)
            test_names |= names_in(r["question"])
        if name.startswith("heldout"):
            assert combos == HELDOUT, combos
        else:
            assert len(combos) == expected_combos and not (combos & HELDOUT), combos
        assert not (test_names & train_names), f"entity overlap in {name}"
    print(json.dumps({"status": "ok", "train_combos": sorted({r["combo"] for r in train}),
                      "answers": dict(Counter(r["answer"] for r in train)),
                      "train_entities": len(train_names)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
