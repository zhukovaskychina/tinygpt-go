#!/usr/bin/env python3
"""Build additional unique proof rows for the carry-limited math families.

Every generated question is disjoint from the frozen v1 corpus and from the
p0 train/dev questions, so each new row is exposed exactly once (within the
<=2 exposure budget).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_math_proof_v2 import (
    chain_add, chain_digit_mul, chain_mul, make_row, q_geometry,
    q_parallelogram, q_word_book, sha_file,
)


def load_questions(paths):
    out = set()
    for path in paths:
        for line in open(path, encoding="utf-8"):
            out.add(json.loads(line)["messages"][0]["content"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--existing", nargs="+", required=True)
    ap.add_argument("--geometry", type=int, default=40000)
    ap.add_argument("--parallelogram", type=int, default=40000)
    ap.add_argument("--mul-4x1", type=int, default=30000)
    ap.add_argument("--word-book", type=int, default=18000)
    ap.add_argument("--add-large", type=int, default=150000)
    ap.add_argument("--seed", type=int, default=20261209)
    args = ap.parse_args()

    if any(args.out.glob("*.jsonl")):
        raise FileExistsError(f"refusing to overwrite {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)

    existing = load_questions(args.existing)
    rng = random.Random(args.seed)
    generator_sha = sha_file(Path(__file__))

    specs = []

    def finite(name, candidates, target):
        avail = [p for p in candidates if name(p) not in existing]
        if len(avail) < target:
            raise SystemExit(f"{name.__name__}: only {len(avail)} unique pairs left, "
                             f"requested {target}")
        return sorted(rng.sample(avail, target))

    def sample(name, target, draw):
        pairs = set()
        while len(pairs) < target:
            a, b = draw(rng)
            if name == "geometry" and q_geometry(a, b) in existing:
                continue
            if name == "parallelogram" and q_parallelogram(a, b) in existing:
                continue
            pairs.add((a, b))
        return sorted(pairs)

    mul4x1 = finite(lambda p: f"请计算{p[0]}乘{p[1]}。",
                    [(a, d) for a in range(1000, 10000) for d in range(2, 10)],
                    args.mul_4x1)
    wordbook = finite(lambda p: q_word_book(*p),
                      [(a, b) for a in range(10, 1000) for b in range(2, 100)],
                      args.word_book)

    specs.append(("p0-math-geometry-large", "area-rectangle",
                  sample("geometry", args.geometry,
                         lambda r: (r.randint(1000, 9999), r.randint(1000, 9999)))))
    specs.append(("p0-math-parallelogram-large", "area-parallelogram",
                  sample("parallelogram", args.parallelogram,
                         lambda r: (r.randint(1000, 9999), r.randint(1000, 9999)))))
    specs.append(("p0-math-mul-4x1", "digit-carry", mul4x1))
    specs.append(("p0-math-word-book", "unit-price", wordbook))
    specs.append(("p0-math-add-large-v3", "column-add",
                  sample("add-large", args.add_large, lambda r: (
                      r.randint(1_000_000, 9_999_999), r.randint(1_000_000, 9_999_999))
                      if r.random() < 0.5 else (
                      r.randint(1_000_000, 9_999_999), r.randint(10_000, 999_999)))))

    proof_rows, direct_rows = [], []
    for category, derivation, pairs in specs:
        for i, pair in enumerate(pairs):
            a, b = pair
            if category == "p0-math-geometry-large":
                question, answer = q_geometry(a, b), str(a * b)
                chain = "长方形面积等于长乘宽；" + chain_mul(a, b)
            elif category == "p0-math-parallelogram-large":
                question, answer = q_parallelogram(a, b), str(a * b)
                chain = "平行四边形面积等于底乘高；" + chain_mul(a, b)
            elif category == "p0-math-word-book":
                question, answer = q_word_book(a, b), str(a * b)
                chain = "总价等于单价乘数量；" + chain_mul(a, b)
            elif category == "p0-math-mul-4x1":
                question, answer = f"请计算{a}乘{b}。", str(a * b)
                chain = chain_digit_mul(a, b)
            else:
                question, answer = f"请计算{a}加{b}。", str(a + b)
                chain = chain_add(a, b)
            proof_rows.append(make_row(category, question, f"推导：{chain}；答案：{answer}。",
                                       answer, derivation, i, "proof", True, generator_sha))
            direct_rows.append(make_row(category, question, f"推导：{chain}；答案：{answer}。",
                                        answer, derivation, i, "direct", True, generator_sha))

    files = {}
    for name, rows in (("proof.train.jsonl", proof_rows), ("direct.train.jsonl", direct_rows)):
        path = args.out / name
        with open(path, "x", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        files[name] = {"rows": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    manifest = {
        "schema": "math-proof-extra-v1", "seed": args.seed,
        "counts": {cat: len(pairs) for cat, _, pairs in specs},
        "files": files, "generator_sha256": generator_sha,
        "existing_inputs": args.existing,
        "deployment": False, "training_ready": True,
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": manifest["counts"], "files": files}, ensure_ascii=False))


if __name__ == "__main__":
    main()
