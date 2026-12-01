#!/usr/bin/env python3
"""Second wave of task families: inequalities, systems, percent, averages,
volumes, sequences, time conversions, square roots, gcd/lcm.

These use the extended vocabulary (base 649 chars plus vocab-extension.txt),
because '=', '余', '百', '倍', '约' and several unit words are absent from the
base inventory.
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
EXT = ROOT / "data/brute-force/v1/vocab-extension.txt"

FAMILIES = {
    "inequalities": ["add-gt", "add-lt", "mul-gt", "mul-lt", "sub-gt"],
    "systems": ["sum-diff", "diff-sum"],
    "percent": ["percent-of", "percent-ratio"],
    "averages": ["avg-3", "avg-4", "avg-5"],
    "volumes": ["cuboid-volume", "cube-volume"],
    "sequences": ["seq-up", "seq-down"],
    "conversions": ["week-day", "day-hour", "hour-minute", "minute-second", "hour-second", "day-second",
                    "meter-centimeter", "meter-millimeter", "centimeter-millimeter",
                    "kilometer-meter", "kilogram-gram", "liter-milliliter"],
    "square-root": ["square", "square-plus"],
    "gcd-lcm": ["gcd", "lcm"],
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qhash(q: str) -> int:
    return int.from_bytes(hashlib.sha256(q.encode()).digest()[:8], "big")


def gen(family: str, level: str, rng: random.Random) -> tuple[str, str, dict]:
    if family == "inequalities":
        if level in ("add-gt", "add-lt", "sub-gt"):
            a = rng.randint(1, 99)
            b = rng.randint(1, 199)
            if level == "add-gt":
                q = f"x加{a}大于{b}，x最小是多少？"
                ans = b - a + 1
            elif level == "add-lt":
                q = f"x加{a}小于{b}，x最大是多少？"
                ans = b - a - 1
            else:
                q = f"x减{a}大于{b}，x最小是多少？"
                ans = b + a + 1
        else:
            a = rng.randint(2, 9)
            b = rng.randint(1, 199)
            if level == "mul-gt":
                q = f"{a}x大于{b}，x最小是多少？"
                ans = b // a + 1
            else:
                q = f"{a}x小于{b}，x最大是多少？"
                ans = (b - 1) // a
        if ans < 1:
            return gen(family, level, rng)
        return q, str(ans), {"answer_int": ans}
    if family == "systems":
        x, y = rng.randint(0, 999), rng.randint(0, 999)
        s, d = x + y, x - y
        if level == "sum-diff":
            q = f"x加y等于{s}，x减y等于{d}，求x和y。"
        else:
            q = f"x减y等于{d}，x加y等于{s}，求x和y。"
        return q, f"x={x}和y={y}", {"x": x, "y": y}
    if family == "percent":
        if level == "percent-of":
            a = rng.choice([10, 20, 25, 40, 50, 100, 200, 250, 300, 400, 500, 600, 800, 1000])
            b = rng.randint(1, 999)
            value = a * b // 100
            if a * b % 100:
                return gen(family, level, rng)
            return f"{a}的百分之{b}是多少？", str(value), {"a": a, "b": b}
        a = rng.randint(1, 999)
        b = rng.choice([10, 20, 25, 40, 50, 100, 200, 250, 400, 500])
        if a * 100 % b:
            return gen(family, level, rng)
        return f"{a}是{b}的百分之多少？", str(a * 100 // b), {"a": a, "b": b}
    if family == "averages":
        count = {"avg-3": 3, "avg-4": 4, "avg-5": 5}[level]
        nums = [rng.randint(0, 99) for _ in range(count)]
        total = sum(nums)
        if total % count:
            nums[-1] += count - total % count
            total = sum(nums)
        body = "、".join(str(n) for n in nums)
        return f"{body}的平均数是多少？", str(total // count), {"nums": nums}
    if family == "volumes":
        if level == "cuboid-volume":
            a, b, c = rng.randint(2, 99), rng.randint(2, 99), rng.randint(2, 99)
            return f"长方体长{a}宽{b}高{c}，体积是多少？", str(a * b * c), {"nums": [a, b, c]}
        a = rng.randint(2, 99)
        return f"正方体边长{a}，体积是多少？", str(a ** 3), {"nums": [a]}
    if family == "sequences":
        d = rng.randint(1, 99)
        count = rng.randint(3, 6)
        if level == "seq-up":
            start = rng.randint(0, 999)
            terms = [start + i * d for i in range(count)]
            nxt = terms[-1] + d
        else:
            d = -d
            start = rng.randint(200, 2000)
            terms = [start + i * d for i in range(count)]
            nxt = terms[-1] + d
            if terms[-1] < 1 or nxt < 0:
                return gen(family, level, rng)
        body = "、".join(str(t) for t in terms)
        return f"{body}下一个数是多少？", str(nxt), {"terms": terms}
    if family == "conversions":
        a = rng.randint(1, 9999)
        table = {
            "week-day": ("周", "天", 7), "day-hour": ("天", "小时", 24),
            "hour-minute": ("小时", "分", 60), "minute-second": ("分", "秒", 60),
            "hour-second": ("小时", "秒", 3600), "day-second": ("天", "秒", 86400),
            "meter-centimeter": ("米", "厘米", 100), "meter-millimeter": ("米", "毫米", 1000),
            "centimeter-millimeter": ("厘米", "毫米", 10), "kilometer-meter": ("千米", "米", 1000),
            "kilogram-gram": ("千克", "克", 1000), "liter-milliliter": ("升", "毫升", 1000),
        }
        src, dst, factor = table[level]
        return f"{a}{src}有多少{dst}？", str(a * factor), {"a": a}
    if family == "square-root":
        x = rng.randint(1, 999)
        if level == "square":
            return f"x乘x等于{x * x}，求x。", f"x={x}", {"x": x}
        a = rng.randint(1, 999)
        return f"x乘x加{a}等于{x * x + a}，求x。", f"x={x}", {"x": x}
    if family == "gcd-lcm":
        a, b = rng.randint(2, 999), rng.randint(2, 999)
        if level == "gcd":
            return f"求{a}和{b}的最大公约数。", str(gcd(a, b)), {"a": a, "b": b}
        return f"求{a}和{b}的最小公倍数。", str(a * b // gcd(a, b)), {"a": a, "b": b}
    raise ValueError((family, level))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows-per-family", type=int, default=200_000)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--dev-rate", type=float, default=0.05)
    args = ap.parse_args()
    root = ROOT / "data/brute-force/v1"
    if not root.exists():
        raise FileNotFoundError("run prepare_brute_force.py first")
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    vocab |= set(EXT.read_text(encoding="utf-8"))
    rng = random.Random(args.seed)

    for family, levels in FAMILIES.items():
        out = root / family
        if out.exists():
            raise FileExistsError(f"preserving existing family: {out}")
        out.mkdir()
        for level in levels:
            missing = sorted({ch for ch in gen(family, level, rng)[0]
                              if "一" <= ch <= "鿿" and ch not in vocab})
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
        print(family, json.dumps({"rows": args.rows_per_family, "unique": len(seen)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
