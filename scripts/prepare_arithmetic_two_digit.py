#!/usr/bin/env python3
"""生成阶段 4.3 的两位数加减法课程，带小学竖式推导链路。

A0  两位数 + 一位数，不进位      个位直接加，十位不变
A1  两位数 + 一位数，进位        个位满十进一
A2  两位数 + 两位数，进位        个位进一，十位相加再加进位
S0  两位数 - 一位数，不退位
S1  两位数 - 一位数，退位        个位不够减，向十位借一
S2  两位数 - 两位数，退位

计划里写的是 A1–A2、S1–S2；A0/S0 是它们的先修档——不先进位、不退位的情况下十位不动，
模型必须先学会这种"位值不变"的情形，进位/退位才有意义。

答案就是十进制数字，沿用现有 proof 协议：`推导：<竖式链>；答案：<结果>。`
切分按无序操作数对，训练与开发不共享任何一对。
"""

import argparse
import hashlib
import json
import random
from pathlib import Path

ANSWER = "推导：{}；答案：{}。"


def chain_add_nocarry(a, b):
    u, t = a % 10, a // 10
    return f"{a}加{b}：个位{u}加{b}等于{u + b}，没有进位；十位{t}不变。"


def chain_add_carry_one(a, b):
    u, t = a % 10, a // 10
    s = u + b
    return (
        f"{a}加{b}：个位{u}加{b}等于{s}，满十进一，写{s % 10}向十位进1；"
        f"十位{t}加1等于{t + 1}。"
    )


def chain_add_carry_two(a, b):
    ua, ta = a % 10, a // 10
    ub, tb = b % 10, b // 10
    s = ua + ub
    return (
        f"{a}加{b}：个位{ua}加{ub}等于{s}，满十进一，写{s % 10}向十位进1；"
        f"十位{ta}加{tb}再加1等于{ta + tb + 1}。"
    )


def chain_sub_noborrow(a, b):
    u, t = a % 10, a // 10
    return f"{a}减{b}：个位{u}减{b}等于{u - b}，不退位；十位{t}不变。"


def chain_sub_borrow_one(a, b):
    u, t = a % 10, a // 10
    return (
        f"{a}减{b}：个位{u}减{b}不够减，从十位借1，{u + 10}减{b}等于{u + 10 - b}；"
        f"十位{t}借走1剩{t - 1}。"
    )


def chain_sub_borrow_two(a, b):
    ua, ta = a % 10, a // 10
    ub, tb = b % 10, b // 10
    return (
        f"{a}减{b}：个位{ua}减{ub}不够减，从十位借1，{ua + 10}减{ub}等于{ua + 10 - ub}；"
        f"十位{ta}借走1剩{ta - 1}，{ta - 1}减{tb}等于{ta - tb - 1}。"
    )


TIERS = {
    # name: (matching pairs, chain fn, op)
    "a0": (lambda a, b: 10 <= a <= 99 and 0 <= b <= 9 and a % 10 + b < 10, chain_add_nocarry, "+"),
    "a1": (lambda a, b: 10 <= a <= 99 and 0 <= b <= 9 and a % 10 + b >= 10, chain_add_carry_one, "+"),
    "a2": (lambda a, b: 10 <= a <= 99 and 10 <= b <= 99 and a % 10 + b % 10 >= 10, chain_add_carry_two, "+"),
    "s0": (lambda a, b: 10 <= a <= 99 and 1 <= b <= 9 and a > b and a % 10 >= b, chain_sub_noborrow, "-"),
    "s1": (lambda a, b: 10 <= a <= 99 and 1 <= b <= 9 and a > b and a % 10 < b, chain_sub_borrow_one, "-"),
    "s2": (lambda a, b: 10 <= a <= 99 and 10 <= b <= 99 and a > b and a % 10 < b % 10, chain_sub_borrow_two, "-"),
}

# 只在全量有序对上枚举：A2 的正反两种问法都会自然出现，且按无序对切分后
# 一定落在同一侧，不需要额外补反向。
def problems(tier):
    ok, _, _ = TIERS[tier]
    return [(a, b) for a in range(10, 100) for b in range(0, 100) if ok(a, b)]


def make_row(tier, a, b):
    _, chain_fn, op = TIERS[tier]
    result = a + b if op == "+" else a - b
    word = "加" if op == "+" else "减"
    chain = chain_fn(a, b) + f"所以{a}{word}{b}等于{result}。"
    question = f"请计算{a}{word}{b}。"
    return {
        "id": f"{tier}-{a}-{b}-{hashlib.sha256(question.encode()).hexdigest()[:12]}",
        "category": f"arith-{tier}",
        "task": f"arith-{tier}",
        "difficulty": "basic",
        "question": question,
        "answer": str(result),
        "group": f"{tier}-{min(a, b)}-{max(a, b)}",
        "scene_group": f"{tier}-{min(a, b)}-{max(a, b)}",
        "source": "project-original",
        "source_version": "arithmetic-two-digit-v1",
        "license": "project-original; generated for the arithmetic curriculum",
        "num_a": a,
        "num_b": b,
        "op": op,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": ANSWER.format(chain.rstrip("。"), result)},
        ],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/arithmetic-two-digit/v1")
    ap.add_argument("--train-ratio", type=float, default=0.8)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    manifest = {"seed": args.seed, "train_ratio": args.train_ratio, "tiers": {}}

    for tier in TIERS:
        items = problems(tier)
        keys = sorted({(min(a, b), max(a, b)) for a, b in items})
        rng.shuffle(keys)
        cut = int(len(keys) * args.train_ratio)
        split_keys = {"train": set(keys[:cut]), "dev": set(keys[cut:])}
        for split in ("train", "dev"):
            rows = [make_row(tier, a, b) for a, b in items if (min(a, b), max(a, b)) in split_keys[split]]
            path = root / f"{tier}-{split}.proof.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for row in rows:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            manifest["tiers"].setdefault(tier, {})[split] = {
                "problems": len(split_keys[split]),
                "rows": len(rows),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print(f"{path}  problems={len(split_keys[split])} rows={len(rows)}")

    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
