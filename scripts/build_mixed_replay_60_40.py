#!/usr/bin/env python3
"""60% new rule-focused data + 40% old replay, excluding the X球 size shortcut."""
import hashlib, json, random
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
NEW = ROOT / "data/mixed-counterfactual-iterative-v1/train.jsonl"
OLD = ROOT / "data/mixed-7m/v1/train.jsonl"
OUT = ROOT / "data/mixed-replay-60-40-v1"
SEED = 20261201
EXCLUDE = {"size-step1", "size-step2"}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    if OUT.exists(): raise SystemExit(f"exists: {OUT}")
    new = [json.loads(l) for l in NEW.read_text(encoding="utf-8").splitlines() if l.strip()]
    old = []
    kept = 0
    for line in OLD.read_text(encoding="utf-8").splitlines():
        if not line.strip(): continue
        row = json.loads(line)
        if row.get("category") in EXCLUDE: continue
        kept += 1
        if int(hashlib.sha256(line.encode()).hexdigest()[:8], 16) % 100 < 58:
            old.append(row)
    combined = new + old
    random.Random(SEED).shuffle(combined)
    OUT.mkdir(parents=True)
    h = hashlib.sha256()
    with (OUT / "train.jsonl").open("wb") as fh:
        for r in combined:
            raw = (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw); h.update(raw)
    man = {
        "schema": "mixed-replay-60-40-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "rows": len(combined),
        "composition": {"new_rule_focused": len(new), "old_replay": len(old)},
        "old_replay_excluded_categories": sorted(EXCLUDE),
        "old_rows_after_exclusion": kept,
        "sources": {"new": str(NEW.relative_to(ROOT)), "new_sha256": sha(NEW),
                    "old": str(OLD.relative_to(ROOT)), "old_sha256": sha(OLD)},
        "tasks": dict(Counter(r.get("task", "chat") for r in combined)),
        "file_hashes": {"train.jsonl": h.hexdigest()},
    }
    (OUT / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: man[k] for k in ("rows", "composition", "old_rows_after_exclusion", "tasks", "file_hashes")}, ensure_ascii=False, indent=2))
if __name__ == "__main__":
    main()
