#!/usr/bin/env python3
"""Large operator-precedence and fraction corpora, inside the 649-char vocabulary.

Precedence is written with Chinese operator words and worded grouping
("{a}加{b}的和乘{c}") because parentheses and the minus sign are absent from the
base vocabulary. Fractions are written "{den}分之{num}" because "/" and "." are
absent. All answers are non-negative and reduced.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from math import gcd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "out/reasoning-expansion/name-pool-scaling-v2/nameneutral-init.json"
PRECEDENCE = ["pm", "md", "add-mul", "mul-add", "div-add", "sub-mul",
              "paren-add-mul", "paren-add-div", "three-ops", "paren-two"]
FRACTIONS = ["frac-add", "frac-sub", "frac-mul", "frac-div", "frac-compare", "frac-simplify"]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qhash(q: str) -> int:
    return int.from_bytes(hashlib.sha256(q.encode()).digest()[:8], "big")


def frac_text(a: int, b: int) -> str:
    if b == 0:
        raise ValueError("zero denominator")
    if b < 0:
        a, b = -a, -b
    g = gcd(abs(a), b) or 1
    a //= g
    b //= g
    return str(a) if b == 1 else f"{b}分之{a}"


def gen_precedence(level: str, rng: random.Random) -> tuple[str, str, dict]:
    if level == "pm":
        a, b = rng.randint(0, 99), rng.randint(0, 99)
        c = rng.randint(0, a + b)
        return f"请计算{a}加{b}减{c}。", str(a + b - c), {"nums": [a, b, c]}
    if level == "md":
        c, m, b = rng.randint(2, 9), rng.randint(1, 20), rng.randint(1, 9)
        a = c * m
        return f"请计算{a}乘{b}除以{c}。", str(m * b), {"nums": [a, b, c]}
    if level == "add-mul":
        a, b, c = rng.randint(0, 99), rng.randint(1, 9), rng.randint(1, 9)
        return f"请计算{a}加{b}乘{c}。", str(a + b * c), {"nums": [a, b, c]}
    if level == "mul-add":
        a, b, c = rng.randint(1, 9), rng.randint(1, 9), rng.randint(0, 99)
        return f"请计算{a}乘{b}加{c}。", str(a * b + c), {"nums": [a, b, c]}
    if level == "div-add":
        c, q, b = rng.randint(2, 9), rng.randint(1, 20), rng.randint(0, 99)
        a = c * q
        return f"请计算{a}除以{c}加{b}。", str(q + b), {"nums": [a, c, b]}
    if level == "sub-mul":
        b, c = rng.randint(1, 9), rng.randint(1, 9)
        a = b * c + rng.randint(0, 99)
        return f"请计算{a}减{b}乘{c}。", str(a - b * c), {"nums": [a, b, c]}
    if level == "paren-add-mul":
        a, b, c = rng.randint(0, 99), rng.randint(0, 99), rng.randint(1, 9)
        return f"请计算{a}加{b}的和乘{c}。", str((a + b) * c), {"nums": [a, b, c]}
    if level == "paren-add-div":
        c = rng.randint(2, 9)
        total = c * rng.randint(1, 40)
        a = rng.randint(0, total)
        b = total - a
        return f"请计算{a}加{b}的和除以{c}。", str(total // c), {"nums": [a, b, c]}
    if level == "three-ops":
        b, c = rng.randint(1, 9), rng.randint(1, 9)
        d = rng.randint(0, 99)
        a = rng.randint(0, 99)
        while a + b * c < d:
            d = rng.randint(0, a + b * c)
        return f"请计算{a}加{b}乘{c}减{d}。", str(a + b * c - d), {"nums": [a, b, c, d]}
    if level == "paren-two":
        a, b, c = rng.randint(0, 99), rng.randint(0, 99), rng.randint(1, 9)
        d = rng.randint(0, (a + b) * c)
        return f"请计算{a}加{b}的和乘{c}减{d}。", str((a + b) * c - d), {"nums": [a, b, c, d]}
    raise ValueError(level)


def gen_fraction(level: str, rng: random.Random) -> tuple[str, str, dict]:
    if level in ("frac-add", "frac-sub"):
        c = rng.randint(2, 20)
        a = rng.randint(1, 3 * c)
        b = rng.randint(1, 3 * c)
        if level == "frac-sub" and b > a:
            a, b = b, a
        op = "加" if level == "frac-add" else "减"
        return f"请计算{c}分之{a}{op}{c}分之{b}。", frac_text(a + b if op == "加" else a - b, c), {"nums": [a, b, c]}
    if level in ("frac-mul", "frac-div"):
        a, b, c, d = rng.randint(1, 12), rng.randint(1, 12), rng.randint(1, 12), rng.randint(1, 12)
        if level == "frac-mul":
            return f"请计算{b}分之{a}乘{d}分之{c}。", frac_text(a * c, b * d), {"nums": [a, b, c, d]}
        return f"请计算{b}分之{a}除以{d}分之{c}。", frac_text(a * d, b * c), {"nums": [a, b, c, d]}
    if level == "frac-compare":
        a, b, c, d = rng.randint(1, 12), rng.randint(1, 12), rng.randint(1, 12), rng.randint(1, 12)
        left, right = a * d, c * b
        answer = "大于" if left > right else "小于" if left < right else "等于"
        return f"请比较{b}分之{a}和{d}分之{c}的大小。", answer, {"nums": [a, b, c, d]}
    if level == "frac-simplify":
        b = rng.randint(2, 20)
        a = rng.randint(1, 3 * b)
        return f"请把{b}分之{a}化成最简分数。", frac_text(a, b), {"nums": [a, b]}
    raise ValueError(level)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows-per-family", type=int, default=300_000)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--dev-rate", type=float, default=0.05)
    args = ap.parse_args()
    root = ROOT / "data/brute-force/v1"
    if not root.exists():
        raise FileNotFoundError("run prepare_brute_force.py first")
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    rng = random.Random(args.seed)

    families = {"precedence": (PRECEDENCE, gen_precedence), "fractions": (FRACTIONS, gen_fraction)}
    for family, (levels, fn) in families.items():
        out = root / family
        if out.exists():
            raise FileExistsError(f"preserving existing family: {out}")
        out.mkdir()
        for level in levels:
            text = fn(level, rng)[0]
            missing = sorted({ch for ch in text if "一" <= ch <= "鿿" and ch not in vocab})
            if missing:
                raise ValueError(f"{level} uses out-of-vocabulary characters: {missing}")
        handles = {split: (out / f"{split}.direct.jsonl").open("w", encoding="utf-8") for split in ("train", "dev")}
        counts = {level: {"train": 0, "dev": 0} for level in levels}
        seen: set[int] = set()
        for i in range(args.rows_per_family):
            level = levels[i % len(levels)]
            question, answer, extra = fn(level, rng)
            h = qhash(question)
            split = "dev" if h % round(1 / args.dev_rate) == 0 else "train"
            seen.add(h)
            row = {
                "id": f"{family}-{h:016x}", "task": f"{family}-{level}", "category": f"{family}-{level}",
                "difficulty": level, "question": question, "answer": answer,
                "group": f"{family}-{h:016x}", "scene_group": f"{family}-{h:016x}",
                "source": "project-original", "source_version": "brute-force-v1",
                "license": "project-original; generated for the brute-force curriculum",
                **extra,
                "messages": [{"role": "user", "content": question},
                             {"role": "assistant", "content": f"答案：{answer}。"}],
            }
            counts[level][split] += 1
            handles[split].write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        for handle in handles.values():
            handle.close()
        files = {path.name: {"rows": sum(1 for _ in path.open(encoding="utf-8")), "sha256": sha(path.read_bytes())}
                 for path in sorted(out.glob("*.jsonl"))}
        manifest = {"schema": f"brute-force-{family}-v1", "status": "frozen-before-training",
                    "seed": args.seed, "dev_rate": args.dev_rate, "levels": levels,
                    "rows": args.rows_per_family, "unique_questions": len(seen), "counts": counts, "files": files}
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(family, json.dumps({"rows": args.rows_per_family, "unique": len(seen), "files": files}, ensure_ascii=False))


if __name__ == "__main__":
    main()
