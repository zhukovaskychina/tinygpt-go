#!/usr/bin/env python3
"""Fine-grained decomposition for 16-25 calculation supervision."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_prototype import FACTS, UNITS, factor, row
from build_units_format_ratio import direct_row

VALUES = tuple(range(16, 26))
SPLIT = 12


def fine_trace_row(big: str, small: str, value: int, forward: bool) -> dict:
    f = factor(big, small)
    family = f"{UNITS[big][0]}:{big}-{small}"
    tens, ones = (value // 10) * 10, value % 10
    if forward:
        result = value * f
        user = f"{value}{big}等于多少{small}？"
        assistant = (
            f"推导：1{big}={f}{small}；{value}={tens}+{ones}；"
            f"{tens}×{f}={tens*f}{small}；{ones}×{f}={ones*f}{small}；"
            f"{tens*f}+{ones*f}={result}{small}；答案：{result}{small}。"
        )
        return row("apply-trace", "trace", family, user, assistant, result, big, small)
    source = value * f
    user = f"{source}{small}等于多少{big}？"
    assistant = (
        f"推导：1{big}={f}{small}；{source}={tens*f}+{ones*f}；"
        f"{tens*f}÷{f}={tens}；{ones*f}÷{f}={ones}；"
        f"{tens}+{ones}={value}；答案：{value}{big}。"
    )
    return row("apply-trace", "trace", family, user, assistant, value, small, big)


def build() -> tuple[list[dict], list[dict]]:
    train = [fine_trace_row(big, small, value, forward)
             for big, small in FACTS[:SPLIT] for value in VALUES for forward in (True, False)]
    holdout = [direct_row(big, small, value, forward)
               for big, small in FACTS[SPLIT:] for value in VALUES for forward in (True, False)]
    return train, holdout


def write(path: Path, rows: list[dict]) -> str:
    digest = hashlib.sha256()
    with path.open("wb") as handle:
        for row in rows:
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            handle.write(raw)
            digest.update(raw)
    return digest.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--checkpoint", type=Path, default=Path("out/elementary-20m/run1-full.json"))
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    train, holdout = build()
    vocab = set(json.loads(args.checkpoint.read_text(encoding="utf-8"))["vocabulary"])
    for row in train + holdout:
        missing = {ch for m in row["messages"] for ch in m["content"] if ch not in vocab}
        if missing:
            raise SystemExit(f"OOV in {row['id']}: {''.join(sorted(missing))}")
    args.out.mkdir(parents=True)
    hashes = {"train.jsonl": write(args.out / "train.jsonl", train),
              "holdout.jsonl": write(args.out / "holdout.jsonl", holdout)}
    manifest = {"train_pairs": [f"{a}-{b}" for a, b in FACTS[:SPLIT]],
                "holdout_pairs": [f"{a}-{b}" for a, b in FACTS[SPLIT:]],
                "values": list(VALUES), "train_rows": len(train),
                "holdout_rows": len(holdout), "file_hashes": hashes}
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
