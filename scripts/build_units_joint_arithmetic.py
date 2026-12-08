#!/usr/bin/env python3
"""Build unit-context arithmetic: 'N big = N groups of factor small'."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_prototype import FACTS, UNITS, factor

VALUES = (16, 17, 18, 19, 20, 21)


def make_row(big: str, small: str, value: int, forward: bool) -> dict:
    f = factor(big, small)
    family = f"{UNITS[big][0]}:{big}-{small}"
    if forward:
        user = f"{value}{big}是多少个{f}{small}？"
        answer = f"{value}个"
    else:
        user = f"{value}个{f}{small}合多少{big}？"
        answer = f"{value}{big}"
    return {
        "id": f"joint-{big}-{small}-{value}-{'fwd' if forward else 'inv'}",
        "kind": "joint-arithmetic", "format": "direct", "family": family,
        "messages": [{"role": "user", "content": user},
                     {"role": "assistant", "content": f"答案：{answer}。"}],
    }


def build() -> list[dict]:
    rows = []
    for big, small in FACTS:
        for value in VALUES:
            rows.append(make_row(big, small, value, value % 2 == 0))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--checkpoint", type=Path, default=Path("out/elementary-20m/run1-full.json"))
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    rows = build()
    vocab = set(json.loads(args.checkpoint.read_text(encoding="utf-8"))["vocabulary"])
    for row in rows:
        missing = {ch for m in row["messages"] for ch in m["content"] if ch not in vocab}
        if missing:
            raise SystemExit(f"OOV in {row['id']}: {''.join(sorted(missing))}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with args.out.open("wb") as handle:
        for row in rows:
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            handle.write(raw)
            digest.update(raw)
    manifest = {"rows": len(rows), "values": list(VALUES), "pairs": len(FACTS),
                "sha256": digest.hexdigest()}
    args.out.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
