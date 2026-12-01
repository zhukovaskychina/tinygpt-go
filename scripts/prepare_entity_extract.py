#!/usr/bin/env python3
"""Entity and attribute extraction from short stories.

Queries:
- people : who is mentioned (order of appearance)
- value  : one person's amount of one attribute
- max/min: who has the most/least of one attribute

Stories may contain a distractor attribute. Answers are deterministic.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-entity-extract/v1"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
SEED = 20261201
PREFIX = "【抽取】"
LEAD = "青白黑红绿蓝紫灰金银铜铁花草木石山水云雨雪风星月天地海河湖江林森沙岛岸峰谷洞井泉溪潮春夏秋冬东西南北中"
TAIL = "球盒杯灯书窗门笔纸帽衣鞋桌桥楼塔城村乡州府县镇街巷道路山川海湖泉溪谷峰岭崖洞井田林石沙土"
BLOCK = set("请根据已知信息回答。答案：比大小和吗是否无法确定在，；？。：推导根据已知事实判断")
ATTRS = {
    "apple": {"unit": "个苹果", "q": "有几个苹果"},
    "book": {"unit": "本书", "q": "有几本书"},
    "candy": {"unit": "颗糖", "q": "有几颗糖"},
    "ball": {"unit": "个球", "q": "有几个球"},
    "money": {"unit": "元", "q": "有多少元"},
    "age": {"unit": "岁", "q": "今年几岁"},
}
TRAIN_ATTRS = ("apple", "book", "candy", "ball", "money")
HOLDOUT_ATTRS = ("age",)


def build_pools(vocab: set[str]) -> dict[str, list[str]]:
    lead = [c for c in LEAD if c in vocab and c not in BLOCK]
    tail = [c for c in TAIL if c in vocab and c not in BLOCK]
    names = [a + b for a, b in ((a, b) for a in lead for b in tail)]
    names = [n for n in dict.fromkeys(names) if set(n) <= vocab and not (set(n) & BLOCK)]
    random.Random(SEED).shuffle(names)
    return {"train": names[:1200], "dev": names[1200:1700], "holdout": names[1700:2200]}


def scene(rng: random.Random, pool: list[str], index: int, attr: str, heldout: bool) -> list[dict]:
    people = rng.sample(pool, 4 if heldout else rng.choice((2, 3, 4)))
    unit = ATTRS[attr]["unit"]
    values = {p: rng.randint(1, 50) for p in people}
    facts = [f"{p}有{values[p]}{unit}。" if attr != "age" else f"{p}今年{values[p]}岁。" for p in people]
    if rng.random() < 0.4:
        other = rng.choice([a for a in TRAIN_ATTRS if a != attr])
        op = people[0]
        distractor = f"{op}有{rng.randint(1, 20)}{ATTRS[other]['unit']}。"
        facts.insert(rng.randrange(len(facts) + 1), distractor)
    kinds = ("people", "value", "max", "min")
    out = []
    for kind in kinds:
        if kind == "people":
            q = PREFIX + "".join(facts) + "这句话里提到了谁？"
            answer = "和".join(people)
            chain = "按出现顺序"
        elif kind == "value":
            sub = rng.choice(people)
            q = PREFIX + "".join(facts) + f"{sub}{ATTRS[attr]['q']}？"
            answer = f"{values[sub]}{unit}"
            chain = "直接读取"
        elif kind == "max":
            top = max(values, key=values.get)
            q = PREFIX + "".join(facts) + f"谁的{attr_name(attr)}最多？"
            answer = top
        else:
            low = min(values, key=values.get)
            q = PREFIX + "".join(facts) + f"谁的{attr_name(attr)}最少？"
            answer = low
        target = f"{answer}。"
        g = f"ee-group-{index}"
        out.append({
            "id": f"ee-{index:07d}-{kind}", "task": "entity-extract", "category": f"ee-{kind}",
            "difficulty": "extract", "template": kind, "answer": answer, "question": q,
            "facts": facts, "attribute": attr, "group": g, "counterfactual_group": g,
            "messages": [{"role": "user", "content": q},
                         {"role": "assistant", "content": target}],
        })
    return out


def attr_name(attr: str) -> str:
    return {"apple": "苹果", "book": "书", "candy": "糖", "ball": "球", "money": "钱", "age": "年龄"}[attr]


def generate(pool: list[str], rows: int, index0: int, heldout: bool) -> list[dict]:
    rng = random.Random(SEED + index0)
    attrs = HOLDOUT_ATTRS if heldout else TRAIN_ATTRS
    out: list[dict] = []
    i = 0
    while len(out) < rows:
        out.extend(scene(rng, pool, index0 + i, attrs[i % len(attrs)], heldout))
        i += 1
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-rows", type=int, default=100_000)
    ap.add_argument("--dev-rows", type=int, default=5_000)
    ap.add_argument("--holdout-rows", type=int, default=5_000)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    vocab = set(VOCAB.read_text(encoding="utf-8"))
    vocab.discard("﻿")
    if not set("抽取") <= vocab:
        raise ValueError("抽/取 missing from vocabulary")
    pools = build_pools(vocab)
    OUT.mkdir(parents=True)
    train = generate(pools["train"], args.train_rows, 0, False)
    dev = generate(pools["dev"], args.dev_rows, 30_000_000, False)
    holdout = generate(pools["holdout"], args.holdout_rows, 40_000_000, True)

    def dump(name, rows):
        h = hashlib.sha256()
        with (OUT / name).open("wb") as fh:
            for row in rows:
                raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                fh.write(raw); h.update(raw)
        return h.hexdigest()

    files = {"train.jsonl": dump("train.jsonl", train),
             "dev.jsonl": dump("dev.jsonl", dev),
             "holdout.jsonl": dump("holdout.jsonl", holdout)}
    manifest = {
        "schema": "reasoning-entity-extract-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "pools": {k: len(v) for k, v in pools.items()},
        "counts": {"train": len(train), "dev": len(dev), "holdout": len(holdout)},
        "train_attributes": list(TRAIN_ATTRS),
        "holdout_attributes": list(HOLDOUT_ATTRS),
        "design": "people/value/max/min extraction from short stories with optional distractor attribute",
        "prompt": PREFIX,
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["counts"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
