#!/usr/bin/env python3
"""Compare a candidate six-ability matrix against the v11 baseline.

Exit code 1 when any ability drops more than --max-drop points, or when the
essay truncation count grows past --max-essay-trunc. Math is judged on the
answer span (proof-format safe) and the strict whole-response number is
printed alongside it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BASELINE = {
    "math": 63, "reasoning": 87, "chat": 49, "chat_mt": 51.45,
    "essay": 81.44, "tools": 70, "cot": 50,
}
BASELINE_ESSAY_TRUNC = 36


def load(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    doc, _ = json.JSONDecoder().raw_decode(text, text.index("{"))
    return doc


def metrics(doc: dict) -> dict:
    m = {"math": doc["math"].get("answer_exact", doc["math"]["exact"]),
         "math_strict": doc["math"]["exact"],
         "reasoning": doc["reasoning"]["exact"],
         "chat": doc["chat"]["exact"],
         "chat_mt": doc["chat_mt"]["rubric_mean"],
         "essay": doc["essay"]["rubric_mean"],
         "essay_trunc": doc["essay"].get("truncated", 0),
         "tools": doc["tools"]["full_correct"],
         "tools_final": doc["tools"].get("final_correct", 0),
         "cot": doc["cot"]["exact"]}
    return m


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", required=True)
    ap.add_argument("--max-drop", type=float, default=3.0)
    ap.add_argument("--max-essay-trunc", type=int, default=50)
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()

    cand = metrics(load(Path(args.candidate)))
    rows, failed = [], []
    for key, base in BASELINE.items():
        value = cand[key]
        delta = value - base
        if key == "essay":
            ok = delta >= -args.max_drop and cand["essay_trunc"] <= args.max_essay_trunc
        else:
            ok = delta >= -args.max_drop
        rows.append((key, base, value, delta, ok))
        if not ok:
            failed.append(key)

    print(f"{'ability':10s} {'v11':>7s} {'cand':>7s} {'delta':>7s}  ok")
    for key, base, value, delta, ok in rows:
        print(f"{key:10s} {base:7.2f} {value:7.2f} {delta:+7.2f}  {'yes' if ok else 'NO'}")
    print(f"math strict (whole response): {cand['math_strict']}, "
          f"answer-span: {cand['math']}")
    print(f"essay truncated: {cand['essay_trunc']} (baseline {BASELINE_ESSAY_TRUNC})")
    print(f"tools full/final: {cand['tools']}/{cand['tools_final']}")

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"candidate": args.candidate, "rows": rows, "failed": failed,
             "metrics": cand}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if failed:
        print(f"GATE FAILED: {', '.join(failed)}")
        return 1
    print("GATE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
