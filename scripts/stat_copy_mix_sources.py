#!/usr/bin/env python3
"""Character (token) statistics for copy sources and replay corpus.

Char-level tokenizer: message content length is a good proxy for supervised
token share. Prints rows/chars per category (or copy family) plus length
percentiles, so a token-balanced mix can be budgeted.
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def row_chars(row: dict) -> int:
    return sum(len(m.get("content", "")) for m in row.get("messages", []))


def key_of(row: dict, mode: str) -> str:
    if mode == "replay":
        return str(row.get("category") or "?")
    meta = row.get("metadata") or {}
    return str(meta.get("family") or row.get("category") or "?")


def main() -> None:
    for spec in sys.argv[1:]:
        path_s, mode = spec.split("=", 1)
        path = Path(path_s)
        per = defaultdict(lambda: [0, 0])
        lengths = []
        rows = chars = 0
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                row = json.loads(line)
                n = row_chars(row)
                k = key_of(row, mode)
                per[k][0] += 1
                per[k][1] += n
                rows += 1
                chars += n
                lengths.append(n)
        lengths.sort()

        def pct(p: float) -> int:
            return lengths[min(len(lengths) - 1, int(len(lengths) * p))]

        print(f"== {path} rows={rows} chars={chars} avg={chars / max(rows, 1):.0f}")
        print(f"   len p50={pct(0.5)} p90={pct(0.9)} p99={pct(0.99)} max={lengths[-1]}")
        for k, (n, c) in sorted(per.items(), key=lambda kv: -kv[1][1]):
            print(f"   {k}\trows={n}\tchars={c}\tshare={c / max(chars, 1):.3f}\tavg={c / max(n, 1):.0f}")


if __name__ == "__main__":
    main()
