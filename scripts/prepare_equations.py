#!/usr/bin/env python3
"""生成小学方程课程 E1–E5，答案形式固定为 x=<整数>。

  E1  x + b = c              两边同时减 b
  E2  a*x = c                两边同时除以 a
  E3  a*x + b = c            先减 b，再除以 a
  E4  a*(x + b) = c          先除以 a，再减 b
  E5  a*x + b = c*x + d      两边都有 x：先减 c*x，再减 b，再除以 (a-c)

所有解都限定为正整数。每道题的解唯一，推导链只写等式两边同时做的运算。
"""

import argparse
import hashlib
import json
from pathlib import Path

ANSWER = "推导：{}；答案：{}。"


def row(level, group, question, chain, variable_value):
    answer = f"x={variable_value}"
    return {
        "id": f"{level}-{hashlib.sha256((level + group + question).encode()).hexdigest()[:12]}",
        "category": f"equation-{level}",
        "task": f"equation-{level}",
        "difficulty": level,
        "question": question,
        "answer": answer,
        "group": f"{level}-{group}",
        "scene_group": f"{level}-{group}",
        "source": "project-original",
        "source_version": "equation-v1",
        "license": "project-original; generated for the equation curriculum",
        "facts": [],
        "rules": [],
        "support": None,
        "proof_depth": 0,
        "template": 0,
        "template_family": "solve-0",
        "query_a": f"x={variable_value}",
        "query_b": "",
        "query_negated": False,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": ANSWER.format(chain, answer)},
        ],
    }


def e1(x, b):
    c = x + b
    q = f"请解方程。x加{b}等于{c}。"
    chain = f"x加{b}等于{c}。两边同时减{b}：x等于{c}减{b}，即x等于{x}"
    return q, chain, x


def e2(a, x):
    c = a * x
    q = f"请解方程。{a}x等于{c}。"
    chain = f"{a}x等于{c}。两边同时除以{a}：x等于{c}除以{a}，即x等于{x}"
    return q, chain, x


def e3(a, b, x):
    c = a * x + b
    q = f"请解方程。{a}x加{b}等于{c}。"
    chain = (
        f"{a}x加{b}等于{c}。两边同时减{b}：{a}x等于{c - b}。"
        f"两边同时除以{a}：x等于{c - b}除以{a}，即x等于{x}"
    )
    return q, chain, x


def e4(a, b, x):
    c = a * (x + b)
    q = f"请解方程。{a}乘(x加{b})等于{c}。"
    chain = (
        f"{a}乘(x加{b})等于{c}。两边同时除以{a}：x加{b}等于{c // a}。"
        f"两边同时减{b}：x等于{c // a}减{b}，即x等于{x}"
    )
    return q, chain, x


def xterm(coef):
    return "x" if coef == 1 else f"{coef}x"


def e5(a, c, b, x):
    d = (a - c) * x + b
    left, right = f"{xterm(a)}加{b}", f"{xterm(c)}加{d}"
    q = f"请解方程。{left}等于{right}。"
    moved = f"{xterm(a - c)}加{b}"
    chain = (
        f"{left}等于{right}。两边同时减{xterm(c)}：{moved}等于{d}。"
        f"两边同时减{b}：{xterm(a - c)}等于{d - b}。"
        f"两边同时除以{a - c}：x等于{d - b}除以{a - c}，即x等于{x}"
    )
    return q, chain, x


def build(level, params, fn):
    rows = []
    for i, args in enumerate(params):
        q, chain, v = fn(*args)
        rows.append(row(level, f"{i:05d}", q, chain, v))
    return rows


def verify_targets(rows):
    for item in rows:
        text = item["messages"][1]["content"]
        if text.count("；答案：") != 1 or not text.startswith("推导：") or not text.endswith("。"):
            raise SystemExit(f"bad target format: {text!r}")
        if not item["answer"].startswith("x="):
            raise SystemExit(f"bad answer: {item['answer']!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/equations/v1")
    ap.add_argument("--dev-ratio", type=float, default=0.2)
    args = ap.parse_args()
    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)

    levels = {
        "e1": ([(x, b) for x in range(1, 10) for b in range(1, 10)], e1),
        "e2": ([(a, x) for a in range(2, 10) for x in range(1, 10)], e2),
        "e3": ([(a, b, x) for a in range(2, 6) for b in range(1, 10) for x in range(1, 10)], e3),
        "e4": ([(a, b, x) for a in range(2, 6) for b in range(1, 6) for x in range(1, 7)], e4),
        "e5": ([(a, c, b, x) for a in range(2, 6) for c in range(1, a) for b in range(1, 10) for x in range(1, 7)], e5),
    }

    manifest = {"dev_ratio": args.dev_ratio, "levels": {}}
    for level, (params, fn) in levels.items():
        cut = int(len(params) * (1 - args.dev_ratio))
        for name, subset in (("train", params[:cut]), ("dev", params[cut:])):
            rows = build(level, subset, fn)
            verify_targets(rows)
            path = root / f"{level}-{name}.proof.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for item in rows:
                    fh.write(json.dumps(item, ensure_ascii=False) + "\n")
            manifest["levels"][path.name] = {
                "rows": len(rows),
                "params": len(subset),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print(path, len(rows), "rows", len(subset), "params")

    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
