#!/usr/bin/env python3
"""Build pure numeric multiply/divide supervision for 2..25."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

MULTIPLIERS = (10, 100, 1000)
VALUES = tuple(range(2, 26))


def make_row(value: int, multiplier: int, forward: bool) -> dict:
    if forward:
        result = value * multiplier
        user = f"{value}×{multiplier}等于多少？"
        answer = result
    else:
        result = value * multiplier
        user = f"{result}÷{multiplier}等于多少？"
        answer = value
    return {
        "id": f"numeric-{value}-{multiplier}-{'mul' if forward else 'div'}",
        "kind": "numeric", "format": "direct",
        "messages": [{"role": "user", "content": user},
                     {"role": "assistant", "content": f"答案：{answer}。"}],
    }


def build() -> list[dict]:
    return [make_row(value, multiplier, forward)
            for multiplier in MULTIPLIERS for value in VALUES for forward in (True, False)]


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
    manifest = {"rows": len(rows), "values": [min(VALUES), max(VALUES)],
                "multipliers": list(MULTIPLIERS), "sha256": digest.hexdigest()}
    args.out.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
