#!/usr/bin/env python3
"""Merge simple-apply rows with unit facts as one basic-supervision source."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

FACT = re.compile(r"^(\d+)(.+?)=(\d+)(.+?)。$")


def normalize_fact(row: dict) -> dict:
    match = FACT.match(row["messages"][1]["content"].strip())
    if not match:
        raise ValueError(f"unrecognized fact answer: {row['messages'][1]['content']!r}")
    left, _, right, to_unit = match.groups()
    out = dict(row)
    out["format"] = "direct"
    out["messages"] = [dict(row["messages"][0]),
                       {"role": "assistant", "content": f"答案：{right}{to_unit}。"}]
    return out


def merge(rows: list[dict], facts: list[dict], normalize_facts: bool = False,
          both_fact_formats: bool = False) -> list[dict]:
    bad = [row.get("kind") for row in rows if row.get("kind") != "apply"]
    bad += [row.get("kind") for row in facts if row.get("kind") != "fact"]
    if bad:
        raise ValueError(f"unexpected kinds: {sorted(set(bad))}")
    if normalize_facts:
        facts = [normalize_fact(row) for row in facts]
    if both_fact_formats:
        facts = facts + [normalize_fact(row) for row in facts]
    return rows + facts


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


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
    ap.add_argument("--simple", type=Path, required=True)
    ap.add_argument("--facts", type=Path, required=True)
    ap.add_argument("--normalize-facts", action="store_true")
    ap.add_argument("--both-fact-formats", action="store_true")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    rows = [json.loads(line) for line in args.simple.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    facts = [json.loads(line) for line in args.facts.read_text(encoding="utf-8").splitlines()
             if line.strip()]
    merged = merge(rows, facts, args.normalize_facts, args.both_fact_formats)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    output_sha = write(args.out, merged)
    manifest = {
        "simple": str(args.simple), "simple_sha256": sha(args.simple),
        "facts": str(args.facts), "facts_sha256": sha(args.facts),
        "rows": len(merged), "simple_rows": len(rows), "fact_rows": len(facts),
        "output_sha256": output_sha,
    }
    args.out.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
