#!/usr/bin/env python3
"""Audit the trace rewrite against the direct-answer source corpus."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/brute-force/v1"
OUT = ROOT / "data/brute-force-traces/v1"
STEP = re.compile(r"(-?\d+)([+\-×÷])(-?\d+)=(-?\d+)")


def check_step(step: str):
    for prefix in ("先按整数算", "先算", "x=", "y=", "2x=", "2y="):
        if step.startswith(prefix):
            step = step[len(prefix):]
            break
    match = STEP.fullmatch(step.strip())
    return evaluate(match) if match else None


def evaluate(match) -> int | None:
    a, op, b, c = int(match.group(1)), match.group(2), int(match.group(3)), int(match.group(4))
    if op == "+":
        value = a + b
    elif op == "-":
        value = a - b
    elif op == "×":
        value = a * b
    elif op == "÷":
        if b == 0 or a % b:
            return None
        value = a // b
    else:
        return None
    return value if value == c else None


def main() -> None:
    families = sorted(p.name for p in SRC.iterdir() if p.is_dir())
    total_rows = 0
    total_bad = 0
    checked_eq = 0
    bad_eq = 0
    missing_ids = 0
    extra_ids = 0
    per_family = {}
    for fam in families:
        fam_stats = defaultdict(int)
        for name in ("train", "dev"):
            src = SRC / fam / f"{name}.direct.jsonl"
            out = OUT / fam / f"{name}.trace.jsonl"
            if not src.exists():
                continue
            src_ids = set()
            with src.open(encoding="utf-8-sig") as fh:
                for line in fh:
                    row = json.loads(line)
                    src_ids.add(row["id"])
            out_ids = set()
            with out.open(encoding="utf-8-sig") as fh:
                for line in fh:
                    row = json.loads(line)
                    total_rows += 1
                    fam_stats["rows"] += 1
                    out_ids.add(row["id"])
                    assistant = row["messages"][1]["content"]
                    if not assistant.startswith("推导："):
                        total_bad += 1
                        continue
                    if "；答案：" not in assistant:
                        total_bad += 1
                        continue
                    answer = assistant.rsplit("；答案：", 1)[1]
                    expected = row["answer"] + "。" if not row["answer"].endswith("。") else row["answer"]
                    if answer != expected:
                        total_bad += 1
                    for step in assistant.split("；"):
                        stripped = step.strip()
                        for prefix in ("先按整数算", "先算", "x=", "y=", "2x=", "2y="):
                            if stripped.startswith(prefix):
                                stripped = stripped[len(prefix):]
                                break
                        if not STEP.fullmatch(stripped):
                            continue
                        checked_eq += 1
                        if check_step(step) is None:
                            bad_eq += 1
                            if bad_eq <= 5:
                                print("EQ MISMATCH", fam, row["id"], step.strip(), row["question"])
            missing_ids += len(src_ids - out_ids)
            extra_ids += len(out_ids - src_ids)
            fam_stats["missing_ids"] += len(src_ids - out_ids)
            fam_stats["extra_ids"] += len(out_ids - src_ids)
        per_family[fam] = dict(fam_stats)
        print(fam, dict(fam_stats))
    print(json.dumps({
        "rows": total_rows,
        "answer_or_format_bad": total_bad,
        "equations_checked": checked_eq,
        "equations_bad": bad_eq,
        "missing_ids": missing_ids,
        "extra_ids": extra_ids,
        "families": len(families),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
