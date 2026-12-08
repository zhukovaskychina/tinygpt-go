#!/usr/bin/env python3
"""Expand 5-8 digit addition proof rows (the 4x4 area bottleneck)."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

from build_math_proof_v2 import chain_add, make_row, sha_file


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data/math-proof-v2/add-large-v2"))
    ap.add_argument("--rows", type=int, default=200000)
    ap.add_argument("--seed", type=int, default=20261208)
    ap.add_argument("--existing", nargs="*", default=[])
    args = ap.parse_args()

    if any(args.out.glob("*.jsonl")):
        raise FileExistsError(f"refusing to overwrite {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)
    existing = set()
    for path in args.existing:
        for line in open(path, encoding="utf-8"):
            existing.add(json.loads(line)["messages"][0]["content"])

    rng = random.Random(args.seed)
    pairs = set()
    while len(pairs) < args.rows:
        mode = rng.random()
        if mode < 0.35:
            a, b = rng.randint(1_000_000, 9_999_999), rng.randint(1_000_000, 9_999_999)
        elif mode < 0.70:
            a, b = rng.randint(1_000_000, 9_999_999), rng.randint(10_000, 999_999)
        elif mode < 0.90:
            a, b = rng.randint(10_000, 999_999), rng.randint(1_000, 99_999)
        else:
            a, b = rng.randint(1_000, 99_999), rng.randint(100, 9_999)
        q = f"请计算{a}加{b}。"
        if q not in existing:
            pairs.add((a, b))
    pairs = sorted(pairs)
    generator_sha = sha_file(Path(__file__))
    proof, direct = [], []
    for i, (a, b) in enumerate(pairs):
        q = f"请计算{a}加{b}。"
        ans = str(a + b)
        chain = f"推导：{chain_add(a, b)}；答案：{ans}。"
        proof.append(make_row("p0-math-add-large-v2", q, chain, ans, "column-add", i,
                              "proof", True, generator_sha))
        direct.append(make_row("p0-math-add-large-v2", q, chain, ans, "column-add", i,
                               "direct", True, generator_sha))

    files = {}
    for name, rows in (("proof.train.jsonl", proof), ("direct.train.jsonl", direct)):
        path = args.out / name
        with open(path, "x", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        files[name] = {"rows": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    manifest = {"schema": "add-large-v2", "seed": args.seed, "rows": len(pairs),
                "files": files, "generator_sha256": generator_sha,
                "deployment": False, "training_ready": True}
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    print(json.dumps(manifest["files"], ensure_ascii=False))


if __name__ == "__main__":
    main()
