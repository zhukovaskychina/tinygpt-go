#!/usr/bin/env python3
"""Fill the five missing elementary-school math families.

decimals, mixed numbers, parallelogram/trapezoid areas, ratios, word problems.
All characters are checked against the 4,161-char unified vocabulary; all answers
are exact (integer, decimal, fraction, or mixed number), no floating point.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from math import gcd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
OUT = ROOT / "data/brute-force/v1"

FAMILIES = {
    "decimals": ["add-1dp", "sub-1dp", "mul-1dp-int", "mul-1dp", "div-1dp-int",
                 "compare-1dp", "compare-2dp"],
    "mixed-numbers": ["improper-to-mixed", "mixed-to-improper", "mixed-add", "mixed-sub", "mixed-compare"],
    "areas": ["parallelogram-area", "trapezoid-area", "parallelogram-perimeter"],
    "ratios": ["missing-term", "simplify", "divide"],
    "word-problems": ["shopping-total", "shopping-change", "share", "distance", "reading", "work", "two-step"],
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qhash(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def fmt_scaled(x: int, places: int) -> str:
    sign = "-" if x < 0 else ""
    x = abs(x)
    if places == 1:
        s = f"{x // 10}.{x % 10}"
    elif places == 2:
        s = f"{x // 100}.{x % 100:02d}"
    else:
        raise ValueError(places)
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return sign + s


def mixed_text(total_num: int, den: int) -> str:
    q, r = divmod(total_num, den)
    if r == 0:
        return str(q)
    g = gcd(r, den)
    r, den = r // g, den // g
    return f"{den}分之{r}" if q == 0 else f"{q}又{den}分之{r}"


def gen(family: str, level: str, rng: random.Random) -> tuple[str, str, dict]:
    if family == "decimals":
        if level in ("add-1dp", "sub-1dp", "compare-1dp"):
            a, b = rng.randint(1, 999), rng.randint(1, 999)
            if level == "sub-1dp" and b > a:
                a, b = b, a
            x, y = fmt_scaled(a, 1), fmt_scaled(b, 1)
            if level == "add-1dp":
                return f"请计算{x}加{y}。", fmt_scaled(a + b, 1), {"a": a, "b": b, "places": 1}
            if level == "sub-1dp":
                return f"请计算{x}减{y}。", fmt_scaled(a - b, 1), {"a": a, "b": b, "places": 1}
            ans = "大于" if a > b else "小于" if a < b else "等于"
            return f"请比较{x}和{y}的大小。", ans, {"a": a, "b": b, "places": 1}
        if level == "compare-2dp":
            a, b = rng.randint(1, 9999), rng.randint(1, 9999)
            x, y = fmt_scaled(a, 2), fmt_scaled(b, 2)
            ans = "大于" if a > b else "小于" if a < b else "等于"
            return f"请比较{x}和{y}的大小。", ans, {"a": a, "b": b, "places": 2}
        if level == "mul-1dp-int":
            a, b = rng.randint(1, 999), rng.randint(2, 9)
            return f"请计算{fmt_scaled(a, 1)}乘{b}。", fmt_scaled(a * b, 1), {"a": a, "b": b, "places": 1}
        if level == "mul-1dp":
            a, b = rng.randint(1, 99), rng.randint(1, 99)
            return f"请计算{fmt_scaled(a, 1)}乘{fmt_scaled(b, 1)}。", fmt_scaled(a * b, 2), {"a": a, "b": b, "places": 2}
        if level == "div-1dp-int":
            b, q = rng.randint(2, 9), rng.randint(1, 999)
            a = q * b
            return f"请计算{fmt_scaled(a, 1)}除以{b}。", fmt_scaled(q, 1), {"a": a, "b": b, "places": 1}
        raise ValueError((family, level))
    if family == "mixed-numbers":
        if level == "improper-to-mixed":
            d = rng.randint(2, 9)
            q = rng.randint(1, 9)
            r = rng.randint(1, d - 1)
            n = q * d + r
            return f"请把{d}分之{n}化成带分数。", mixed_text(n, d), {"n": n, "d": d}
        if level == "mixed-to-improper":
            d = rng.randint(2, 9)
            q = rng.randint(1, 9)
            r = rng.randint(1, d - 1)
            n = q * d + r
            return f"请把{q}又{d}分之{r}化成假分数。", f"{d}分之{n}", {"n": n, "d": d}
        if level in ("mixed-add", "mixed-sub", "mixed-compare"):
            d = rng.randint(2, 9)
            q1, r1 = rng.randint(1, 9), rng.randint(1, d - 1)
            q2, r2 = rng.randint(1, 9), rng.randint(1, d - 1)
            n1, n2 = q1 * d + r1, q2 * d + r2
            if level == "mixed-add":
                return f"请计算{q1}又{d}分之{r1}加{q2}又{d}分之{r2}。", mixed_text(n1 + n2, d), {"n1": n1, "n2": n2, "d": d}
            if level == "mixed-sub":
                if n2 > n1:
                    n1, n2 = n2, n1
                q1, r1 = divmod(n1, d)
                q2, r2 = divmod(n2, d)
                return f"请计算{q1}又{d}分之{r1}减{q2}又{d}分之{r2}。", mixed_text(n1 - n2, d), {"n1": n1, "n2": n2, "d": d}
            ans = "大于" if n1 > n2 else "小于" if n1 < n2 else "等于"
            return f"请比较{q1}又{d}分之{r1}和{q2}又{d}分之{r2}的大小。", ans, {"n1": n1, "n2": n2, "d": d}
        raise ValueError((family, level))
    if family == "areas":
        if level == "parallelogram-area":
            a, b = rng.randint(2, 999), rng.randint(2, 999)
            return f"平行四边形底{a}高{b}，面积是多少？", str(a * b), {"a": a, "b": b}
        if level == "parallelogram-perimeter":
            a, b = rng.randint(2, 999), rng.randint(2, 999)
            return f"平行四边形两条边是{a}和{b}，周长是多少？", str(2 * (a + b)), {"a": a, "b": b}
        if level == "trapezoid-area":
            a, b = rng.randint(2, 999), rng.randint(2, 999)
            c = rng.randint(2, 999)
            total = (a + b) * c
            if total % 2:
                c += 1
                total = (a + b) * c
            return f"梯形上底{a}下底{b}高{c}，面积是多少？", str(total // 2), {"a": a, "b": b, "c": c}
        raise ValueError((family, level))
    if family == "ratios":
        if level == "missing-term":
            a, b = rng.randint(1, 99), rng.randint(1, 99)
            k = rng.randint(1, 99)
            c, d = a * k, b * k
            return f"解比例：{a}比{b}等于{c}比多少？", str(d), {"a": a, "b": b, "c": c, "d": d}
        if level == "simplify":
            a, b = rng.randint(2, 999), rng.randint(2, 999)
            g = gcd(a, b)
            return f"请把{a}比{b}化成最简整数比。", f"{a // g}比{b // g}", {"a": a, "b": b}
        if level == "divide":
            a, b = rng.randint(1, 99), rng.randint(1, 99)
            k = rng.randint(1, 99)
            total = (a + b) * k
            return f"把{total}按{a}比{b}分成两份，各是多少？", f"{a * k}和{b * k}", {"a": a, "b": b, "total": total}
        raise ValueError((family, level))
    if family == "word-problems":
        if level == "shopping-total":
            a, b = rng.randint(1, 99), rng.randint(1, 99)
            return f"小明买{a}支铅笔，每支{b}元，一共多少元？", str(a * b), {"a": a, "b": b}
        if level == "shopping-change":
            n, b = rng.randint(2, 999), rng.randint(1, 998)
            n = max(n, b)
            return f"小明有{n}元，买了{b}元的东西，还剩多少元？", str(n - b), {"n": n, "b": b}
        if level == "share":
            a, per = rng.randint(2, 99), rng.randint(1, 99)
            return f"把{a * per}个苹果平均分给{a}个人，每人多少个？", str(per), {"a": a, "per": per}
        if level == "distance":
            a, b = rng.randint(1, 99), rng.randint(1, 99)
            return f"小明每小时走{a}千米，走{b}小时，一共走多少千米？", str(a * b), {"a": a, "b": b}
        if level == "reading":
            a, days = rng.randint(2, 99), rng.randint(1, 99)
            return f"一本书{a * days}页，每天读{a}页，几天读完？", str(days), {"a": a, "days": days}
        if level == "work":
            a, b = rng.randint(1, 999), rng.randint(1, 99)
            return f"每天做{a}道题，{b}天一共做多少道题？", str(a * b), {"a": a, "b": b}
        if level == "two-step":
            a, b = rng.randint(1, 99), rng.randint(1, 99)
            cost = a * b
            n = rng.randint(cost, cost + 999)
            return f"小明有{n}元，买了{a}个{b}元的本子，还剩多少元？", str(n - cost), {"a": a, "b": b, "n": n}
        raise ValueError((family, level))
    raise ValueError(family)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows-per-family", type=int, default=200_000)
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--dev-rate", type=float, default=0.05)
    ap.add_argument("--families", default=",".join(FAMILIES), help="comma-separated subset")
    args = ap.parse_args()
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8"))
    rng = random.Random(args.seed)

    selected = [name for name in args.families.split(",") if name]
    for family in selected:
        levels = FAMILIES[family]
        out = OUT / family
        if out.exists():
            raise FileExistsError(f"preserving existing family: {out}")
        out.mkdir()
        for level in levels:
            for _ in range(100):
                text = gen(family, level, rng)[0]
                missing = sorted({c for c in text if "一" <= c <= "鿿" and c not in vocab})
                if missing:
                    raise ValueError(f"{family}/{level} uses out-of-vocabulary characters: {missing}")
        handles = {split: (out / f"{split}.direct.jsonl").open("w", encoding="utf-8") for split in ("train", "dev")}
        counts = {level: {"train": 0, "dev": 0} for level in levels}
        seen: set[int] = set()
        for i in range(args.rows_per_family):
            level = levels[i % len(levels)]
            question, answer, extra = gen(family, level, rng)
            h = qhash(question)
            split = "dev" if h % round(1 / args.dev_rate) == 0 else "train"
            seen.add(h)
            row = {
                "id": f"{family}-{h:016x}", "task": f"{family}-{level}", "category": f"{family}-{level}",
                "difficulty": level, "question": question, "answer": answer,
                "group": f"{family}-{h:016x}", "scene_group": f"{family}-{h:016x}",
                "source": "project-original", "source_version": "brute-force-elementary-v1",
                "license": "project-original; generated for the elementary curriculum",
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
        print(family, json.dumps({"rows": args.rows_per_family, "unique": len(seen)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
