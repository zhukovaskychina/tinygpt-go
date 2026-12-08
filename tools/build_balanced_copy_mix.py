#!/usr/bin/env python3
"""Build the token-balanced formal copy-stage mix (v2 recipe).

Lessons from the 2026-12-07 copy-v1 run: replay was configured by rows, so
long rows diluted it to ~21% of supervised characters and math/tools collapsed.
This mix is budgeted by characters (the char-level tokenizer makes characters a
direct token proxy):

- replay: one pass over the frozen p0 mix corpus (all rows, every category);
- copy: per-source/per-family row quotas tuned so copy lands at 25-30% of
  supervised characters, with every six-ability replay category above 1M
  characters.

The output manifest freezes source SHA256s, quotas, character shares and the
per-ability replay floor audit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

# (label, source key, family, rows)
COPY_QUOTAS = [
    ("select-copy", "select-copy-v1", "select", 6000),
    ("select-v1", "copy-v1", "select", 5000),
    ("retry-v1", "copy-v1", "retry", 5500),
    ("format-template-v1", "copy-v1", "format_template", 1500),
    ("format-json-v1", "copy-v1", "format_json", 1500),
    ("format-kv-v1", "copy-v1", "format_kv", 1500),
    ("extract-code-v1", "copy-v1", "extract_code", 750),
    ("extract-kv-v1", "copy-v1", "extract_kv", 750),
]

ABILITY_MAP = {
    "math": lambda c: c.startswith("math"),
    "reasoning": lambda c: c.startswith("reasoning"),
    "essay": lambda c: c.startswith("essay"),
    "tools": lambda c: c.startswith("tools"),
    "cot": lambda c: c.startswith("cot"),
    "chat_mt": lambda c: c == "chat.mt",
    "chat": lambda c: c.startswith("chat.p") or c.startswith("dialogue"),
}
ABILITY_FLOOR_CHARS = 1_000_000


def row_chars(row: dict) -> int:
    return sum(len(m.get("content", "")) for m in row.get("messages", []))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_rows(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", required=True)
    ap.add_argument("--select-copy", required=True)
    ap.add_argument("--copy-v1", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--seed", type=int, default=20261230)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    sources = {
        "select-copy-v1": Path(args.select_copy),
        "copy-v1": Path(args.copy_v1),
    }
    replay_path = Path(args.replay)

    replay_rows = read_rows(replay_path)
    for row in replay_rows:
        if row.get("deployment") is not False:
            raise SystemExit(f"replay row not deployment=false: {row.get('id')}")
    replay_chars = sum(row_chars(r) for r in replay_rows)

    # Per-ability replay audit: every category that backs an evaluated ability
    # must be represented well enough that a copy share of 25-30% cannot
    # squeeze it toward zero.
    ability_chars = defaultdict(int)
    for row in replay_rows:
        cat = str(row.get("category") or "")
        for name, pred in ABILITY_MAP.items():
            if pred(cat):
                ability_chars[name] += row_chars(row)
    short = {k: v for k, v in ability_chars.items() if v < ABILITY_FLOOR_CHARS}
    if short:
        raise SystemExit(f"replay ability floors not met: {short}")

    copy_rows = []
    quota_log = []
    for label, src, family, quota in COPY_QUOTAS:
        pool = [r for r in read_rows(sources[src]) if (r.get("metadata") or {}).get("family") == family]
        if len(pool) < quota:
            raise SystemExit(f"not enough rows for {label}: {len(pool)} < {quota}")
        for row in pool:
            if row.get("deployment") is not False:
                raise SystemExit(f"copy row not deployment=false: {row.get('id')}")
        chosen = rng.sample(pool, quota)
        copy_rows.extend(chosen)
        quota_log.append({"label": label, "source": src, "family": family,
                          "rows": quota, "pool_rows": len(pool),
                          "chars": sum(row_chars(r) for r in chosen)})

    copy_chars = sum(row_chars(r) for r in copy_rows)
    total_chars = replay_chars + copy_chars
    share = copy_chars / total_chars
    if not 0.25 <= share <= 0.30:
        raise SystemExit(f"copy char share {share:.3f} outside [0.25, 0.30]")

    mixed = replay_rows + copy_rows
    rng.shuffle(mixed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for row in mixed:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    manifest = {
        "description": "token-balanced formal copy stage mix",
        "recipe": {
            "copy_char_share": round(share, 4),
            "replay_rows": len(replay_rows),
            "replay_chars": replay_chars,
            "copy_rows": len(copy_rows),
            "copy_chars": copy_chars,
            "total_rows": len(mixed),
            "total_chars": total_chars,
            "ability_floor_chars": ABILITY_FLOOR_CHARS,
        },
        "replay_ability_chars": dict(sorted(ability_chars.items())),
        "copy_quotas": quota_log,
        "sources": {
            "replay": {"path": str(replay_path), "sha256": sha256(replay_path)},
            "select-copy-v1": {"path": str(sources["select-copy-v1"]), "sha256": sha256(sources["select-copy-v1"])},
            "copy-v1": {"path": str(sources["copy-v1"]), "sha256": sha256(sources["copy-v1"])},
        },
        "out": {"path": str(out), "sha256": sha256(out)},
        "seed": args.seed,
    }
    Path(args.manifest).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
    print(json.dumps({"rows": len(mixed), "copy_rows": len(copy_rows),
                      "copy_char_share": round(share, 4),
                      "replay_ability_chars": dict(sorted(ability_chars.items()))},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
