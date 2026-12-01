#!/usr/bin/env python3
"""Independent checks for the public-complexity size package."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "data/reasoning-diagnostics/size-complexity-v1"
INIT = ROOT / "out/reasoning-expansion/real-bigvocab-v1/init-bigvocab-warm.json"
PUBLIC = ROOT / "data/reasoning-expansion/v2/size-test.proof.jsonl"
PREFIX = "请根据已知信息回答。"
FACT_COUNTS = {2, 4, 6, 8, 10}


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse(question: str) -> tuple[list[tuple[str, str]], str, str]:
    body = question[len(PREFIX):]
    parts = body.split("。")
    query = parts[-1]
    assert query.endswith("大吗？"), query
    x, y = query[:-3].split("比", 1)
    facts = []
    for part in parts[:-1]:
        assert part.endswith("大"), part
        a, b = part[:-1].split("比", 1)
        facts.append((a, b))
    return facts, x, y


def derive(facts: list[tuple[str, str]], x: str, y: str) -> str:
    adj: dict[str, set[str]] = {}
    for a, b in facts:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set())

    def reach(start: str) -> set[str]:
        seen: set[str] = set()
        stack = [start]
        while stack:
            node = stack.pop()
            for nxt in adj.get(node, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen

    if y in reach(x):
        return "是"
    if x in reach(y):
        return "否"
    return "无法确定"


def main() -> None:
    manifest = json.loads((PKG / "manifest.json").read_text(encoding="utf-8-sig"))
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    public_entities = set()
    for row in read_jsonl(PUBLIC):
        facts, x, y = parse(row["question"])
        for a, b in facts:
            public_entities |= {a, b}
        public_entities |= {x, y}
    assert manifest["status"] == "frozen-before-training"
    for name, digest in manifest["file_hashes"].items():
        assert sha(PKG / name) == digest, f"hash drift: {name}"

    all_train_names: set[str] = set()
    for split, expected_rows in (("train", 20_000), ("dev", 2_000), ("test", 2_000)):
        rows = read_jsonl(PKG / f"{split}.jsonl")
        assert len(rows) == expected_rows, split
        answer_counts = Counter(r["answer"] for r in rows)
        assert set(answer_counts) == {"是", "否", "无法确定"}
        assert max(answer_counts.values()) - min(answer_counts.values()) <= 1
        names: set[str] = set()
        fact_counts = Counter()
        for r in rows:
            facts, x, y = parse(r["question"])
            fact_counts[len(facts)] += 1
            assert len(facts) in FACT_COUNTS, (split, r["id"], len(facts))
            assert derive(facts, x, y) == r["answer"], (split, r["id"])
            assert r["messages"][0]["content"] == r["question"]
            assert r["messages"][1]["content"] == f"推导：根据已知信息判断；答案：{r['answer']}。"
            row_names = {a for a, _ in facts} | {b for _, b in facts} | {x, y}
            assert all(2 <= len(n) <= 3 and set(n) <= vocab for n in row_names), r["id"]
            names |= row_names
        assert not (names & public_entities), f"{split} shares entities with the public test"
        if split == "train":
            all_train_names = names
        else:
            assert not (names & all_train_names), f"{split} shares entities with train"
        print(f"{split}: rows={len(rows)} names={len(names)} fact_counts={dict(sorted(fact_counts.items()))}")
    print(json.dumps({"status": "ok", "public_entities": len(public_entities)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
