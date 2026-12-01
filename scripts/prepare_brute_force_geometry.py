#!/usr/bin/env python3
"""Generate a large integer-answer geometry corpus inside the 649-char vocabulary.

Blocked by the character inventory: 勾/股/斜/四/径 and the decimal point are not
in the checkpoint vocabulary, so 勾股定理, 斜边, 平行四边形, 半径 and 3.14 cannot
be encoded. Templates below paraphrase those concepts using in-vocabulary words
and only emit integer answers. Every template is checked against the vocabulary
before any row is written.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"

PRIMITIVES = [(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25),
              (20, 21, 29), (9, 40, 41), (12, 35, 37), (11, 60, 61)]
LEVELS = ["rect-area", "rect-perimeter", "square-area", "square-perimeter",
          "triangle-area", "triangle-angle", "right-triangle-hypotenuse",
          "right-triangle-leg", "circle-circumference", "circle-area"]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def question_hash(question: str) -> int:
    return int.from_bytes(hashlib.sha256(question.encode()).digest()[:8], "big")


def gen(level: str, rng: random.Random) -> tuple[str, str, dict]:
    if level == "rect-area":
        a, b = rng.randint(2, 999), rng.randint(2, 999)
        t = rng.choice(["长方形长{a}宽{b}，面积是多少？", "一个长方形长{a}宽{b}，它的面积是多少？"])
        return t.format(a=a, b=b), str(a * b), {"num_a": a, "num_b": b}
    if level == "rect-perimeter":
        a, b = rng.randint(2, 999), rng.randint(2, 999)
        t = rng.choice(["长方形长{a}宽{b}，周长是多少？", "一个长方形长{a}宽{b}，它的周长是多少？"])
        return t.format(a=a, b=b), str(2 * (a + b)), {"num_a": a, "num_b": b}
    if level == "square-area":
        a = rng.randint(2, 999)
        t = rng.choice(["正方形边长{a}，面积是多少？", "一个正方形边长{a}，它的面积是多少？"])
        return t.format(a=a), str(a * a), {"num_a": a}
    if level == "square-perimeter":
        a = rng.randint(2, 999)
        t = rng.choice(["正方形边长{a}，周长是多少？", "一个正方形边长{a}，它的周长是多少？"])
        return t.format(a=a), str(4 * a), {"num_a": a}
    if level == "triangle-area":
        a = rng.randint(2, 999)
        b = rng.randint(2, 999)
        if (a * b) % 2:
            b += 1
        t = rng.choice(["三角形底{a}高{b}，面积是多少？", "一个三角形底{a}高{b}，它的面积是多少？"])
        return t.format(a=a, b=b), str(a * b // 2), {"num_a": a, "num_b": b}
    if level == "triangle-angle":
        a = rng.randint(1, 170)
        b = rng.randint(1, 178 - a - 1)
        t = rng.choice(["三角形两个角是{a}度和{b}度，第三个角是多少度？",
                        "一个三角形两个角是{a}度和{b}度，第三个角是多少度？"])
        return t.format(a=a, b=b), str(180 - a - b), {"num_a": a, "num_b": b}
    if level == "right-triangle-hypotenuse":
        a0, b0, c0 = rng.choice(PRIMITIVES)
        k = rng.randint(1, 5)
        a, b, c = a0 * k, b0 * k, c0 * k
        t = rng.choice(["直角三角形两条直角边是{a}和{b}，第三条边是多少？",
                        "一个直角三角形两条直角边是{a}和{b}，第三条边是多少？"])
        return t.format(a=a, b=b), str(c), {"num_a": a, "num_b": b, "num_c": c}
    if level == "right-triangle-leg":
        a0, b0, c0 = rng.choice(PRIMITIVES)
        k = rng.randint(1, 5)
        a, b, c = a0 * k, b0 * k, c0 * k
        t = rng.choice(["直角三角形第三条边是{c}，一条直角边是{a}，另一条直角边是多少？",
                        "一个直角三角形第三条边是{c}，一条直角边是{a}，另一条直角边是多少？"])
        return t.format(a=a, c=c), str(b), {"num_a": a, "num_c": c}
    if level in ("circle-circumference", "circle-area"):
        r = rng.randint(1, 99)
        if level == "circle-circumference":
            t = rng.choice(["圆周率是3，圆的中心到边是{r}，周长是多少？",
                            "一个圆的中心到边是{r}，圆周率是3，它的周长是多少？"])
            return t.format(r=r), str(6 * r), {"num_a": r}
        t = rng.choice(["圆周率是3，圆的中心到边是{r}，面积是多少？",
                        "一个圆的中心到边是{r}，圆周率是3，它的面积是多少？"])
        return t.format(r=r), str(3 * r * r), {"num_a": r}
    raise ValueError(level)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/brute-force/v1/geometry")
    ap.add_argument("--rows", type=int, default=400_000)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--dev-rate", type=float, default=0.05)
    args = ap.parse_args()
    out = ROOT / args.out
    if out.exists():
        raise FileExistsError(f"preserving existing package: {out}")
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    rng = random.Random(args.seed)

    # Refuse any template whose characters the model cannot read.
    samples = {level: gen(level, rng)[0] for level in LEVELS}
    for level, text in samples.items():
        missing = sorted({ch for ch in text if "一" <= ch <= "鿿" and ch not in vocab})
        if missing:
            raise ValueError(f"{level} template uses out-of-vocabulary characters: {missing}")

    out.mkdir(parents=True)
    handles = {(split): (out / f"{split}.direct.jsonl").open("w", encoding="utf-8") for split in ("train", "dev")}
    counts = {level: {"train": 0, "dev": 0} for level in LEVELS}
    seen: set[int] = set()
    for i in range(args.rows):
        level = LEVELS[i % len(LEVELS)]
        question, answer, extra = gen(level, rng)
        h = question_hash(question)
        split = "dev" if h % round(1 / args.dev_rate) == 0 else "train"
        seen.add(h)
        row = {
            "id": f"geometry-{h:016x}", "task": f"geometry-{level}", "category": f"geometry-{level}",
            "difficulty": level, "question": question, "answer": answer,
            "group": f"geometry-{h:016x}", "scene_group": f"geometry-{h:016x}",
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
    manifest = {
        "schema": "brute-force-geometry-v1",
        "status": "frozen-before-training",
        "seed": args.seed, "dev_rate": args.dev_rate, "levels": LEVELS,
        "rows": args.rows, "unique_questions": len(seen), "counts": counts, "files": files,
        "vocabulary_policy": "every template is checked against the 649-char checkpoint vocabulary; blocked concepts are paraphrased",
        "blocked": {"concepts": ["勾股定理", "斜边", "平行四边形", "半径", "3.14"],
                    "reason": "勾/股/斜/四/径 and '.' are absent from the checkpoint vocabulary"},
        "approximation": "circle tasks state 圆周率是3 and use integer answers",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": args.rows, "unique_questions": len(seen), "files": files}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
