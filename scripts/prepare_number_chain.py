#!/usr/bin/env python3
"""Numeric difference chains: 3比2多1, 4比3多1 -> 4比2多2.

Two query forms:
- difference: a比c多多少 -> sum of the chain differences
- relation  : a大于c吗     -> transitive yes/no

Facts may mix "a比b多k" and "a大于b". Targets include the chain.
"""
from __future__ import annotations

import argparse
import re
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-number-chain/v1"
SEED = 20261201


def dump(name, rows):
    h = hashlib.sha256()
    with (OUT / name).open("wb") as fh:
        for row in rows:
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw); h.update(raw)
    return h.hexdigest()


def row(nums: list[int], kind: str, index: int, group: str, heldout: bool) -> dict:
    diffs = [nums[i] - nums[i + 1] for i in range(len(nums) - 1)]
    a, c = nums[0], nums[-1]
    if kind == "diff":
        facts = [f"{nums[i]}比{nums[i+1]}多{diffs[i]}。" for i in range(len(diffs))]
        q = f"{a}比{c}多多少？"
        total = sum(diffs)
        chain = "，".join(f"{nums[i]}比{nums[i+1]}多{diffs[i]}" for i in range(len(diffs)))
        chain += f"，所以{a}比{c}多" + "加".join(str(d) for d in diffs) + f"等于{total}"
        target = f"推导：{chain}；答案：{total}。"
        answer = str(total)
    else:
        facts = [f"{nums[i]}大于{nums[i+1]}。" for i in range(len(diffs))]
        q = f"{a}大于{c}吗？"
        chain = "，".join(f"{nums[i]}大于{nums[i+1]}" for i in range(len(diffs)))
        chain += f"，所以{a}大于{c}"
        target = f"推导：{chain}；答案：是。"
        answer = "是"
    question = "【推导】" + "".join(facts) + q
    return {
        "id": f"nc-{index:07d}", "task": "number-chain", "category": f"nc-{kind}",
        "difficulty": f"chain-{len(diffs)}", "template": f"{kind}-{len(diffs)}",
        "answer": answer, "question": question, "facts": facts,
        "messages": [{"role": "user", "content": question},
                     {"role": "assistant", "content": target}],
        "group": group, "counterfactual_group": group,
    }


def scene(rng: random.Random, index: int, kind: str, length: int, heldout: bool) -> list[dict]:
    lo, hi = (50, 200) if heldout else (2, 99)
    nums = sorted(rng.sample(range(lo, hi + 1), length + 1), reverse=True)
    group = f"nc-group-{index}"
    out = [row(nums, kind, index, group, heldout)]
    if not heldout:
        if kind == "diff":
            nums2 = nums[:]
            nums2[0] = nums[0] + 3
            out.append(row(nums2, kind, index, group, heldout))
        else:
            # break the chain: only the first relation remains -> 无法确定
            facts = [f"{nums[0]}大于{nums[1]}。"]
            q = f"{nums[0]}大于{nums[-1]}吗？"
            question = "【推导】" + "".join(facts) + q
            target = f"推导：只知道{nums[0]}大于{nums[1]}，无法确定{nums[0]}和{nums[-1]}；答案：无法确定。"
            out.append({**out[0], "id": out[0]["id"] + "-b", "question": question,
                        "facts": facts, "answer": "无法确定",
                        "messages": [{"role": "user", "content": question},
                                     {"role": "assistant", "content": target}]})
    for j, r in enumerate(out):
        r["id"] = f"{r['id']}-{j}"
    return out


def inject(row: dict, rng: random.Random) -> dict:
    body = row["question"][len("【推导】"):]
    idx = body.rfind("。")
    if idx < 0:
        return row
    used = {int(x) for x in re.findall(r"\d+", body)}
    p = rng.randint(1, 150)
    q = rng.randint(1, 150)
    while p == q or p in used or q in used:
        p = rng.randint(1, 150)
        q = rng.randint(1, 150)
    a, b = max(p, q), min(p, q)
    if row["category"].endswith("diff"):
        distractor = f"{a}比{b}多{a - b}。"
    else:
        distractor = f"{a}大于{b}。"
    qtext = "【推导】" + body[: idx + 1] + distractor + body[idx + 1:]
    out = dict(row)
    out["question"] = qtext
    out["facts"] = row["facts"] + [distractor]
    out["messages"] = [{"role": "user", "content": qtext}, dict(row["messages"][1])]
    return out


def generate(rows: int, index0: int, heldout: bool) -> list[dict]:
    rng = random.Random(SEED + index0)
    out: list[dict] = []
    i = 0
    while len(out) < rows:
        kind = "diff" if i % 2 == 0 else "rel"
        length = 2 if (not heldout or i % 3 != 0) else 3
        out.extend(scene(rng, index0 + i, kind, length, heldout))
        i += 1
    if not heldout:
        out = [inject(r, rng) if rng.random() < 0.5 else r for r in out]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-rows", type=int, default=150_000)
    ap.add_argument("--dev-rows", type=int, default=6_000)
    ap.add_argument("--holdout-rows", type=int, default=6_000)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    OUT.mkdir(parents=True)
    train = generate(args.train_rows, 0, False)
    dev = generate(args.dev_rows, 30_000_000, False)
    holdout = generate(args.holdout_rows, 40_000_000, True)
    files = {"train.jsonl": dump("train.jsonl", train),
             "dev.jsonl": dump("dev.jsonl", dev),
             "holdout.jsonl": dump("holdout.jsonl", holdout)}
    manifest = {
        "schema": "reasoning-number-chain-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "counts": {"train": len(train), "dev": len(dev), "holdout": len(holdout)},
        "design": "numeric difference chains; diff query sums the chain, relation query uses transitivity; counterfactual sibling adds 3 to the top",
        "heldout": "three-step chains and numbers above 50",
        "target": "推导：...；答案：{n} / 是。",
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["counts"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
