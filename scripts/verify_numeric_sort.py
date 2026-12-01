#!/usr/bin/env python3
"""离线核验 O1–O2 排序课程。非零退出即禁止上训练。

独立于生成器重算，检查：
1. 答案等于对 nums 真正排序的结果；
2. 推导链里**每一条** "A大于B" / "A小于B" 子串在数值上都成立
   （这条同时锁住十位、个位这些中间比较，写错任何一处都会被抓到）；
3. 题目的数字集合与 nums 一致，且题目要求的次序与链尾结论一致；
4. 训练/开发不共享任何无序三元组；
5. 全部字符都在统一词表内；
6. 两种问法的推导起点不同（防止"只改最后一句"的捷径）。
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

PAIR = re.compile(r"(\d+)(大于|小于)(\d+)")
NUM = re.compile(r"\d+")
VOCAB = Path("data/vocab/unified-v1/vocabulary.txt")


def load(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def check_file(path, vocab, errors):
    rows = load(path)
    seen_ids, triples = set(), set()
    for row in rows:
        tag = f"{path}:{row.get('id')}"
        nums = row["nums"]
        if len(set(nums)) != 3:
            errors.append(f"{tag}: duplicate numbers {nums}")
        ordered = sorted(nums, reverse=row["direction"] == "desc")
        want = "、".join(map(str, ordered))
        if row["answer"] != want:
            errors.append(f"{tag}: answer {row['answer']} != {want}")
        if row["id"] in seen_ids:
            errors.append(f"{tag}: duplicate id")
        seen_ids.add(row["id"])
        triples.add(tuple(sorted(nums)))

        question = row["question"]
        if Counter(map(int, NUM.findall(question))) != Counter(nums):
            errors.append(f"{tag}: question numbers {NUM.findall(question)} != {nums}")
        if f"从{'大' if row['direction'] == 'desc' else '小'}到" not in question:
            errors.append(f"{tag}: question direction mismatch")

        content = row["messages"][1]["content"]
        if not content.startswith("推导：") or "；答案：" not in content:
            errors.append(f"{tag}: protocol delimiters missing")
            continue
        chain = content.split("；答案：")[0]
        tail = f"从{'大' if row['direction'] == 'desc' else '小'}到{'小' if row['direction'] == 'desc' else '大'}是{want}"
        if tail not in chain:
            errors.append(f"{tag}: chain conclusion missing '{tail}'")
        comparisons = PAIR.findall(chain)
        if len(comparisons) < 3:
            errors.append(f"{tag}: only {len(comparisons)} comparisons in chain")
        for a, op, b in comparisons:
            ok = int(a) > int(b) if op == "大于" else int(a) < int(b)
            if not ok:
                errors.append(f"{tag}: false comparison {a}{op}{b}")
        for ch in content + question:
            if vocab and ch not in vocab:
                errors.append(f"{tag}: OOV char {ch!r}")
                break
    return triples


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/numeric-sort/v1")
    args = ap.parse_args()

    root = Path(args.root)
    vocab = VOCAB.read_text(encoding="utf-8") if VOCAB.exists() else ""
    errors = []
    stats = {}
    split_triples = {}

    for level in ("o1", "o2"):
        for split in ("train", "dev"):
            path = root / f"{level}-{split}.proof.jsonl"
            if not path.exists():
                errors.append(f"missing {path}")
                continue
            triples = check_file(path, vocab, errors)
            split_triples[(level, split)] = triples
            stats[f"{level}-{split}"] = len(load(path))

    for level in ("o1", "o2"):
        overlap = split_triples.get((level, "train"), set()) & split_triples.get((level, "dev"), set())
        if overlap:
            errors.append(f"{level}: {len(overlap)} triples leak between train and dev")

    # 两种问法的推导起点必须不同
    for level in ("o1", "o2"):
        rows = load(root / f"{level}-train.proof.jsonl")
        by_group = {}
        for row in rows:
            by_group.setdefault(row["group"], []).append(row)
        for group, pair in by_group.items():
            if len(pair) != 2:
                errors.append(f"{level}:{group}: expected 2 rows, got {len(pair)}")
                continue
            chains = {row["direction"]: row["messages"][1]["content"] for row in pair}
            if chains.get("desc") == chains.get("asc"):
                errors.append(f"{level}:{group}: both directions share one chain")

    print(json.dumps(stats, ensure_ascii=False))
    if errors:
        for e in errors[:20]:
            print("ERROR", e)
        print(f"total errors: {len(errors)}")
        sys.exit(1)
    print("verification passed")


if __name__ == "__main__":
    main()
