#!/usr/bin/env python3
"""生成四则运算入门课程：加、减、乘的基础档，答案是多 token 数字。

协议沿用现有 proof 格式（`推导：…；答案：7。`）。严格解析器只拒绝标点与空白，
因此数字答案无需改动任何代码即可判分；限制只在模型是否被训练过输出数字。

档位（首期只做一位数与表内乘法，多位数后续再扩）：

  A1  一位 + 一位，不进位
  A2  一位 + 一位，进位
  S1  一位 - 一位，不退位（被减数 >= 减数）
  S2  一位数范围内退位（12-7 这类，被减数 10..18）
  M1  九九表

拆分以"有序数字对"为单位，训练与开发的数字对互斥。
"""

import argparse
import hashlib
import json
from pathlib import Path

QUESTION = "请计算{}。"
ANSWER = "推导：{}；答案：{}。"


def chain_add(a, b):
    s = a + b
    if s < 10:
        return f"{a}加{b}等于{s}"
    return f"{a}加{b}，个位{a}加{b}得{s}，写{s % 10}进1，等于{s}"


def chain_sub(a, b):
    d = a - b
    if a % 10 >= b:
        return f"{a}减{b}等于{d}"
    return f"{a}减{b}，个位{a % 10}减{b}不够，向十位借1，{a % 10 + 10}减{b}等于{d}"


def chain_mul(a, b):
    return f"{a}乘{b}等于{a * b}"


def row(level, group, question, chain, answer):
    return {
        "id": f"{level}-{hashlib.sha256((level + group + question).encode()).hexdigest()[:12]}",
        "category": f"arithmetic-{level}",
        "task": f"arithmetic-{level}",
        "difficulty": level,
        "question": question,
        "answer": str(answer),
        "group": f"{level}-{group}",
        "scene_group": f"{level}-{group}",
        "source": "project-original",
        "source_version": "arithmetic-v1",
        "license": "project-original; generated for the arithmetic curriculum",
        "facts": [],
        "rules": [],
        "support": None,
        "proof_depth": 0,
        "template": 0,
        "template_family": "calculate-0",
        "query_a": str(question),
        "query_b": "",
        "query_negated": False,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": ANSWER.format(chain, answer)},
        ],
    }


def build(level, items, chain_fn):
    op = "加" if level.startswith("a") else "减" if level.startswith("s") else "乘"
    if level.startswith("a"):
        result = lambda a, b: a + b
    elif level.startswith("s"):
        result = lambda a, b: a - b
    else:
        result = lambda a, b: a * b
    rows = []
    for i, (a, b) in enumerate(items):
        rows.append(row(level, f"{i:05d}", QUESTION.format(f"{a}{op}{b}"), chain_fn(a, b), result(a, b)))
    return rows


def verify_targets(rows):
    """严格解析器要求恰好一个「；答案：」且以句号结尾，任何偏差都会让判分全部失败。"""
    for item in rows:
        text = item["messages"][1]["content"]
        if text.count("；答案：") != 1 or not text.startswith("推导：") or not text.endswith("。"):
            raise SystemExit(f"bad target format: {text!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/arithmetic/v1")
    ap.add_argument("--dev-ratio", type=float, default=0.2)
    args = ap.parse_args()
    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)

    a1 = [(a, b) for a in range(1, 10) for b in range(1, 10) if a + b < 10]
    a2 = [(a, b) for a in range(1, 10) for b in range(1, 10) if a + b >= 10]
    s1 = [(a, b) for a in range(0, 10) for b in range(0, a + 1)]
    s2 = [(a, b) for a in range(10, 19) for b in range(1, 10) if a % 10 < b]
    m1 = [(a, b) for a in range(1, 10) for b in range(1, 10)]

    manifest = {"dev_ratio": args.dev_ratio, "levels": {}}
    for level, items, fn in (("a1", a1, chain_add), ("a2", a2, chain_add),
                             ("s1", s1, chain_sub), ("s2", s2, chain_sub),
                             ("m1", m1, chain_mul)):
        items = sorted(items)
        if level in ("a1", "a2", "m1"):
            # 加法与乘法可交换，(a,b) 与 (b,a) 是同一个事实，必须切在同一侧；
            # 按有序对切会让开发集大量出现训练里见过的数对（实测 m1 为 13/16）。
            keys = sorted({(min(a, b), max(a, b)) for a, b in items})
            cut = int(len(keys) * (1 - args.dev_ratio))
            by_side = {"train": set(keys[:cut]), "dev": set(keys[cut:])}
            splits = {name: [p for p in items if (min(p), max(p)) in by_side[name]]
                      for name in ("train", "dev")}
        else:
            cut = int(len(items) * (1 - args.dev_ratio))
            splits = {"train": items[:cut], "dev": items[cut:]}
        for name, subset in splits.items():
            rows = build(level, subset, fn)
            verify_targets(rows)
            path = root / f"{level}-{name}.proof.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for item in rows:
                    fh.write(json.dumps(item, ensure_ascii=False) + "\n")
            manifest["levels"][path.name] = {
                "rows": len(rows),
                "pairs": len(subset),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print(path, len(rows), "rows", len(subset), "pairs")

    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
