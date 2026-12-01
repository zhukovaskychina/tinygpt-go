#!/usr/bin/env python3
"""Generate a large arithmetic and linear-equation corpus.

New package only; refuses to touch an existing directory. Direct answers, one
row per question. Arithmetic covers add/subtract/multiply/divide (exact and
with remainder) plus one two-step precedence task. Equations cover E1-E5.

Rows are split by a hash of the question string, and the union of seen
questions is used to keep train and dev disjoint even when a question repeats.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ARITH_LEVELS = [
    "add-1d", "add-2d", "add-3d",
    "sub-1d", "sub-2d", "sub-3d",
    "mul-1x1", "mul-2x1", "mul-2x2",
    "div-exact-1x1", "div-exact-2x1", "div-remainder-2x1",
    "mixed-precedence",
]
EQ_TIERS = ["e1", "e2", "e3", "e4", "e5"]
COMPARE_LEVELS = [
    "compare-1d", "compare-2d", "compare-3d", "compare-6d",
    "compare-signed", "compare-signed-6d", "compare-equal",
    "max-of-3", "min-of-3",
]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def question_hash(question: str) -> int:
    return int.from_bytes(hashlib.sha256(question.encode()).digest()[:8], "big")


def gen_arith(level: str, rng: random.Random) -> tuple[str, str, dict]:
    if level == "add-1d":
        a, b = rng.randint(0, 9), rng.randint(0, 9)
        return f"请计算{a}加{b}。", str(a + b), {"num_a": a, "num_b": b, "op": "+"}
    if level == "add-2d":
        a, b = rng.randint(10, 99), rng.randint(10, 99)
        return f"请计算{a}加{b}。", str(a + b), {"num_a": a, "num_b": b, "op": "+"}
    if level == "add-3d":
        a, b = rng.randint(100, 999), rng.randint(100, 999)
        return f"请计算{a}加{b}。", str(a + b), {"num_a": a, "num_b": b, "op": "+"}
    if level == "sub-1d":
        a = rng.randint(0, 9)
        b = rng.randint(0, a)
        return f"请计算{a}减{b}。", str(a - b), {"num_a": a, "num_b": b, "op": "-"}
    if level == "sub-2d":
        a = rng.randint(10, 99)
        b = rng.randint(0, a)
        return f"请计算{a}减{b}。", str(a - b), {"num_a": a, "num_b": b, "op": "-"}
    if level == "sub-3d":
        a = rng.randint(100, 999)
        b = rng.randint(0, a)
        return f"请计算{a}减{b}。", str(a - b), {"num_a": a, "num_b": b, "op": "-"}
    if level == "mul-1x1":
        a, b = rng.randint(1, 9), rng.randint(1, 9)
        return f"请计算{a}乘{b}。", str(a * b), {"num_a": a, "num_b": b, "op": "*"}
    if level == "mul-2x1":
        a, b = rng.randint(10, 99), rng.randint(2, 9)
        return f"请计算{a}乘{b}。", str(a * b), {"num_a": a, "num_b": b, "op": "*"}
    if level == "mul-2x2":
        a, b = rng.randint(10, 99), rng.randint(10, 99)
        return f"请计算{a}乘{b}。", str(a * b), {"num_a": a, "num_b": b, "op": "*"}
    if level == "div-exact-1x1":
        b = rng.randint(2, 9)
        q = rng.randint(1, 9)
        return f"请计算{b * q}除以{b}。", str(q), {"num_a": b * q, "num_b": b, "op": "/"}
    if level == "div-exact-2x1":
        b = rng.randint(2, 9)
        q = rng.randint(10, 99)
        return f"请计算{b * q}除以{b}。", str(q), {"num_a": b * q, "num_b": b, "op": "/"}
    if level == "div-remainder-2x1":
        b = rng.randint(2, 9)
        q = rng.randint(1, 99)
        r = rng.randint(1, b - 1)
        a = b * q + r
        return f"请计算{a}除以{b}。", f"{q}余{r}", {"num_a": a, "num_b": b, "op": "/"}
    if level == "mixed-precedence":
        a, b, c = rng.randint(0, 20), rng.randint(1, 9), rng.randint(1, 9)
        return f"请计算{a}加{b}乘{c}。", str(a + b * c), {"num_a": a, "num_b": b, "num_c": c, "op": "+*"}
    raise ValueError(level)


def gen_equation(tier: str, rng: random.Random) -> tuple[str, str, dict]:
    if tier == "e1":
        x, a = rng.randint(1, 99), rng.randint(1, 99)
        b = x + a
        return f"请解方程。x加{a}等于{b}，求x。", f"x={x}", {"params": [a, b], "solution": x}
    if tier == "e2":
        a, x = rng.randint(2, 9), rng.randint(1, 99)
        return f"请解方程。{a}x等于{a * x}，求x。", f"x={x}", {"params": [a], "solution": x}
    if tier == "e3":
        a, x, c = rng.randint(2, 9), rng.randint(1, 99), rng.randint(1, 99)
        b = a * x + c
        return f"请解方程。{a}x加{c}等于{b}，求x。", f"x={x}", {"params": [a, c], "solution": x}
    if tier == "e4":
        a, x, c = rng.randint(2, 9), rng.randint(1, 99), rng.randint(1, 99)
        d = a * (x + c)
        return f"请解方程。{a}(x加{c})等于{d}，求x。", f"x={x}", {"params": [a, c], "solution": x}
    if tier == "e5":
        a = rng.randint(2, 9)
        c = rng.randint(1, a - 1)
        x = rng.randint(1, 99)
        b = rng.randint(1, 99)
        d = b + (a - c) * x
        return f"请解方程。{a}x加{b}等于{c}x加{d}，求x。", f"x={x}", {"params": [a, b, c, d], "solution": x}
    raise ValueError(tier)


def gen_compare(level: str, rng: random.Random) -> tuple[str, str, dict]:
    if level == "compare-1d":
        a, b = rng.randint(0, 9), rng.randint(0, 9)
    elif level == "compare-2d":
        a, b = rng.randint(0, 99), rng.randint(0, 99)
    elif level == "compare-3d":
        a, b = rng.randint(0, 999), rng.randint(0, 999)
    elif level == "compare-6d":
        a, b = rng.randint(0, 999999), rng.randint(0, 999999)
    elif level == "compare-signed":
        a, b = rng.randint(-999, 999), rng.randint(-999, 999)
    elif level == "compare-signed-6d":
        a, b = rng.randint(-999999, 999999), rng.randint(-999999, 999999)
    elif level == "compare-equal":
        a = rng.randint(0, 999999)
        b = a
    elif level in ("max-of-3", "min-of-3"):
        a, b, c = rng.randint(-999, 999), rng.randint(-999, 999), rng.randint(-999, 999)
        answer = str(max(a, b, c) if level == "max-of-3" else min(a, b, c))
        word = "最大" if level == "max-of-3" else "最小"
        return f"请找出{a}、{b}、{c}中{word}的数。", answer, {"num_a": a, "num_b": b, "num_c": c}
    else:
        raise ValueError(level)
    answer = "大于" if a > b else "小于" if a < b else "等于"
    return f"请比较{a}和{b}的大小。", answer, {"num_a": a, "num_b": b}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/brute-force/v1")
    ap.add_argument("--arith-rows", type=int, default=800_000)
    ap.add_argument("--equation-rows", type=int, default=400_000)
    ap.add_argument("--compare-rows", type=int, default=400_000)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--dev-rate", type=float, default=0.05)
    args = ap.parse_args()
    out = ROOT / args.out
    if out.exists():
        raise FileExistsError(f"preserving existing package: {out}")
    if args.arith_rows < 1 or args.equation_rows < 1 or args.compare_rows < 1 or not (0 < args.dev_rate < 1):
        raise ValueError("invalid row or split counts")

    out.mkdir(parents=True)
    (out / "arithmetic").mkdir()
    (out / "equations").mkdir()
    (out / "comparison").mkdir()
    seen: set[int] = set()

    def target(h: int) -> str:
        return "dev" if h % round(1 / args.dev_rate) == 0 else "train"

    counts: dict[str, dict[str, int]] = {}
    handles = {
        (family, split): (out / family / f"{split}.direct.jsonl").open("w", encoding="utf-8")
        for family in ("arithmetic", "equations", "comparison") for split in ("train", "dev")
    }

    def emit(family: str, level: str, question: str, answer: str, extra: dict) -> None:
        h = question_hash(question)
        split = target(h)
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
        counts.setdefault(family, {}).setdefault(level, {"train": 0, "dev": 0})[split] += 1
        handles[(family, split)].write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    rng = random.Random(args.seed)
    for i in range(args.arith_rows):
        level = ARITH_LEVELS[i % len(ARITH_LEVELS)]
        question, answer, extra = gen_arith(level, rng)
        emit("arithmetic", level, question, answer, extra)
    for i in range(args.equation_rows):
        tier = EQ_TIERS[i % len(EQ_TIERS)]
        question, answer, extra = gen_equation(tier, rng)
        emit("equations", tier, question, answer, extra)
    for i in range(args.compare_rows):
        level = COMPARE_LEVELS[i % len(COMPARE_LEVELS)]
        question, answer, extra = gen_compare(level, rng)
        emit("comparison", level, question, answer, extra)
    for handle in handles.values():
        handle.close()

    files = {}
    for path in sorted(out.glob("*/*.jsonl")):
        files[str(path.relative_to(out)).replace("\\", "/")] = {
            "rows": sum(1 for _ in path.open(encoding="utf-8")),
            "sha256": sha(path.read_bytes()),
        }
    manifest = {
        "schema": "brute-force-v1",
        "status": "frozen-before-training",
        "seed": args.seed,
        "dev_rate": args.dev_rate,
        "arith_levels": ARITH_LEVELS,
        "equation_tiers": EQ_TIERS,
        "compare_levels": COMPARE_LEVELS,
        "split_rule": "sha256(question)[:8] mod 20 == 0 -> dev; a question never appears in both splits",
        "answer_formats": {
            "arithmetic": "plain integer; div-remainder-2x1 uses 'q余r'",
            "equations": "x=<integer>",
            "comparison": "大于/小于/等于; max/min levels answer the number itself",
        },
        "counts": counts,
        "files": files,
        "note": "direct answers only; proof-chain corpora remain in data/arithmetic and data/equations",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"arith_rows": args.arith_rows, "equation_rows": args.equation_rows, "compare_rows": args.compare_rows,
                      "unique_questions": len(seen), "files": files}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
