#!/usr/bin/env python3
"""Counterfactual reasoning corpus: same entities and query, different facts.

Three families, disjoint entity pools for train/dev/holdout:
- size closure : 2/3/5/7 facts over {>,<}, answers 是/否/无法确定
- information  : location facts, yes/no with negation and unknown
- composition  : two-hop operator chains; two operator pairs held out

Every answer is recomputed from the facts. Scenes emit counterfactual
siblings (query reversal or one flipped fact) so the same scene maps to
different answers under different facts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-counterfactual-7m/v1"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
SEED = 20261201
PREFIX = "【推理】请根据已知信息回答。"
PROMPT = "推导：根据已知事实判断；答案：{}。"
PLACES = ("厨房", "卧室", "客厅", "书房", "教室", "花园", "公园", "操场", "走廊", "阳台",
          "门口", "草地", "树林", "河边", "湖边", "山上", "学校", "商店", "超市", "车站",
          "机场", "图书馆", "食堂", "宿舍", "浴室", "餐厅", "医院", "电影院", "体育馆", "停车场",
          "菜市场", "游乐园")
LEAD = "青白黑红绿蓝紫灰金银铜铁花草木石山水云雨雪风星月天地海河湖江林森沙岛岸峰谷洞井泉溪潮春夏秋冬东西南北中"
TAIL = "球盒杯灯书窗门笔纸帽衣鞋桌桥楼塔城村乡州府县镇街巷道路山川海湖泉溪谷峰岭崖洞井田林石沙土"
BLOCK = set("请根据已知信息回答。答案：比大小和吗是否无法确定在，；？。：推导根据已知事实判断")


def write_jsonl(path: Path, rows) -> str:
    h = hashlib.sha256()
    with path.open("wb") as fh:
        for row in rows:
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw)
            h.update(raw)
    return h.hexdigest()


def build_pools(vocab: set[str]) -> dict[str, list[str]]:
    lead = [c for c in LEAD if c in vocab and c not in BLOCK]
    tail = [c for c in TAIL if c in vocab and c not in BLOCK]
    names = [a + b for a in lead for b in tail]
    names = [n for n in dict.fromkeys(names) if set(n) <= vocab and not (set(n) & BLOCK)]
    if len(names) < 2200:
        raise ValueError(f"need 2200 names, built {len(names)}")
    random.Random(SEED).shuffle(names)
    return {"train": names[:1200], "dev": names[1200:1700], "holdout": names[1700:2200]}


def closure(facts: list[tuple[str, str]]) -> dict[str, set[str]]:
    adj: dict[str, set[str]] = {}
    for a, b in facts:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set())
    out = {}
    for start in adj:
        seen: set[str] = set()
        stack = [start]
        while stack:
            node = stack.pop()
            for nxt in adj.get(node, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        out[start] = seen
    return out


def relation(facts: list[tuple[str, str]], x: str, y: str) -> str:
    reach = closure(facts)
    if y in reach.get(x, set()):
        return "是"
    if x in reach.get(y, set()):
        return "否"
    return "无法确定"


def ft(a: str, b: str) -> str:
    return f"{a}比{b}大。"


def row_base(task: str, category: str, difficulty, template, answer: str, question: str,
             facts: list[str], sub: str, obj: str, index: int) -> dict:
    return {
        "id": f"cf-{task}-{index:07d}", "task": task, "category": category,
        "difficulty": difficulty, "template": template, "answer": answer,
        "question": question, "facts": facts, "query_subject": sub, "query_object": obj,
        "messages": [{"role": "user", "content": question},
                     {"role": "assistant", "content": PROMPT.format(answer)}],
    }


def size_scene(rng: random.Random, pool: list[str], k: int, index: int, want: str) -> list[dict] | None:
    entities = rng.sample(pool, 16)
    order = entities[:]
    rng.shuffle(order)
    rank = {name: i for i, name in enumerate(order)}
    for _ in range(40):
        facts = []
        for _ in range(k):
            a, b = rng.sample(entities, 2)
            facts.append((a, b) if rank[a] < rank[b] else (b, a))
        reach = closure(facts)
        pairs = [(a, b) for a in entities for b in entities if a != b]
        if want == "是":
            cands = [(a, b) for a, b in pairs if b in reach.get(a, set())]
        elif want == "否":
            cands = [(a, b) for a, b in pairs if a in reach.get(b, set())]
        else:
            cands = [(a, b) for a, b in pairs if b not in reach.get(a, set()) and a not in reach.get(b, set())]
        if cands:
            x, y = rng.choice(cands)
            break
    else:
        return None
    answer = relation(facts, x, y)
    q = PREFIX + "".join(ft(a, b) for a, b in facts) + f"{x}比{y}大吗？"
    base = row_base("size", "counterfactual-size", f"facts-{k}", k, answer, q,
                    [ft(a, b) for a, b in facts], x, y, index)
    out = [base]
    # query reversal keeps facts, flips the answer for known cases
    rev = relation(facts, y, x)
    out.append(row_base("size", "counterfactual-size", f"facts-{k}", k, rev,
                        PREFIX + "".join(ft(a, b) for a, b in facts) + f"{y}比{x}大吗？",
                        [ft(a, b) for a, b in facts], y, x, index))
    # flip one fact, keep the query
    i = rng.randrange(len(facts))
    flipped = facts[:]
    flipped[i] = (facts[i][1], facts[i][0])
    fa = relation(flipped, x, y)
    if fa != answer:
        out.append(row_base("size", "counterfactual-size", f"facts-{k}", k, fa,
                            PREFIX + "".join(ft(a, b) for a, b in flipped) + f"{x}比{y}大吗？",
                            [ft(a, b) for a, b in flipped], x, y, index))
    group = f"cf-size-group-{index}"
    for j, r in enumerate(out):
        r["id"] = f"{r['id']}-{j}"
        r["group"] = group
        r["counterfactual_group"] = group
    return out


def info_answer(place: str, query: str, negated: bool) -> str:
    if query == place:
        return "否" if negated else "是"
    return "是" if negated else "否"


def info_scene(rng: random.Random, pool: list[str], index: int) -> list[dict]:
    people = rng.sample(pool, 3)
    sub = people[0]
    others = [f"{p}在{rng.choice(PLACES)}。" for p in people[1:]]
    negated = rng.random() < 0.5
    if rng.random() < 0.6:
        # known place: answers are 是/否
        place = rng.choice(PLACES)
        facts = [f"{sub}在{place}。"] + others
        query = rng.choice(PLACES)
        answer = info_answer(place, query, negated)
        q = PREFIX + "".join(facts) + f"{sub}{'不在' if negated else '在'}{query}吗？"
        out = [row_base("information", "counterfactual-information", "location", len(facts),
                        answer, q, facts, sub, query, index)]
        out.append(row_base("information", "counterfactual-information", "location", len(facts),
                            info_answer(place, query, not negated),
                            PREFIX + "".join(facts) + f"{sub}{'在' if negated else '不在'}{query}吗？",
                            facts, sub, query, index))
        other = rng.choice([p for p in PLACES if p != place])
        moved = [f"{sub}在{other}。"] + others
        out.append(row_base("information", "counterfactual-information", "location", len(facts),
                            info_answer(other, query, negated),
                            PREFIX + "".join(moved) + f"{sub}{'不在' if negated else '在'}{query}吗？",
                            moved, sub, query, index))
    else:
        # place unknown: only negative facts; query a place not excluded -> 无法确定
        excluded = rng.sample(PLACES, 2)
        facts = [f"{sub}不在{p}。" for p in excluded] + others
        query = rng.choice([p for p in PLACES if p not in excluded])
        q = PREFIX + "".join(facts) + f"{sub}{'不在' if negated else '在'}{query}吗？"
        out = [row_base("information", "counterfactual-information", "location", len(facts),
                        "无法确定", q, facts, sub, query, index)]
        # counterfactual: state the positive fact -> 是/否
        fixed = [f"{sub}在{query}。"] + others
        out.append(row_base("information", "counterfactual-information", "location", len(fixed),
                            info_answer(query, query, negated),
                            PREFIX + "".join(fixed) + f"{sub}{'不在' if negated else '在'}{query}吗？",
                            fixed, sub, query, index))
    group = f"cf-info-group-{index}"
    for j, r in enumerate(out):
        r["id"] = f"{r['id']}-{j}"
        r["group"] = group
        r["counterfactual_group"] = group
    return out


def op_scene(rng: random.Random, pool: list[str], op1: str, op2: str, index: int) -> list[dict]:
    a, b, c = rng.sample(pool, 3)
    facts = []
    for left, op, right in ((a, op1, b), (b, op2, c)):
        if op == ">":
            facts.append((left, right))
        elif op == "<":
            facts.append((right, left))
        else:
            facts.append((left, right))
            facts.append((right, left))
    answer = relation(facts, a, c)
    q = PREFIX + "".join(ft(x, y) for x, y in facts) + f"{a}比{c}大吗？"
    base = row_base("composition", f"op-{op1}{op2}", "two-hop", f"{op1}{op2}", answer, q,
                    [ft(x, y) for x, y in facts], a, c, index)
    # query reversal
    rev = relation(facts, c, a)
    out = [base, row_base("composition", f"op-{op1}{op2}", "two-hop", f"{op1}{op2}", rev,
                          PREFIX + "".join(ft(x, y) for x, y in facts) + f"{c}比{a}大吗？",
                          [ft(x, y) for x, y in facts], c, a, index)]
    group = f"cf-op-group-{index}"
    for j, r in enumerate(out):
        r["id"] = f"{r['id']}-{j}"
        r["group"] = group
        r["counterfactual_group"] = group
    return out


def generate(pool: list[str], size_scenes: int, info_scenes: int, op_scenes: int,
             train_ops: bool, start: int) -> list[dict]:
    rng = random.Random(SEED + start)
    rows: list[dict] = []
    wants = ("是", "否", "无法确定")
    made = 0
    while made < size_scenes:
        scene = size_scene(rng, pool, rng.choice((2, 3, 5, 7)), start + made, wants[made % 3])
        if scene is None:
            continue
        rows.extend(scene)
        made += 1
    for i in range(info_scenes):
        rows.extend(info_scene(rng, pool, start + size_scenes + i))
    ops = ([(">", ">"), ("=", ">"), ("<", "<"), ("=", "="), ("<", ">"), (">", "<"), ("<", "=")]
           if train_ops else [(">", "="), ("=", "<")])
    for i in range(op_scenes):
        rows.extend(op_scene(rng, pool, *ops[i % len(ops)], start + size_scenes + info_scenes + i))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--size-scenes", type=int, default=300_000)
    ap.add_argument("--info-scenes", type=int, default=150_000)
    ap.add_argument("--op-scenes", type=int, default=50_000)
    ap.add_argument("--dev-size", type=int, default=3_000)
    ap.add_argument("--dev-info", type=int, default=2_000)
    ap.add_argument("--holdout-size", type=int, default=3_000)
    ap.add_argument("--holdout-op", type=int, default=2_000)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    vocab = set(VOCAB.read_text(encoding="utf-8"))
    vocab.discard("﻿")
    pools = build_pools(vocab)
    OUT.mkdir(parents=True)
    train = generate(pools["train"], args.size_scenes, args.info_scenes, args.op_scenes, True, 0)
    dev = generate(pools["dev"], args.dev_size, args.dev_info, 0, True, 10_000_000)
    holdout = generate(pools["holdout"], args.holdout_size, 0, args.holdout_op, False, 20_000_000)
    files = {
        "train.jsonl": write_jsonl(OUT / "train.jsonl", train),
        "dev.jsonl": write_jsonl(OUT / "dev.jsonl", dev),
        "holdout.jsonl": write_jsonl(OUT / "holdout.jsonl", holdout),
    }

    def dist(rows):
        return {"rows": len(rows), "answers": dict(Counter(r["answer"] for r in rows)),
                "tasks": dict(Counter(r["task"] for r in rows))}

    manifest = {
        "schema": "reasoning-counterfactual-7m-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "pools": {k: len(v) for k, v in pools.items()},
        "counts": {"train": dist(train), "dev": dist(dev), "holdout": dist(holdout)},
        "prompt": PREFIX, "target": PROMPT,
        "design": "counterfactual siblings: same scene, query reversal or one flipped fact; every answer recomputed by closure",
        "holdout_ops": [">=", "=<"],
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["counts"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
