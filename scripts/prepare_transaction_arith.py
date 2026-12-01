#!/usr/bin/env python3
"""Transaction and backward arithmetic with explicit reasoning chains.

Families:
- take-backward : B took k from A; A now has n; how many did A have?
- give-forward  : A had m, gave k; how many now?
- equation-word : A had x, gave k, now n; x = ?
- two-transfer  : two transfers, backward from the final amount

Targets include the chain: 推导：...；答案：X。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-transaction-arith/v1"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
SEED = 20261201
PREFIX = "【推导】"
LEAD = "青白黑红绿蓝紫灰金银铜铁花草木石山水云雨雪风星月天地海河湖江林森沙岛岸峰谷洞井泉溪潮春夏秋冬东西南北中"
TAIL = "球盒杯灯书窗门笔纸帽衣鞋桌桥楼塔城村乡州府县镇街巷道路山川海湖泉溪谷峰岭崖洞井田林石沙土"
BLOCK = set("请根据已知信息回答。答案：比大小和吗是否无法确定在，；？。：推导根据已知事实判断")
ATTRS = {
    "apple": {"unit": "个苹果", "q": "几个苹果", "have": "有{}个苹果"},
    "book": {"unit": "本书", "q": "几本书", "have": "有{}本书"},
    "candy": {"unit": "颗糖", "q": "几颗糖", "have": "有{}颗糖"},
    "ball": {"unit": "个球", "q": "几个球", "have": "有{}个球"},
    "money": {"unit": "元", "q": "多少元", "have": "有{}元"},
}
TRAIN_ATTRS = ("apple", "book", "candy", "ball")
HOLDOUT_ATTRS = ("money",)


def build_pools(vocab: set[str]) -> dict[str, list[str]]:
    lead = [c for c in LEAD if c in vocab and c not in BLOCK]
    tail = [c for c in TAIL if c in vocab and c not in BLOCK]
    names = [a + b for a, b in ((a, b) for a in lead for b in tail)]
    names = [n for n in dict.fromkeys(names) if set(n) <= vocab and not (set(n) & BLOCK)]
    random.Random(SEED).shuffle(names)
    return {"train": names[:1200], "dev": names[1200:1700], "holdout": names[1700:2200]}


def chain_row(sub: str, attr: str, facts: list[str], answer: int, chain: str, index: int,
              group: str, difficulty: str, when: str = "原来") -> dict:
    q = PREFIX + "".join(facts) + f"{sub}{when}有{ATTRS[attr]['q']}？"
    target = f"推导：{chain}；答案：{answer}。"
    return {
        "id": f"tx-{index:07d}", "task": "transaction-arith", "category": f"tx-{difficulty}",
        "difficulty": difficulty, "template": f"{attr}-{difficulty}", "answer": str(answer),
        "question": q, "facts": facts, "attribute": attr, "query_subject": sub,
        "group": group, "counterfactual_group": group,
        "messages": [{"role": "user", "content": q},
                     {"role": "assistant", "content": target}],
    }


def scene(rng: random.Random, pool: list[str], index: int, attr: str, holdout: bool) -> list[dict]:
    kind = rng.choice(("take-backward", "give-forward", "equation-word", "two-transfer"))
    people = rng.sample(pool, 3)
    a, b, c = people
    k = rng.randint(1, 30)
    n = rng.randint(1, 60)
    unit = ATTRS[attr]["unit"]
    if kind == "take-backward":
        facts = [f"{b}从{a}那拿了{k}{unit}。", f"{a}现在有{n}{unit}。"]
        answer = n + k
        chain = f"{a}现在有{n}，被拿走{k}，原来有{n}加{k}等于{answer}"
        base = chain_row(a, attr, facts, answer, chain, index, f"tx-g-{index}", kind)
        out = [base]
        if not holdout:
            facts2 = [f"{b}从{a}那拿了{k}{unit}。", f"{a}现在有{n + 3}{unit}。"]
            out.append(chain_row(a, attr, facts2, n + 3 + k, f"{a}现在有{n + 3}，被拿走{k}，原来有{n + 3}加{k}等于{n + 3 + k}",
                                 index, f"tx-g-{index}", kind))
    elif kind == "give-forward":
        n = k + rng.randint(1, 40)
        facts = [f"{a}原来有{n}{unit}。", f"{a}给{b}{k}{unit}。"]
        answer = n - k
        chain = f"{a}原来有{n}，给出{k}，现在有{n}减{k}等于{answer}"
        base = chain_row(a, attr, facts, answer, chain, index, f"tx-g-{index}", kind, when="现在")
        out = [base]
        if not holdout:
            facts2 = [f"{a}原来有{n}{unit}。", f"{a}给{b}{k + 1}{unit}。"]
            out.append(chain_row(a, attr, facts2, n - k - 1, f"{a}原来有{n}，给出{k + 1}，现在有{n}减{k + 1}等于{n - k - 1}",
                                 index, f"tx-g-{index}", kind, when="现在"))
    elif kind == "equation-word":
        x = n + k
        facts = [f"{a}原来有一些{unit}。", f"{a}给{b}{k}{unit}后还剩{n}{unit}。"]
        answer = x
        chain = f"{a}原来有x，给出{k}后剩{n}，x减{k}等于{n}，所以x等于{x}"
        base = chain_row(a, attr, facts, answer, chain, index, f"tx-g-{index}", kind)
        out = [base]
        if not holdout:
            facts2 = [f"{a}原来有一些{unit}。", f"{a}给{b}{k}{unit}后还剩{n + 2}{unit}。"]
            out.append(chain_row(a, attr, facts2, n + 2 + k, f"{a}原来有x，给出{k}后剩{n + 2}，x等于{n + 2 + k}",
                                 index, f"tx-g-{index}", kind))
    else:
        facts = [f"{a}给{b}{k}{unit}。", f"{a}给{c}{k + 1}{unit}。", f"{a}现在有{n}{unit}。"]
        answer = n + k + k + 1
        chain = f"{a}现在有{n}，先后给出{k}和{k + 1}，原来有{n}加{k}加{k + 1}等于{answer}"
        base = chain_row(a, attr, facts, answer, chain, index, f"tx-g-{index}", kind)
        out = [base]
    for j, r in enumerate(out):
        r["id"] = f"{r['id']}-{j}"
    return out


def inject(row: dict, rng: random.Random, pool: list[str]) -> dict:
    body = row["question"][len(PREFIX):]
    idx = body.rfind("。")
    if idx < 0:
        return row
    other = rng.choice([n for n in pool if n != row["query_subject"]])
    unit = ATTRS[row["attribute"]]["unit"]
    distractor = f"{other}有{rng.randint(1, 50)}{unit}。"
    q = PREFIX + body[: idx + 1] + distractor + body[idx + 1:]
    out = dict(row)
    out["question"] = q
    out["facts"] = row["facts"] + [distractor]
    out["messages"] = [{"role": "user", "content": q}, dict(row["messages"][1])]
    return out


def generate(pool: list[str], rows: int, index0: int, holdout: bool) -> list[dict]:
    rng = random.Random(SEED + index0)
    attrs = HOLDOUT_ATTRS if holdout else TRAIN_ATTRS
    out: list[dict] = []
    i = 0
    while len(out) < rows:
        out.extend(scene(rng, pool, index0 + i, attrs[i % len(attrs)], holdout))
        i += 1
    if not holdout:
        out = [inject(r, rng, pool) if rng.random() < 0.5 else r for r in out]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-rows", type=int, default=200_000)
    ap.add_argument("--dev-rows", type=int, default=8_000)
    ap.add_argument("--holdout-rows", type=int, default=8_000)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    vocab = set(VOCAB.read_text(encoding="utf-8"))
    vocab.discard("﻿")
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
        "schema": "reasoning-transaction-arith-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "pools": {k: len(v) for k, v in pools.items()},
        "counts": {"train": len(train), "dev": len(dev), "holdout": len(holdout)},
        "train_attributes": list(TRAIN_ATTRS),
        "holdout_attributes": list(HOLDOUT_ATTRS),
        "design": "transaction/backward/equation-word with explicit 推导 chain; counterfactual siblings change the amount",
        "prompt": PREFIX, "target": "推导：...；答案：{n}。",
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["counts"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
