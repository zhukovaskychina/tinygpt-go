#!/usr/bin/env python3
"""生成数字比较课程 D1–D3（0–99），带小学式的位值推导链。

三档共用同一问句模板与三分类答案（大于/小于/相等），只改变需要判断的位值层数：

  D1  0–9 与 0–9        个位查表
  D2  两位数与一位数      位数不同 -> 位数多的更大
  D3  两位数与两位数      位数相同 -> 先比十位，十位相同再比个位

每对数字的两个顺序成一组，答案相反，因此"数字对 -> 答案"的记忆无法通过整组指标。
拆分以无序数字对为单位，训练与开发的数字对互斥。
"""

import argparse
import hashlib
import json
import random
from pathlib import Path

PREFIX = "请比较{}和{}的大小。"
ANSWER = "推导：{}；答案：{}。"


def rel(x, y):
    if x > y:
        return "大于"
    if x < y:
        return "小于"
    return "相等"


def chain_d1(a, b):
    return f"{a}和{b}都是一位数，{a}{rel(a, b)}{b}"


def chain_d2(x, y):
    return f"{x}是两位数，{y}是一位数。位数多的数大，所以{x}{rel(x, y)}{y}"


def chain_d3(a, b):
    ta, tb = a // 10, b // 10
    da, db = a % 10, b % 10
    if a == b:
        return f"{a}和{b}都是两位数。十位都是{ta}，个位都是{da}，两个数相等"
    if ta != tb:
        return (
            f"{a}和{b}都是两位数。位数相同，从十位比起："
            f"{a}的十位是{ta}，{b}的十位是{tb}。{ta}{rel(ta, tb)}{tb}，所以{a}{rel(a, b)}{b}"
        )
    return f"{a}和{b}都是两位数。十位都是{ta}，比个位：{da}{rel(da, db)}{db}，所以{a}{rel(a, b)}{b}"


def row(level, group, x, y, chain):
    question = PREFIX.format(x, y)
    answer = rel(x, y)
    return {
        "id": f"{level}-{group}-{hashlib.sha256((level + group + question).encode()).hexdigest()[:12]}",
        "category": f"numeric-{level}",
        "task": f"numeric-{level}",
        "difficulty": level,
        "question": question,
        "answer": answer,
        "group": f"{level}-{group}",
        "scene_group": f"{level}-{group}",
        "source": "project-original",
        "source_version": "numeric-compare-v1",
        "license": "project-original; generated for the numeric comparison curriculum",
        "facts": [],
        "rules": [],
        "support": None,
        "proof_depth": 0,
        "template": 0,
        "template_family": "compare-0",
        "query_a": str(x),
        "query_b": str(y),
        "query_negated": False,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": ANSWER.format(chain, answer)},
        ],
    }


def build_level(level, pairs, chain_fn):
    rows = []
    for i, (x, y) in enumerate(pairs):
        group = f"{i:05d}"
        rows.append(row(level, group, x, y, chain_fn(x, y)))
        rows.append(row(level, group, y, x, chain_fn(y, x)))
    return rows


def verify_targets(rows):
    """严格解析器要求恰好一个「；答案：」且以句号结尾，任何偏差都会让判分全部失败。"""
    for item in rows:
        text = item["messages"][1]["content"]
        if text.count("；答案：") != 1 or not text.startswith("推导：") or not text.endswith("。"):
            raise SystemExit(f"bad target format: {text!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/numeric-compare/v1")
    ap.add_argument("--dev-ratio", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)

    d1 = [(a, b) for a in range(10) for b in range(a, 10)]
    d2 = [(x, y) for x in range(10, 100) for y in range(10)]
    d3 = [(a, b) for a in range(10, 100) for b in range(a, 100)]

    manifest = {"seed": args.seed, "dev_ratio": args.dev_ratio, "levels": {}}
    for level, pairs, fn in (("d1", d1, chain_d1), ("d2", d2, chain_d2), ("d3", d3, chain_d3)):
        rng.shuffle(pairs)
        cut = int(len(pairs) * (1 - args.dev_ratio))
        for name, subset in (("train", pairs[:cut]), ("dev", pairs[cut:])):
            rows = build_level(level, subset, fn)
            verify_targets(rows)
            path = root / f"{level}-{name}.proof.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for item in rows:
                    fh.write(json.dumps(item, ensure_ascii=False) + "\n")
            answers = {}
            for item in rows:
                answers[item["answer"]] = answers.get(item["answer"], 0) + 1
            manifest["levels"][path.name] = {
                "rows": len(rows),
                "pairs": len(subset),
                "answers": answers,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print(path, len(rows), "rows", len(subset), "pairs", answers)

    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
