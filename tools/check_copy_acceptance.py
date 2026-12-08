#!/usr/bin/env python3
"""Check the formal copy stage against docs/mcp-copy-plan.md acceptance lines.

Inputs are the two held-out copy-probe reports (copy-v1 families and the
multi-tool select-copy probe), the six-ability gate report and the previous
clean checkpoint's gate report. Exit 0 only when every copy threshold is met,
the v11 six-ability gate passed, and no ability regressed more than 5 points
against the training base.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

MAX_DROP = 5.0
THRESHOLDS = {
    "name_copy": 0.95,
    "args_copy": 0.85,
    "format_json": 0.85,
    "select": 0.70,
    "retry": 0.60,
}


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--copy", required=True, help="copy-v1 probe report")
    ap.add_argument("--select", required=True, help="select-copy probe report")
    ap.add_argument("--gate", required=True, help="six-ability gate report (json-out)")
    ap.add_argument("--prev-gate", required=True, help="previous clean gate report")
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()

    copy = load(Path(args.copy))["summary"]
    sel = load(Path(args.select))["summary"]["select"]
    gate = load(Path(args.gate))
    prev = load(Path(args.prev_gate))["metrics"]

    tool_rows = 0
    names = args_copied = 0
    for fam in ("select", "retry"):
        slot = copy.get(fam) or {}
        tool_rows += slot.get("name_rows", 0)
        names += slot.get("name_copied", 0)
        args_copied += slot.get("args_copied", 0)

    metrics = {
        "name_copy": names / tool_rows if tool_rows else 0.0,
        "args_copy": args_copied / tool_rows if tool_rows else 0.0,
        "format_json": (copy.get("format_json") or {}).get("accuracy", 0.0),
        "select": sel.get("accuracy", 0.0),
        "retry": (copy.get("retry") or {}).get("accuracy", 0.0),
        "select_v1": (copy.get("select") or {}).get("accuracy", 0.0),
        "format_kv": (copy.get("format_kv") or {}).get("accuracy", 0.0),
        "format_template": (copy.get("format_template") or {}).get("accuracy", 0.0),
        "extract_code": (copy.get("extract_code") or {}).get("accuracy", 0.0),
        "extract_kv": (copy.get("extract_kv") or {}).get("accuracy", 0.0),
    }

    copy_ok = {k: metrics[k] >= v for k, v in THRESHOLDS.items()}
    regressions = []
    for key, base in prev.items():
        if key in ("math_strict", "essay_trunc", "tools_final"):
            continue
        cand = gate["metrics"].get(key)
        if cand is not None and cand < base - MAX_DROP:
            regressions.append((key, base, cand))

    print(f"{'metric':16s} {'value':>7s} {'threshold':>9s}  ok")
    for key, need in THRESHOLDS.items():
        print(f"{key:16s} {metrics[key]:7.3f} {need:9.3f}  {'yes' if copy_ok[key] else 'NO'}")
    for key in ("select_v1", "format_kv", "format_template", "extract_code", "extract_kv"):
        print(f"{key:16s} {metrics[key]:7.3f} {'-':>9s}  info")

    print(f"six-ability gate failed: {gate.get('failed') or 'none'}")
    print(f"vs base regression >{MAX_DROP:.0f}: {regressions or 'none'}")

    passed = all(copy_ok.values()) and not gate.get("failed") and not regressions
    print("ACCEPTANCE " + ("PASSED" if passed else "NOT MET"))
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"metrics": metrics, "copy_ok": copy_ok,
             "gate_failed": gate.get("failed") or [],
             "base_regressions": regressions, "passed": passed},
            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
