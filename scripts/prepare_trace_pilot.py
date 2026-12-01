#!/usr/bin/env python3
"""Build the direct-vs-trace pilot: identical rows, different assistant targets."""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRECT = ROOT / "data/brute-force/v1"
TRACE = ROOT / "data/brute-force-traces/v1"
OUT = ROOT / "data/reasoning-diagnostics/brute-force-trace-pilot-v1"
SEED = 20261201
FAMILIES = {"arithmetic": 50_000, "fractions": 25_000, "equations": 25_000}
DEV_PER_FAMILY = 2_000


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


MOD = {"arithmetic": 15, "fractions": 11, "equations": 15}


def sample_pairs(family: str, name: str, count: int, mod: int):
    direct_path = DIRECT / family / f"{name}.direct.jsonl"
    trace_path = TRACE / family / f"{name}.trace.jsonl"
    selected = []
    with direct_path.open(encoding="utf-8-sig") as df, trace_path.open(encoding="utf-8-sig") as tf:
        for d_line, t_line in zip(df, tf):
            d, t = json.loads(d_line), json.loads(t_line)
            if d["id"] != t["id"]:
                raise ValueError(f"id order mismatch in {family}/{name}")
            digest = int(hashlib.sha256(d["id"].encode()).hexdigest()[:8], 16)
            if digest % mod == 0:
                selected.append((d, t))
                if len(selected) >= count:
                    break
    if len(selected) < count:
        raise ValueError(f"not enough rows for {family}/{name}: {len(selected)} < {count}")
    return selected


def write_rows(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    OUT.mkdir(parents=True)
    hashes = {}
    for split, counts, seed in (("train", FAMILIES, SEED), ("dev", {f: DEV_PER_FAMILY for f in FAMILIES}, SEED + 1)):
        direct_rows, trace_rows = [], []
        for family, count in counts.items():
            pairs = sample_pairs(family, split, count, MOD[family] if split == "train" else 5)
            for d, t in pairs:
                direct_rows.append(d)
                trace_rows.append(t)
        random.Random(seed).shuffle(direct_rows)
        random.Random(seed).shuffle(trace_rows)
        # direct and trace must stay the same row set; re-pair by id
        by_id = {r["id"]: r for r in trace_rows}
        trace_rows = [by_id[r["id"]] for r in direct_rows]
        (OUT / "direct").mkdir(parents=True, exist_ok=True)
        (OUT / "trace").mkdir(parents=True, exist_ok=True)
        hashes[f"direct/{split}.jsonl"] = write_rows(OUT / "direct" / f"{split}.jsonl", direct_rows)
        hashes[f"trace/{split}.jsonl"] = write_rows(OUT / "trace" / f"{split}.jsonl", trace_rows)
        print(split, len(direct_rows), "rows; ids aligned:", [r["id"] for r in direct_rows] == [r["id"] for r in trace_rows])
    manifest = {
        "schema": "brute-force-trace-pilot-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "families": FAMILIES,
        "dev_per_family": DEV_PER_FAMILY,
        "file_hashes": hashes,
        "note": "direct and trace rows share ids/questions/answers; only the assistant target differs",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(hashes, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
