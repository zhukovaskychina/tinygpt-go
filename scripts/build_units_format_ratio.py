#!/usr/bin/env python3
"""Build one source with a 1:1 trace/direct split for the 6-15 conversion rows."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_prototype import FACTS, UNITS, factor, row, verify
from build_units_trace_supervision import TRAIN_VALUES, trace_row, verify_trace

KINDS = {"apply", "fact", "apply-trace", "apply-direct"}


def direct_row(big: str, small: str, value: int, forward: bool) -> dict:
    f = factor(big, small)
    family = f"{UNITS[big][0]}:{big}-{small}"
    if forward:
        result = value * f
        user = f"{value}{big}等于多少{small}？"
        return row("apply-direct", "direct", family, user, f"答案：{result}{small}。",
                   result, big, small)
    source = value * f
    user = f"{source}{small}等于多少{big}？"
    return row("apply-direct", "direct", family, user, f"答案：{value}{big}。",
               value, small, big)


def build() -> tuple[list[dict], int]:
    trace = [trace_row(big, small, value, forward)
             for big, small in FACTS for value in TRAIN_VALUES for forward in (True, False)]
    direct = [direct_row(big, small, value, forward)
              for big, small in FACTS for value in TRAIN_VALUES for forward in (True, False)]
    mixed = [trace[i] if i % 2 == 0 else direct[i] for i in range(len(trace))]
    return mixed, sum(row["kind"] == "apply-trace" for row in mixed)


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
    ap.add_argument("--simple-facts", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    base = [json.loads(line) for line in args.simple_facts.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    if any(row.get("kind") not in KINDS for row in base):
        raise SystemExit("unexpected kind in simple-facts source")
    mixed, trace_count = build()
    trace_rows = [row for row in mixed if row["kind"] == "apply-trace"]
    direct_rows = [row for row in mixed if row["kind"] == "apply-direct"]
    verify_trace(trace_rows)
    verify(direct_rows)
    rows = base + mixed
    args.out.parent.mkdir(parents=True, exist_ok=True)
    output_sha = write(args.out, rows)
    manifest = {
        "source": str(args.simple_facts), "source_sha256": hashlib.sha256(
            args.simple_facts.read_bytes()).hexdigest(),
        "rows": len(rows), "apply_rows": sum(r["kind"] == "apply" for r in rows),
        "fact_rows": sum(r["kind"] == "fact" for r in rows),
        "trace_rows": len(trace_rows), "direct_rows": len(direct_rows),
        "output_sha256": output_sha,
        "ratio": "1:1 trace:direct for 6-15",
    }
    args.out.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
