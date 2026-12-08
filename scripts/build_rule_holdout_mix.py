#!/usr/bin/env python3
"""60% rule-holdout corpus + 40% old replay (tags stripped from replay)."""
import argparse
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NEW = ROOT / "data/reasoning-rule-holdout/v1/train.jsonl"
OLD = ROOT / "data/mixed-7m/v1/train.jsonl"
OUT = ROOT / "data/mixed-rule-holdout-60-40/v1"
SEED = 20261202
EXCLUDE = {"size-step1", "size-step2"}
TAG = re.compile(r"^【[^】]{1,4}】")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", default=str(NEW))
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    src, out = Path(args.new), Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    new = [json.loads(l) for l in src.read_text(encoding="utf-8").splitlines() if l.strip()]
    target_old = len(new) * 2 // 3
    lines = OLD.read_text(encoding="utf-8").splitlines()
    kept = sum(1 for line in lines if line.strip() and json.loads(line).get("category") not in EXCLUDE)
    cutoff = target_old * 100_000 // kept
    old, stripped = [], 0
    for line in lines:
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("category") in EXCLUDE:
            continue
        if int(hashlib.sha256(line.encode()).hexdigest()[:8], 16) % 100_000 >= cutoff:
            continue
        q = row["messages"][0]["content"]
        m = TAG.match(q)
        if m:
            row["messages"][0]["content"] = q[m.end():]
            stripped += 1
        old.append(row)
    combined = new + old
    random.Random(SEED).shuffle(combined)
    out.mkdir(parents=True)
    h = hashlib.sha256()
    with (out / "train.jsonl").open("wb") as fh:
        for row in combined:
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw)
            h.update(raw)
    man = {
        "schema": f"mixed-rule-holdout-60-40/{out.name}",
        "status": "frozen-before-training",
        "seed": SEED,
        "rows": len(combined),
        "composition": {"new_rule_holdout": len(new), "old_replay": len(old)},
        "old_replay_excluded_categories": sorted(EXCLUDE),
        "old_rows_after_exclusion": kept,
        "old_tags_stripped": stripped,
        "sources": {"new": str(src.relative_to(ROOT)) if src.is_relative_to(ROOT) else str(src),
                    "new_sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
                    "old": str(OLD.relative_to(ROOT)),
                    "old_sha256": hashlib.sha256(OLD.read_bytes()).hexdigest()},
        "tasks": dict(Counter(r.get("task", "chat") for r in combined)),
        "file_hashes": {"train.jsonl": h.hexdigest()},
    }
    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: man[k] for k in ("rows", "composition", "old_rows_after_exclusion",
                                          "old_tags_stripped", "file_hashes")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
