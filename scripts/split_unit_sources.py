#!/usr/bin/env python3
"""Split a unit course into simple-apply and mixed sources without changing rows."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def split_rows(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    simple = [row for row in rows if row.get("kind") == "apply"]
    mixed = [row for row in rows if row.get("kind") == "mixed"]
    if len(simple) + len(mixed) != len(rows):
        raise ValueError("unit course contains an unknown kind")
    return simple, mixed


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
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    rows = [json.loads(line) for line in args.src.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    simple, mixed = split_rows(rows)
    args.out.mkdir(parents=True)
    simple_sha = write(args.out / "simple.jsonl", simple)
    mixed_sha = write(args.out / "mixed.jsonl", mixed)
    manifest = {
        "source": str(args.src),
        "source_sha256": sha(args.src),
        "rows": len(rows),
        "simple": {"path": "simple.jsonl", "rows": len(simple), "sha256": simple_sha},
        "mixed": {"path": "mixed.jsonl", "rows": len(mixed), "sha256": mixed_sha},
        "note": "same rows as source; only the source split changes sampling quota",
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
