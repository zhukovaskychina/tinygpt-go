#!/usr/bin/env python3
"""Add reasoning-chain data to the tag-free two-hour corpus in one pass.

Changes vs data/twohour-balanced-notags-v1:
  - math: 100k direct + 50k trace, question-disjoint so the same prompt never
    appears with two different answer formats
  - cot: all unique rows from cot-7m/v1/train.jsonl (about 68.5k), not 60k
  - tags: none
  - the official reasoning rows stay direct; no proof target is invented

Output: data/twohour-chain-notags-v1/train.jsonl + manifest.json
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB = set((ROOT / "data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))
TAGS = ("【解题】", "【推理】", "【对话】", "【作文】", "【工具】", "【推导】", "【阅读】", "【常识】")
SEED = 20261217
MAX_CHARS = 900
MATH_DIRECT_QUOTA = 100_000
MATH_TRACE_QUOTA = 50_000
EVAL_PATTERNS = [
    "data/generalization-7m/v1/*.generalization.jsonl",
    "data/official-twohop-cases-sample.jsonl",
    "data/reasoning-diagnostics/open-degree-rewire-v1/cases.jsonl",
    "data/official-shape-big/v1/probe-seen.jsonl",
    "data/official-shape-big/v1/probe-holdout.jsonl",
    "data/direction-dag-big/v1/probe-seen.jsonl",
    "data/direction-dag-big/v1/probe-holdout.jsonl",
]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def strip_tags(text: str) -> str:
    changed = True
    while changed:
        changed = False
        for tag in TAGS:
            if text.startswith(tag):
                text = text[len(tag):]
                changed = True
    return text


def normalize(row: dict) -> dict:
    out = dict(row)
    out["messages"] = [dict(m) for m in row.get("messages", [])]
    for message in out["messages"]:
        message["content"] = strip_tags(message.get("content", ""))
    return out


def text_of(row: dict) -> str:
    return "".join(m.get("content", "") for m in row.get("messages", []))


def valid(row: dict) -> bool:
    text = text_of(row)
    return bool(text) and len(text) <= MAX_CHARS and all(c in VOCAB for c in text)


def first_user(row: dict) -> str:
    for message in row.get("messages", []):
        if message.get("role") == "user":
            return message.get("content", "")
    return ""


def question_key(row: dict) -> str:
    return sha(first_user(row).strip().encode())


def row_key(row: dict) -> str:
    parts = [m.get("role", "") + "\0" + m.get("content", "").strip()
             for m in row.get("messages", [])]
    return sha("\0\0".join(parts).encode())


def read_jsonl(path: Path):
    with path.open(encoding="utf-8-sig") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def eval_keys() -> set[str]:
    keys = set()
    for pattern in EVAL_PATTERNS:
        for path in glob.glob(str(ROOT / pattern)):
            for row in read_jsonl(Path(path)):
                if "messages" in row:
                    keys.add(row_key(normalize(row)))
    return keys


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/twohour-balanced-notags-v1/train.jsonl")
    ap.add_argument("--out", default="data/twohour-chain-notags-v1")
    args = ap.parse_args()
    src = ROOT / args.src
    out = ROOT / args.out
    if out.exists():
        raise SystemExit(f"exists: {out}")
    if not src.is_file():
        raise SystemExit(f"missing: {src}")

    rows = [normalize(r) for r in read_jsonl(src)]
    direct_math = [r for r in rows if r.get("capability") == "math"]
    old_cot = [r for r in rows if r.get("capability") == "cot"]
    others = [r for r in rows if r.get("capability") not in ("math", "cot")]
    if len(direct_math) < MATH_DIRECT_QUOTA:
        raise SystemExit(f"not enough direct math: {len(direct_math)}")

    # Keep direct and trace math question-disjoint.
    qseen = {question_key(r) for r in others + direct_math}
    rng = random.Random(SEED)
    rng.shuffle(direct_math)
    direct_math = direct_math[:MATH_DIRECT_QUOTA]
    qseen = {question_key(r) for r in others + direct_math}

    trace = []
    trace_files = sorted(glob.glob(str(ROOT / "data/brute-force-traces/v1/*/train.trace.jsonl")))
    trace_files = [Path(p) for p in trace_files if Path(p).parent.name != "tools"]
    per_family = MATH_TRACE_QUOTA // max(1, len(trace_files))
    for path in trace_files:
        kept = 0
        for row in read_jsonl(path):
            row = normalize(row)
            if not valid(row):
                continue
            q = question_key(row)
            if q in qseen:
                continue
            row["capability"] = "math"
            row["chain_format"] = "trace"
            trace.append(row)
            qseen.add(q)
            kept += 1
            if kept >= per_family:
                break
    if len(trace) < MATH_TRACE_QUOTA:
        print(f"warning: trace math only {len(trace)} < {MATH_TRACE_QUOTA}")

    # Replace the old 60k cot with all unique cot rows; keep question identity
    # disjoint from the rest of the corpus.
    qseen = {question_key(r) for r in others + direct_math + trace}
    cot, cot_keys = [], set()
    for row in read_jsonl(ROOT / "data/cot-7m/v1/train.jsonl"):
        row = normalize(row)
        if not valid(row):
            continue
        k, q = row_key(row), question_key(row)
        if k in cot_keys or q in qseen:
            continue
        cot_keys.add(k)
        row["capability"] = "cot"
        row["chain_format"] = "proof"
        cot.append(row)
        qseen.add(q)

    final = others + direct_math + trace + cot
    # Global exact dedup on the final rows.
    seen, deduped = set(), []
    for row in final:
        k = row_key(row)
        if k in seen:
            continue
        seen.add(k)
        deduped.append(row)
    final = deduped

    evkeys = eval_keys()
    overlap = sum(1 for r in final if row_key(r) in evkeys)
    final = [r for r in final if row_key(r) not in evkeys]
    final.sort(key=row_key)

    out.mkdir(parents=True)
    h = hashlib.sha256()
    with (out / "train.jsonl").open("wb") as fh:
        for row in final:
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw)
            h.update(raw)

    capability = Counter(r.get("capability") for r in final)
    chain_rows = sum(1 for r in final if "推导：" in text_of(r)
                     or r.get("chain_format") in ("trace", "proof"))
    manifest = {
        "schema": "twohour-chain-notags-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "derived_from": {"train": str(src), "train_sha256": sha(src.read_bytes())},
        "design": {
            "tags": "none",
            "math": f"{MATH_DIRECT_QUOTA} direct + {len(trace)} trace, question-disjoint",
            "cot": f"{len(cot)} unique proof rows from cot-7m/v1/train.jsonl",
            "official_reasoning": "direct answers retained; no proof target invented",
            "excluded": "reasoning-iterative-proof is not mixed because it has no 答案： final marker",
        },
        "rows": len(final),
        "composition": dict(sorted(capability.items())),
        "math_direct_rows": len(direct_math),
        "math_trace_rows": len(trace),
        "cot_rows": len(cot),
        "old_cot_rows_replaced": len(old_cot),
        "chain_rows": chain_rows,
        "eval_overlap_removed": overlap,
        "eval_protocol": "six-ability eval without --keep-tag; official eval with --strip-tag",
        "file_hashes": {"train.jsonl": h.hexdigest()},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in
                      ("rows", "composition", "math_direct_rows", "math_trace_rows",
                       "cot_rows", "chain_rows", "eval_overlap_removed", "file_hashes")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
