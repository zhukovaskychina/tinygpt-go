#!/usr/bin/env python3
"""Remove leading capability tags from replay user messages."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

TAG = re.compile(r"^【[^】]{1,10}】")


def strip_user_tags(row: dict) -> dict:
    out = dict(row)
    messages = []
    for message in row["messages"]:
        copy = dict(message)
        if copy.get("role") == "user":
            copy["content"] = TAG.sub("", copy["content"], count=1)
        messages.append(copy)
    out["messages"] = messages
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    rows = [json.loads(line) for line in args.src.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    untagged = [strip_user_tags(row) for row in rows]
    for row in untagged:
        for message in row["messages"]:
            if message.get("role") == "user" and TAG.match(message.get("content", "")):
                raise SystemExit(f"leading user tag remains in {row.get('id')}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with args.out.open("wb") as handle:
        for row in untagged:
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            handle.write(raw)
            digest.update(raw)
    manifest = {
        "source": str(args.src),
        "source_sha256": hashlib.sha256(args.src.read_bytes()).hexdigest(),
        "rows": len(untagged),
        "per_capability": dict(sorted(Counter(r.get("capability") for r in untagged).items())),
        "output_sha256": digest.hexdigest(),
        "tags_removed": "leading user capability tags only",
    }
    args.out.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
