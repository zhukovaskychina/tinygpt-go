#!/usr/bin/env python3
"""Write paired 4-8 turn multiturn splits and a reproducibility manifest.

Usage:
  python scripts/prepare_multiturn_4to8.py --split dev --out data/multiturn-4to8/v1/dev.jsonl
  python scripts/prepare_multiturn_4to8.py --split sealed --out data/multiturn-4to8/v1/sealed.jsonl
  python scripts/prepare_multiturn_4to8.py --split train --per-category 200000 \
      --out /root/autodl-tmp/multiturn-20261202/data/train.jsonl

Training rows contain only messages plus identity fields; dev and sealed rows also
carry the verifiable `checks` used by the evaluator.  Every row stores the compact
generator coordinates (base index, variant, salt) so any row can be regenerated
byte-for-byte for auditing.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import multiturn_4to8_common as gen  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VOCAB = ROOT / "data/multiturn-4to8/v1/vocabulary.txt"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_segment(split, category, base, variant, salt, pool, seed, struct_salt=0):
    struct_seed = f"{seed}:{category}:{base}:{struct_salt}"
    value_seed = f"{seed}:{category}:{base}:{variant}:{salt}"
    seg = gen.generate_segment(category, struct_seed, value_seed, pool)
    return seg


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=("train", "dev", "sealed"), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--total", type=int, default=0,
                    help="total segments; dev=500, sealed=100")
    ap.add_argument("--per-category", type=int, default=0,
                    help="segments per category; overrides --total/5")
    ap.add_argument("--seed", type=int, default=20261202)
    ap.add_argument("--vocab", type=Path, default=DEFAULT_VOCAB)
    ap.add_argument("--manifest", type=Path, default=None)
    args = ap.parse_args()

    if args.per_category:
        per_cat = args.per_category
    elif args.total:
        if args.total % len(gen.CATEGORIES):
            raise SystemExit("--total must be divisible by 5")
        per_cat = args.total // len(gen.CATEGORIES)
    else:
        per_cat = {"dev": 100, "sealed": 20, "train": 200000}[args.split]
    if per_cat % 2:
        raise SystemExit("--per-category must be even to keep pairs complete")

    gen.check_pools()
    vocab = gen.vocab_chars(args.vocab)
    pool = "dev" if args.split == "dev" else "sealed" if args.split == "sealed" else "train"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    manifest_path = args.manifest or args.out.with_suffix(".manifest.json")

    counts = collections.Counter()
    turns = collections.Counter()
    answer_types = collections.Counter()
    kinds = collections.Counter()
    subtypes = collections.Counter()
    seen = set()
    written = 0
    started = datetime.now().astimezone().isoformat()
    with args.out.open("wb") as out:
        for category in gen.CATEGORIES:
            made = 0
            base = 0
            while made < per_cat:
                variant = made % 2
                found = False
                for struct_salt in range(400):
                    for salt in range(40):
                        seg = build_segment(args.split, category, base, variant, salt, pool,
                                            args.seed, struct_salt)
                        ok, why = gen.segment_ok(seg)
                        if not ok:
                            raise SystemExit(f"invalid segment {category} base={base} {why}")
                        cok, cwhy = gen.checks_consistent(seg)
                        if not cok:
                            raise SystemExit(f"inconsistent checks {category} base={base} {cwhy}")
                        raw = json.dumps(seg["messages"], ensure_ascii=False, sort_keys=True,
                                         separators=(",", ":"))
                        key = hashlib.blake2b(raw.encode("utf-8"), digest_size=16).digest()
                        if key not in seen:
                            found = True
                            break
                    if found:
                        break
                if not found:
                    raise SystemExit(f"could not find a unique {category} segment near base={base}")
                seen.add(key)
                pair_id = f"{args.split}-{category}-{base:06d}-{struct_salt:02d}"
                row = {
                    "id": f"{args.split}-{category}-{made:06d}",
                    "category": category,
                    "pair_id": pair_id,
                    "group": pair_id,
                    "variant": variant,
                    "base": base,
                    "salt": salt,
                    "struct_salt": struct_salt,
                    "turns": len(seg["messages"]) // 2,
                    "messages": seg["messages"],
                }
                if args.split != "train":
                    row["checks"] = seg["checks"]
                    row["meta"] = seg["meta"]
                out.write((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
                counts[category] += 1
                turns[len(seg["messages"]) // 2] += 1
                for check in seg["checks"]:
                    answer_types[check["answer_type"]] += 1
                    kinds[check["kind"]] += 1
                subtypes[seg["meta"].get("subtype", seg["meta"].get("object", "n/a"))] += 1
                made += 1
                written += 1
                if made % 2 == 0:
                    base += 1
            print(f"{category}: {counts[category]} segments", flush=True)

    finished = datetime.now().astimezone().isoformat()
    manifest = {
        "split": args.split,
        "out": str(args.out),
        "rows": written,
        "per_category": dict(counts),
        "turns": dict(sorted(turns.items())),
        "answer_types": dict(answer_types),
        "check_kinds": dict(kinds),
        "subtypes": dict(subtypes),
        "seed": args.seed,
        "name_pool": pool,
        "vocab_sha256": sha256_file(args.vocab),
        "generator_sha256": sha256_file(Path(gen.__file__)),
        "prepare_sha256": sha256_file(Path(__file__)),
        "data_sha256": sha256_file(args.out),
        "started_at": started,
        "finished_at": finished,
        "deployment": False,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("rows", "per_category", "turns", "data_sha256")},
                     ensure_ascii=False, indent=2))
    print(f"manifest={manifest_path}")


if __name__ == "__main__":
    main()
