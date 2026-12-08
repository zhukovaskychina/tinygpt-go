#!/usr/bin/env python3
"""Map price/distance pair_id to the trainer's counterfactual_group field."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def group_rows(rows: list[dict]) -> list[dict]:
    out = []
    for row in rows:
        copy = dict(row)
        pair = copy.get("pair_id")
        if pair:
            copy["counterfactual_group"] = pair
        out.append(copy)
    return out


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    src, out = Path(args.src), Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    raw = src.read_bytes()
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    grouped = group_rows(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with out.open("wb") as fh:
        for row in grouped:
            line = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(line)
            digest.update(line)
    pairs = Counter(r["counterfactual_group"] for r in grouped if r.get("counterfactual_group"))
    manifest = {
        "schema": "pair-grouped-v1",
        "source": str(src),
        "source_sha256": sha(raw),
        "rows": len(grouped),
        "pair_groups": dict(sorted(pairs.items())),
        "grouped_rows": sum(pairs.values()),
        "output_sha256": digest.hexdigest(),
    }
    sidecar = out.with_suffix(".manifest.json")
    sidecar.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
