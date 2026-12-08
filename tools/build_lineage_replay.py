#!/usr/bin/env python3
"""Build a replay pool from Stage P's full training lineage.

Earlier attempts replayed the raw p0 pool (mix.jsonl), whose unseen rows have
high loss and drift the model, or only the last two stage mixes, which dropped
the math/proof corpora from E/F/G/H. This builder samples every corpus the v12
weight was actually trained on, weighted by its original exposure
(steps x batch), and audits per-ability character coverage before writing:

  add-large-mix -> stageE -> stageF -> stageG -> stageH -> stageM -> stageP

Floors (>=1M characters each) are enforced for math, reasoning, chat,
chat_mt, essay, tools, cot and planning; a short category fails the build
instead of silently training a partial fix.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

# (path, steps x batch in the original lineage)
SOURCES = [
    ("data/add-large-mix.jsonl", 1200 * 128),
    ("data/stageE.train.jsonl", 3620 * 128),
    ("data/stageF.train.jsonl", 3800 * 128),
    ("data/stageG.train.jsonl", 3600 * 128),
    ("data/stageH.train.jsonl", 2100 * 128),
    ("data/stageM.train.jsonl", 1200 * 128),
    ("data/stageP.train.jsonl", 600 * 128),
]

ABILITY_MAP = {
    "math": lambda c: c.startswith(("math", "p0-math", "proof")),
    "reasoning": lambda c: c.startswith("reasoning"),
    "cot": lambda c: c.startswith("cot"),
    "essay": lambda c: c.startswith("essay"),
    "tools": lambda c: c.startswith(("tools", "p0-tools", "p0-format")),
    "chat_mt": lambda c: c == "chat.mt",
    "chat": lambda c: c.startswith(("chat.p", "dialogue")),
    "planning": lambda c: c.startswith("p0-planning"),
}
FLOOR_CHARS = 1_000_000


def row_chars(row: dict) -> int:
    return sum(len(m.get("content", "")) for m in row.get("messages", []))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--total-chars", type=int, default=50_000_000)
    ap.add_argument("--seed", type=int, default=20261301)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    total_weight = sum(w for _, w in SOURCES)
    records = []
    for path, weight in SOURCES:
        # pass 1: count characters
        chars = 0
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    chars += row_chars(json.loads(line))
        target = round(args.total_chars * weight / total_weight)
        accept = min(1.0, target / max(chars, 1))
        records.append({"path": path, "weight": weight, "source_chars": chars,
                        "target_chars": target, "accept": accept})
        print(f"{path}: chars={chars} target={target} accept={accept:.4f}")

    # pass 2: sample rows
    per_category = defaultdict(int)
    per_source = []
    out_rows = 0
    with open(args.out, "w", encoding="utf-8", newline="\n") as out:
        for rec in records:
            kept = kept_chars = 0
            with open(rec["path"], encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    if rng.random() <= rec["accept"]:
                        row = json.loads(line)
                        n = row_chars(row)
                        out.write(line if line.endswith("\n") else line + "\n")
                        kept += 1
                        kept_chars += n
                        out_rows += 1
                        per_category[str(row.get("category") or "?")] += n
            per_source.append({"path": rec["path"], "rows": kept, "chars": kept_chars})
            print(f"{rec['path']}: kept rows={kept} chars={kept_chars}")

    ability_chars = {}
    for name, pred in ABILITY_MAP.items():
        ability_chars[name] = sum(c for cat, c in per_category.items() if pred(cat))
    short = {k: v for k, v in ability_chars.items() if v < FLOOR_CHARS}
    if short:
        raise SystemExit(f"ability coverage floors not met: {short}")

    def sha256(path: str) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()

    manifest = {
        "description": "full-lineage replay pool for the copy stage",
        "total_chars_target": args.total_chars,
        "rows": out_rows,
        "sources": per_source,
        "ability_chars": ability_chars,
        "floor_chars": FLOOR_CHARS,
        "out": {"path": args.out, "sha256": sha256(args.out)},
        "seed": args.seed,
    }
    Path(args.manifest).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
    print(json.dumps({"rows": out_rows, "ability_chars": ability_chars}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
