#!/usr/bin/env python3
"""Entity x attribute arithmetic: difference + anchor, with distractors.

Each scene states a difference on one attribute and an absolute anchor, then
asks for the other entity's value. Optional distractor facts mention another
attribute; the query attribute must be selected correctly.

Train uses seven attributes and one/two-hop chains. Holdout uses the unseen
weight attribute and three-hop chains.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-attribute-arith/v1"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
SEED = 20261201
PREFIX = "【解题】"
LEAD = "青白黑红绿蓝紫灰金银铜铁花草木石山水云雨雪风星月天地海河湖江林森沙岛岸峰谷洞井泉溪潮春夏秋冬东西南北中"
TAIL = "球盒杯灯书窗门笔纸帽衣鞋桌桥楼塔城村乡州府县镇街巷道路山川海湖泉溪谷峰岭崖洞井田林石沙土"
BLOCK = set("请根据已知信息回答。答案：比大小和吗是否无法确定在，；？。：推导根据已知事实判断")
ATTRS = {
    "apple": {"more": "多{}个苹果", "less": "少{}个苹果", "abs": "有{}个苹果", "q": "有几个苹果", "same": "{}和{}的苹果一样多"},
    "book": {"more": "多{}本书", "less": "少{}本书", "abs": "有{}本书", "q": "有几本书", "same": "{}和{}的书一样多"},
    "candy": {"more": "多{}颗糖", "less": "少{}颗糖", "abs": "有{}颗糖", "q": "有几颗糖", "same": "{}和{}的糖一样多"},
    "ball": {"more": "多{}个球", "less": "少{}个球", "abs": "有{}个球", "q": "有几个球", "same": "{}和{}的球一样多"},
    "age": {"more": "大{}岁", "less": "小{}岁", "abs": "今年{}岁", "q": "今年几岁", "same": "{}和{}一样大"},
    "money": {"more": "多{}元", "less": "少{}元", "abs": "有{}元", "q": "有多少元", "same": "{}和{}的钱一样多"},
    "height": {"more": "高{}厘米", "less": "矮{}厘米", "abs": "高{}厘米", "q": "高多少厘米", "same": "{}和{}一样高"},
    "weight": {"more": "重{}克", "less": "轻{}克", "abs": "重{}克", "q": "重多少克", "same": "{}和{}一样重"},
}
TRAIN_ATTRS = ("apple", "book", "candy", "ball", "age", "money", "height")
HOLDOUT_ATTRS = ("weight",)


def build_pools(vocab: set[str]) -> dict[str, list[str]]:
    lead = [c for c in LEAD if c in vocab and c not in BLOCK]
    tail = [c for c in TAIL if c in vocab and c not in BLOCK]
    names = [a + b for a in lead for b in tail]
    names = [n for n in dict.fromkeys(names) if set(n) <= vocab and not (set(n) & BLOCK)]
    random.Random(SEED).shuffle(names)
    return {"train": names[:1200], "dev": names[1200:1700], "holdout": names[1700:2200]}


def diff_fact(a: str, b: str, attr: str, d: int, more: bool) -> str:
    return f"{a}比{b}" + ATTRS[attr]["more" if more else "less"].format(d) + "。"


def abs_fact(a: str, attr: str, v: int) -> str:
    return f"{a}" + ATTRS[attr]["abs"].format(v) + "。"


def same_fact(a: str, b: str, attr: str) -> str:
    return ATTRS[attr]["same"].format(a, b) + "。"


def query(a: str, attr: str) -> str:
    return f"{a}" + ATTRS[attr]["q"] + "？"


def scene(rng: random.Random, pool: list[str], index: int, allow_two_hop: bool,
          attr: str, holdout: bool) -> list[dict]:
    if rng.random() < 0.3:
        a, b = rng.sample(pool, 2)
        value = rng.randint(1, 99)
        facts = [same_fact(a, b, attr), abs_fact(b, attr, value)]
        q = PREFIX + "".join(facts) + query(a, attr)
        base = {
            "id": f"aa-{index:07d}", "task": "attribute-arith", "category": f"attr-{attr}",
            "difficulty": "same", "template": f"{attr}-same", "answer": str(value),
            "question": q, "facts": facts, "attribute": attr, "query_subject": a,
            "messages": [{"role": "user", "content": q},
                         {"role": "assistant", "content": f"答案：{value}。"}],
        }
        out = [base]
        if not holdout:
            d = rng.randint(1, 9)
            more = rng.random() < 0.5
            new_facts = [diff_fact(a, b, attr, d, more), abs_fact(b, attr, value)]
            ans = value + d if more else value - d
            q2 = PREFIX + "".join(new_facts) + query(a, attr)
            out.append({**base, "id": base["id"] + "-d", "question": q2, "facts": new_facts,
                        "answer": str(ans),
                        "messages": [{"role": "user", "content": q2},
                                     {"role": "assistant", "content": f"答案：{ans}。"}]})
        group = f"aa-group-{index}"
        for j, r in enumerate(out):
            r["id"] = f"{r['id']}-{j}"
            r["group"] = group
            r["counterfactual_group"] = group
        return out
    n = 3 if (allow_two_hop and rng.random() < 0.3) else 2
    people = rng.sample(pool, n)
    anchor = people[-1]
    ds = [rng.randint(1, 20) for _ in range(n - 1)]
    more = [rng.random() < 0.5 for _ in range(n - 1)]
    signed = [d if m else -d for d, m in zip(ds, more)]
    anchor_value = rng.randint(max(1, -sum(signed)) + 1, 99)
    values = [anchor_value]
    for s in reversed(signed):
        values.append(values[-1] + s)
    values = list(reversed(values))  # values[0] = first person, last = anchor
    answer = values[0]
    diff_facts = [diff_fact(people[i], people[i + 1], attr, ds[i], more[i]) for i in range(n - 1)]
    abs_text = abs_fact(anchor, attr, anchor_value)
    distractor = None
    if rng.random() < 0.6:
        other = rng.choice([a for a in TRAIN_ATTRS if a != attr])
        distractor = diff_fact(people[0], people[-1], other, rng.randint(1, 9), rng.random() < 0.5)
    facts = diff_facts + [abs_text]
    if distractor:
        facts.insert(rng.randrange(len(facts) + 1), distractor)
    q = PREFIX + "".join(facts) + query(people[0], attr)
    base = {
        "id": f"aa-{index:07d}", "task": "attribute-arith", "category": f"attr-{attr}",
        "difficulty": f"{n - 1}hop", "template": f"{attr}-{n - 1}",
        "answer": str(answer), "question": q, "facts": facts, "attribute": attr,
        "query_subject": people[0],
        "messages": [{"role": "user", "content": q},
                     {"role": "assistant", "content": f"答案：{answer}。"}],
    }
    out = [base]
    # counterfactual: change the anchor
    if not holdout:
        delta = rng.randint(1, 9)
        new_anchor = anchor_value + delta
        new_facts = [f for f in facts if f != abs_text]
        new_facts.append(abs_fact(anchor, attr, new_anchor))
        q2 = PREFIX + "".join(new_facts) + query(people[0], attr)
        out.append({**base, "id": base["id"] + "-a", "question": q2, "facts": new_facts,
                    "answer": str(answer + delta),
                    "messages": [{"role": "user", "content": q2},
                                 {"role": "assistant", "content": f"答案：{answer + delta}。"}]})
        # counterfactual: change the first difference
        d2 = ds[0] + rng.randint(1, 5)
        new_facts = ([diff_fact(people[0], people[1], attr, d2, more[0])] + diff_facts[1:]
                     + [abs_text] + ([distractor] if distractor else []))
        sign = 1 if more[0] else -1
        ans2 = answer + sign * (d2 - ds[0])
        q3 = PREFIX + "".join(new_facts) + query(people[0], attr)
        out.append({**base, "id": base["id"] + "-d", "question": q3, "facts": new_facts,
                    "answer": str(ans2),
                    "messages": [{"role": "user", "content": q3},
                                 {"role": "assistant", "content": f"答案：{ans2}。"}]})
    group = f"aa-group-{index}"
    for j, r in enumerate(out):
        r["id"] = f"{r['id']}-{j}"
        r["group"] = group
        r["counterfactual_group"] = group
    return out


def generate(pool: list[str], rows: int, index0: int, holdout: bool) -> list[dict]:
    rng = random.Random(SEED + index0)
    attrs = HOLDOUT_ATTRS if holdout else TRAIN_ATTRS
    out: list[dict] = []
    i = 0
    while len(out) < rows:
        attr = attrs[i % len(attrs)]
        out.extend(scene(rng, pool, index0 + i, allow_two_hop=True, attr=attr, holdout=holdout))
        i += 1
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-rows", type=int, default=300_000)
    ap.add_argument("--dev-rows", type=int, default=10_000)
    ap.add_argument("--holdout-rows", type=int, default=10_000)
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
                fh.write(raw)
                h.update(raw)
        return h.hexdigest()

    files = {"train.jsonl": dump("train.jsonl", train),
             "dev.jsonl": dump("dev.jsonl", dev),
             "holdout.jsonl": dump("holdout.jsonl", holdout)}
    manifest = {
        "schema": "reasoning-attribute-arith-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "pools": {k: len(v) for k, v in pools.items()},
        "counts": {"train": len(train), "dev": len(dev), "holdout": len(holdout)},
        "train_attributes": list(TRAIN_ATTRS),
        "holdout_attributes": list(HOLDOUT_ATTRS),
        "design": "difference + anchor + optional distractor; counterfactual siblings change the anchor or the first difference",
        "prompt": PREFIX, "target": "答案：{n}。",
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["counts"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
