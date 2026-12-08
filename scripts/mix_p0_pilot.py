#!/usr/bin/env python3
"""Mix the P0 aligned corpus with replay pools for a single-weights pilot.

Each pool becomes one `category`, so tools/torch_train.py --sampler category
draws pools with fixed weights instead of by row count. Conflicting legacy
wire formats (tools.old / math.old / reasoning.old) are excluded on purpose and
recorded in the manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

P0_WEIGHTS = {"math.p0": 0.21, "reasoning.p0": 0.14, "tools.p0": 0.09}
P1_WEIGHTS = {"cot.p1": 0.08, "essay.p1": 0.07, "chat.p1": 0.11}
REPLAY_POOLS = {
    "dialogue.old": ("dialogue.old.jsonl", 0.03, 4000),
    "dialogue.new": ("dialogue.new.jsonl", 0.03, 4000),
    "essay.old": ("essay.old.jsonl", 0.03, 4000),
    "cot.old": ("cot.old.jsonl", 0.05, 20000),
    "knowledge.new": ("knowledge.new.jsonl", 0.08, 20000),
    "poetry.new": ("poetry.new.jsonl", 0.04, 13000),
    "reading.new": ("reading.new.jsonl", 0.02, 2000),
    "user_state.new": ("user_state.new.jsonl", 0.02, 10000),
}
EXCLUDED = {
    "tools.old": "raw-JSON call / JSON result format conflicts with the P0 and eval wire format",
    "math.old": "symbol-operator bare-answer format conflicts with the Chinese-operator 答案： format",
    "reasoning.old": "transitive-only bare yes/no format conflicts with the place/three-state eval format",
    "math.new": "superseded by the P0 math pool for this pilot",
    "reasoning.new": "transitive-only pool superseded by the P0 reasoning pool",
    "tools.new": "legacy user-schema tool format superseded by the P0 tools pool",
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def reservoir(path: Path, cap: int, rng: random.Random) -> tuple[list[dict], int]:
    rows, seen = [], 0
    for line in path.open(encoding="utf-8"):
        if not line.strip():
            continue
        seen += 1
        if len(rows) < cap:
            rows.append(json.loads(line))
        else:
            j = rng.randrange(seen)
            if j < cap:
                rows[j] = json.loads(line)
    return rows, seen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--p0", required=True)
    ap.add_argument("--p1", required=True)
    ap.add_argument("--chat-train", default="",
                    help="optional chat.train.jsonl override (e.g. the v2 chat pool)")
    ap.add_argument("--essay-train", default="",
                    help="optional essay.train.jsonl override (e.g. the v4 essay pool)")
    ap.add_argument("--chat-mt-train", default="",
                    help="optional multi-turn chat pool (LCCC-derived, category chat.mt)")
    ap.add_argument("--chat-mt-weight", type=float, default=0.0)
    ap.add_argument("--weights", default="",
                    help="optional JSON object overriding pool weights, e.g. {\"math.p0\":0.19}")
    ap.add_argument("--replay-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261206)
    args = ap.parse_args()
    p0, p1, replay, out = Path(args.p0), Path(args.p1), Path(args.replay_dir), Path(args.out)
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    rng = random.Random(args.seed)
    out.parent.mkdir(parents=True, exist_ok=True)

    pools = {}
    mixed = []
    for ability, weight in P0_WEIGHTS.items():
        path = p0 / f"{ability.split('.')[0]}.train.jsonl"
        rows = []
        for line in path.open(encoding="utf-8"):
            if not line.strip():
                continue
            row = json.loads(line)
            row["category"] = ability
            rows.append(row)
        pools[ability] = {"path": str(path), "rows": len(rows), "sha256": sha(path),
                          "weight": weight, "replay_class": "new"}
        mixed.extend(rows)
        print(f"{ability}: {len(rows)} rows weight={weight}")

    for ability, weight in P1_WEIGHTS.items():
        path = p1 / f"{ability.split('.')[0]}.train.jsonl"
        if ability.split(".")[0] == "chat" and args.chat_train:
            path = Path(args.chat_train)
        if ability.split(".")[0] == "essay" and args.essay_train:
            path = Path(args.essay_train)
        rows = []
        for line in path.open(encoding="utf-8"):
            if line.strip():
                row = json.loads(line)
                row["category"] = ability
                rows.append(row)
        pools[ability] = {"path": str(path), "rows": len(rows), "sha256": sha(path),
                          "weight": weight, "replay_class": "new"}
        mixed.extend(rows)
        print(f"{ability}: {len(rows)} rows weight={weight}")

    if args.chat_mt_train:
        path = Path(args.chat_mt_train)
        rows = []
        for line in path.open(encoding="utf-8"):
            if line.strip():
                row = json.loads(line)
                row["category"] = "chat.mt"
                rows.append(row)
        pools["chat.mt"] = {"path": str(path), "rows": len(rows), "sha256": sha(path),
                            "weight": args.chat_mt_weight, "replay_class": "new"}
        mixed.extend(rows)
        print(f"chat.mt: {len(rows)} rows weight={args.chat_mt_weight}")

    for name, (fname, weight, cap) in REPLAY_POOLS.items():
        path = replay / fname
        rows, seen = reservoir(path, cap, rng)
        for row in rows:
            row["category"] = name
        pools[name] = {"path": str(path), "rows": len(rows), "source_rows": seen,
                       "sha256": sha(path), "weight": weight, "replay_class": "old"}
        mixed.extend(rows)
        print(f"{name}: {len(rows)}/{seen} rows weight={weight}")

    if args.weights:
        overrides = json.loads(args.weights)
        unknown = set(overrides) - set(pools)
        if unknown:
            raise SystemExit(f"unknown weight pools: {sorted(unknown)}")
        for name, value in overrides.items():
            pools[name]["weight"] = float(value)

    total = sum(info["weight"] for info in pools.values())
    if abs(total - 1.0) > 1e-9:
        raise SystemExit(f"weights sum to {total}, expected 1.0")

    rng.shuffle(mixed)
    with out.open("w", encoding="utf-8") as fh:
        for row in mixed:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    manifest = {
        "schema": "p0-pilot-mix-v1", "seed": args.seed, "deployment": False,
        "chat_train_override": args.chat_train or None,
        "essay_train_override": args.essay_train or None,
        "rows": len(mixed), "sha256": sha(out),
        "pools": pools,
        "category_weights": {name: info["weight"] for name, info in pools.items()},
        "replay_ratio": round(sum(info["weight"] for info in pools.values()
                                  if info.get("replay_class") == "old"), 6),
        "excluded_categories": EXCLUDED,
        "notes": [
            "torch_train.py --sampler category gives each pool its listed weight.",
            "P0 rows carry answer_spans; replay rows keep their original spans (or none).",
            "No task labels; rows are already in the persona + 问：/答： contract.",
            "essay.new is merged into the essay.p1 override (data/essay-aligned-20261206/v1), not a separate pool.",
        ],
    }
    (out.parent / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(mixed), "sha256": manifest["sha256"],
                      "replay_ratio": manifest["replay_ratio"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
