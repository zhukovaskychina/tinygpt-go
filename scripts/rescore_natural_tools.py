#!/usr/bin/env python3
"""Strictly rescore frozen trial output; no model imports or generation."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from trial_natural_chat_tools import SCORING_VERSION, assess_tool_record


def rescore(raw_path: Path, suite_path: Path, out_dir: Path) -> dict:
    if out_dir.exists():
        raise ValueError(f"exists: {out_dir}")
    suite = json.loads(suite_path.read_text(encoding="utf-8"))
    expected = {(r["tool"], r["text"]): r["arguments"] for r in suite["tools"]}
    if len(expected) != len(suite["tools"]):
        raise ValueError("duplicate tools in suite")
    rows = [json.loads(line) for line in raw_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    seen, scored = set(), []
    totals, stages, by_tool = Counter(), Counter(), {}
    for row in rows:
        if row["category"] != "tool":
            scored.append(row)
            continue
        key = row["expected_tool"], row["input"]
        if key not in expected or key in seen:
            raise ValueError(f"unknown or duplicate trial: {key}")
        seen.add(key)
        fixed = assess_tool_record(row, key[0], expected[key])
        fixed["legacy_closed_loop"] = row["closed_loop"]
        fixed["expected_arguments"] = expected[key]
        scored.append(fixed)
        totals["tools"] += 1
        totals["legacy_closed_loop"] += int(row["closed_loop"])
        for field in ("call_valid", "tool_match", "parameters_correct", "tool_executed",
                      "final_matches_result", "closed_loop"):
            totals[field] += int(fixed[field])
        stages[fixed["failure_stage"] or "pass"] += 1
        stat = by_tool.setdefault(key[0], {"total": 0, "closed_loop": 0})
        stat["total"] += 1
        stat["closed_loop"] += int(fixed["closed_loop"])
    if seen != set(expected):
        raise ValueError("raw output is missing suite tool cases")
    report = {"scoring_version": SCORING_VERSION, "model_generation_run": False,
              "deployment": False, "counts": dict(totals), "by_tool": by_tool,
              "failure_stages": dict(stages), "sources": {}}
    for path in (raw_path, suite_path, Path(__file__), Path(__file__).with_name("trial_natural_chat_tools.py")):
        report["sources"][str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    out_dir.mkdir(parents=True)
    with (out_dir / "raw.jsonl").open("x", encoding="utf-8", newline="\n") as handle:
        for row in scored:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    (out_dir / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--suite", type=Path, default=Path(__file__).with_name("trial_suite_untagged.json"))
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    print(json.dumps(rescore(args.raw, args.suite, args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
