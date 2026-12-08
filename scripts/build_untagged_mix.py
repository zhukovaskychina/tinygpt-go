#!/usr/bin/env python3
"""Strip the leading task tag from half of every row type.

Rows and order are identical to mixed-replay-60-40-v1; only the leading
【…】 marker is removed from a deterministic 50% of rows, so the model has
to infer the task from the question content instead of the tag. Applies
to every tag and every source, old replay included.
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IN = ROOT / "data/mixed-replay-60-40-v1/train.jsonl"
DEFAULT_OUT = ROOT / "data/mixed-replay-60-40-untag-v1"
SEED = 20261201
TAG = re.compile(r"^【([^】]{1,4})】")


def strip_for(line: str, rate: int) -> bool:
    h = hashlib.sha256(f"{SEED}:".encode() + line.encode()).digest()
    return int.from_bytes(h[:4], "big") % 100 < rate


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(DEFAULT_IN))
    ap.add_argument("--output", default=str(DEFAULT_OUT))
    ap.add_argument("--rate", type=int, default=50, help="percent of tagged rows to strip")
    args = ap.parse_args()
    src, out = Path(args.input), Path(args.output)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    out.mkdir(parents=True)

    tagged = Counter()
    stripped = Counter()
    rows = 0
    h = hashlib.sha256()
    with src.open(encoding="utf-8") as fin, (out / "train.jsonl").open("wb") as fout:
        for line in fin:
            if not line.strip():
                continue
            rows += 1
            row = json.loads(line)
            q = row["messages"][0]["content"]
            m = TAG.match(q)
            if m:
                name = m.group(1)
                tagged[name] += 1
                if strip_for(line, args.rate):
                    row["messages"][0]["content"] = q[m.end():]
                    stripped[name] += 1
                    line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
            raw = (line.rstrip("\n") + "\n").encode()
            fout.write(raw)
            h.update(raw)

    man = {
        "schema": "mixed-replay-60-40-untag-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "strip_rate_percent": args.rate,
        "source": str(src.relative_to(ROOT)) if src.is_relative_to(ROOT) else str(src),
        "source_sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "design": "identical rows/order to mixed-replay-60-40-v1; leading 【tag】 removed from 50% of tagged rows across all types",
        "rows": rows,
        "tagged_rows": sum(tagged.values()),
        "stripped_rows": sum(stripped.values()),
        "by_tag": {k: {"tagged": tagged[k], "stripped": stripped[k]} for k in sorted(tagged)},
        "file_hashes": {"train.jsonl": h.hexdigest()},
    }
    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": rows, "tagged": man["tagged_rows"], "stripped": man["stripped_rows"],
                      "by_tag": man["by_tag"], "file": man["file_hashes"]["train.jsonl"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
