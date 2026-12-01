#!/usr/bin/env python3
"""Iterative proof supervision: one rule application per sample.

Each sample shows numbered facts and asks for the next derived relation.
Multi-step scenes are split into step samples; later steps include the
previously derived fact in the input. At inference the harness appends the
model's derived fact and calls it again.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-iterative-proof/v1"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
SEED = 20261201
PREFIX = "【推导】已知：\n"
ASK = "请推出 {x} 和 {y} 的关系。"
LEAD = "青白黑红绿蓝紫灰金银铜铁花草木石山水云雨雪风星月天地海河湖江林森沙岛岸峰谷洞井泉溪潮春夏秋冬东西南北中"
TAIL = "球盒杯灯书窗门笔纸帽衣鞋桌桥楼塔城村乡州府县镇街巷道路山川海湖泉溪谷峰岭崖洞井田林石沙土"
BLOCK = set("请根据已知信息回答。答案：比大小和吗是否无法确定在，；？。：推导根据已知事实判断")


def build_pools(vocab: set[str]) -> dict[str, list[str]]:
    lead = [c for c in LEAD if c in vocab and c not in BLOCK]
    tail = [c for c in TAIL if c in vocab and c not in BLOCK]
    names = [a + b for a in lead for b in tail]
    names = [n for n in dict.fromkeys(names) if set(n) <= vocab and not (set(n) & BLOCK)]
    random.Random(SEED).shuffle(names)
    return {"train": names[:1200], "dev": names[1200:1700], "holdout": names[1700:2200]}


def compose(op1: str, op2: str) -> str:
    if op1 == "?" or op2 == "?":
        return "?"
    labels = {">": ">", "=": "=", "<": "<"}
    if op1 == "=":
        return labels[op2]
    if op2 == "=":
        return labels[op1]
    if op1 == op2:
        return labels[op1]
    return "?"


def fact_text(x: str, op: str, y: str) -> str:
    if op == ">":
        return f"{x}比{y}大"
    if op == "<":
        return f"{x}比{y}小"
    return f"{x}和{y}一样大"


def phrase(x: str, op: str, y: str) -> str:
    return fact_text(x, op, y) if op != "?" else f"无法确定{x}和{y}的关系"


def numbered(facts: list[str]) -> str:
    return "".join(f"[F{i+1}] {text}。\n" for i, text in enumerate(facts))


def step_row(facts: list[str], x: str, y: str, op: str, evidence: tuple[int, int],
             index: int, group: str, difficulty: str) -> dict:
    question = PREFIX + numbered(facts) + ASK.format(x=x, y=y)
    target = f"推导：由F{evidence[0]}、F{evidence[1]}得{phrase(x, op, y)}。"
    return {
        "id": f"ip-{index:07d}", "task": "iterative-proof", "category": "rule-step",
        "difficulty": difficulty, "template": difficulty, "answer": phrase(x, op, y),
        "question": question, "facts": facts, "evidence": [f"F{evidence[0]}", f"F{evidence[1]}"],
        "group": group, "counterfactual_group": group,
        "messages": [{"role": "user", "content": question},
                     {"role": "assistant", "content": target}],
    }


def scene(rng: random.Random, pool: list[str], ops: list[str], length: int, index: int) -> list[dict]:
    names = rng.sample(pool, length + 1)
    texts = [fact_text(names[i], ops[i], names[i + 1]) for i in range(length)]
    group = f"ip-group-{index}"
    rows: list[dict] = []
    facts = texts[:]
    cur = names[0]
    # first step uses F1,F2; later steps use the previous derived fact + the next fact
    op = compose(ops[0], ops[1])
    evidence = (1, 2)
    rows.append(step_row(facts, cur, names[2], op, evidence, index * 10, group, f"hop-2"))
    derived = phrase(cur, op, names[2])
    facts.append(derived)
    for step in range(2, length):
        op = compose(op, ops[step])
        evidence = (len(facts), step + 1)
        rows.append(step_row(facts, cur, names[step + 1], op, evidence, index * 10 + step, group, f"hop-{step+1}"))
        derived = phrase(cur, op, names[step + 1])
        facts.append(derived)
    return rows


def generate(pool: list[str], single: int, multi: int, ops_pool: list[tuple[str, str]],
             index0: int) -> list[dict]:
    rng = random.Random(SEED + index0)
    rows: list[dict] = []
    made = 0
    while made < single:
        op1, op2 = rng.choice(ops_pool)
        a, b, c = rng.sample(pool, 3)
        facts = [fact_text(a, op1, b), fact_text(b, op2, c)]
        rows.append(step_row(facts, a, c, compose(op1, op2), (1, 2), index0 + made, f"ip-single-{index0+made}", "hop-2"))
        made += 1
    multi_count = 0
    while multi_count < multi:
        length = rng.choice((3, 3, 4))
        while True:
            ops = [rng.choice((">", "=", "<")) for _ in range(length)]
            chain = [compose(ops[0], ops[1])]
            for i in range(2, length):
                chain.append(compose(chain[-1], ops[i]))
            if all(op != "?" for op in chain):
                break
        rows.extend(scene(rng, pool, ops, length, index0 + 1_000_000 + multi_count))
        multi_count += 1
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--single", type=int, default=210_000)
    ap.add_argument("--multi", type=int, default=45_000)
    ap.add_argument("--dev-single", type=int, default=5_000)
    ap.add_argument("--dev-multi", type=int, default=1_000)
    ap.add_argument("--holdout-single", type=int, default=5_000)
    ap.add_argument("--holdout-multi", type=int, default=1_000)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    vocab = set(VOCAB.read_text(encoding="utf-8"))
    vocab.discard("﻿")
    pools = build_pools(vocab)
    train_ops = [(">", ">"), ("=", ">"), ("<", "<"), ("=", "="), ("<", ">"), (">", "<"), ("<", "=")]
    held_ops = [(">", "="), ("=", "<")]
    OUT.mkdir(parents=True)

    def dump(name, rows):
        h = hashlib.sha256()
        with (OUT / name).open("wb") as fh:
            for row in rows:
                raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                fh.write(raw)
                h.update(raw)
        return h.hexdigest()

    train = generate(pools["train"], args.single, args.multi, train_ops, 0)
    dev = generate(pools["dev"], args.dev_single, args.dev_multi, train_ops, 30_000_000)
    holdout = generate(pools["holdout"], args.holdout_single, args.holdout_multi, held_ops, 40_000_000)
    files = {"train.jsonl": dump("train.jsonl", train),
             "dev.jsonl": dump("dev.jsonl", dev),
             "holdout.jsonl": dump("holdout.jsonl", holdout)}
    manifest = {
        "schema": "reasoning-iterative-proof-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "pools": {k: len(v) for k, v in pools.items()},
        "counts": {"train": len(train), "dev": len(dev), "holdout": len(holdout)},
        "design": "one rule application per sample; later steps include the derived fact; harness appends model output at inference",
        "heldout_ops": ["".join(p) for p in held_ops],
        "prompt": PREFIX.strip(), "format": "[Fi] fact. -> 推导：由Fi、Fj得X比Y大。",
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["counts"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
