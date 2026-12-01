#!/usr/bin/env python3
"""生成阶段 4.4 的一元一次方程课程 E1–E5，带可核验的逆运算链路与代回检验。

E1  x+5=12                一步逆运算（减）
E2  3x=12                 一步逆运算（除）
E3  2x+5=13               两步：先减再除
E4  2(x+3)=14             括号：先除再去括号
E5  3x+2=x+8              移项变号，两边都有 x   ← 分水岭

链路按课本顺序写，每步都是对等式两边做同一件事；答案走 `-answer-format equation`
的 `x=N` 形式，沿用 `；答案：` 分隔符。

每条样本额外带 `verify` 字段：把解代回原式后左右两边的值。判分器必须先验算这一步，
再比最终答案，这样"答案蒙对但步骤错"不会被算对。
"""

import argparse
import hashlib
import json
import random
from pathlib import Path

ANSWER = "推导：{}；答案：x={}。"


def build(tier, p):
    """返回 (题面, 链路步骤, 解, 代回左右值)。"""
    if tier == "e1":
        a, b = p
        x = b - a
        return f"x加{a}等于{b}，求x。", [f"x加{a}等于{b}", f"两边同时减{a}：x等于{x}"], x, (x + a, b)
    if tier == "e2":
        a, x = p
        b = a * x
        return f"{a}x等于{b}，求x。", [f"{a}x等于{b}", f"两边同时除以{a}：x等于{x}"], x, (a * x, b)
    if tier == "e3":
        a, x, c = p
        b = a * x + c
        return (
            f"{a}x加{c}等于{b}，求x。",
            [f"{a}x加{c}等于{b}", f"两边同时减{c}：{a}x等于{a * x}", f"两边同时除以{a}：x等于{x}"],
            x,
            (a * x + c, b),
        )
    if tier == "e4":
        a, x, c = p
        d = a * (x + c)
        return (
            f"{a}(x加{c})等于{d}，求x。",
            [f"{a}(x加{c})等于{d}", f"两边同时除以{a}：x加{c}等于{x + c}", f"两边同时减{c}：x等于{x}"],
            x,
            (a * (x + c), d),
        )
    if tier == "e5":
        a, c, x, b = p
        d = (a - c) * x + b
        return (
            f"{a}x加{b}等于{c}x加{d}，求x。",
            [
                f"{a}x加{b}等于{c}x加{d}",
                f"两边同时减{c}x：{a - c}x加{b}等于{d}",
                f"两边同时减{b}：{a - c}x等于{d - b}",
                f"两边同时除以{a - c}：x等于{x}",
            ],
            x,
            (a * x + b, c * x + d),
        )
    raise AssertionError(tier)


def problems(tier):
    if tier == "e1":
        return [(a, b) for a in range(1, 10) for b in range(a + 1, 21)]
    if tier == "e2":
        return [(a, x) for a in range(2, 10) for x in range(1, 10)]
    if tier == "e3":
        return [(a, x, c) for a in range(2, 10) for x in range(1, 10) for c in range(1, 10)]
    if tier == "e4":
        return [(a, x, c) for a in range(2, 10) for x in range(1, 10) for c in range(1, 10)]
    if tier == "e5":
        # 只保留 a > c：这样"两边同时减 c*x"之后 x 的系数为正，链路形状唯一。
        return [(a, c, x, b) for a in range(2, 10) for c in range(1, a) for x in range(1, 10) for b in range(1, 10)]
    raise AssertionError(tier)


def make_row(tier, p):
    question, steps, x, (lhs, rhs) = build(tier, p)
    assert lhs == rhs, (tier, p, lhs, rhs)
    chain = "。".join(steps)
    row = {
        "id": f"{tier}-{'-'.join(map(str, p))}-{hashlib.sha256(question.encode()).hexdigest()[:12]}",
        "category": f"equation-{tier}",
        "task": f"equation-{tier}",
        "difficulty": "basic",
        "question": question,
        "answer": f"x={x}",
        "group": f"{tier}-{'-'.join(map(str, p))}",
        "scene_group": f"{tier}-{'-'.join(map(str, p))}",
        "source": "project-original",
        "source_version": "equations-v1",
        "license": "project-original; generated for the equation curriculum",
        "params": list(p),
        "solution": x,
        "verify": {"lhs": lhs, "rhs": rhs},
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": ANSWER.format(chain, x)},
        ],
    }
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/equations/v1")
    ap.add_argument("--train-ratio", type=float, default=0.8)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    manifest = {"seed": args.seed, "train_ratio": args.train_ratio, "tiers": {}}

    for tier in ("e1", "e2", "e3", "e4", "e5"):
        items = problems(tier)
        rng.shuffle(items)
        cut = int(len(items) * args.train_ratio)
        for split, subset in (("train", items[:cut]), ("dev", items[cut:])):
            rows = [make_row(tier, p) for p in subset]
            path = root / f"{tier}-{split}.equation.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for row in rows:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            manifest["tiers"].setdefault(tier, {})[split] = {
                "problems": len(subset),
                "rows": len(rows),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print(f"{path}  problems={len(subset)} rows={len(rows)}")

    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
