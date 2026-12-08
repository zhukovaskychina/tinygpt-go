#!/usr/bin/env python3
"""Build 6-15 derivation supervision and a separate 16-25 transfer set."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_prototype import FACTS, UNITS, factor, row

TRAIN_VALUES = (6, 7, 8, 9, 12, 13, 14, 15)
TRANSFER_VALUES = tuple(range(16, 26))


def trace_row(big: str, small: str, value: int, forward: bool) -> dict:
    f = factor(big, small)
    family = f"{UNITS[big][0]}:{big}-{small}"
    if forward:
        result = value * f
        user = f"{value}{big}等于多少{small}？"
        assistant = f"推导：1{big}={f}{small}；{value}×{f}={result}{small}；答案：{result}{small}。"
        return row("apply-trace", "trace", family, user, assistant, result, big, small)
    source = value * f
    user = f"{source}{small}等于多少{big}？"
    assistant = f"推导：1{big}={f}{small}；{source}÷{f}={value}{big}；答案：{value}{big}。"
    return row("apply-trace", "trace", family, user, assistant, value, small, big)


def transfer_row(big: str, small: str, value: int, forward: bool) -> dict:
    f = factor(big, small)
    family = f"{UNITS[big][0]}:{big}-{small}"
    if forward:
        result = value * f
        user = f"{value}{big}等于多少{small}？"
        return row("apply-transfer", "direct", family, user, f"答案：{result}{small}。",
                   result, big, small)
    source = value * f
    user = f"{source}{small}等于多少{big}？"
    return row("apply-transfer", "direct", family, user, f"答案：{value}{big}。",
               value, small, big)


def build_trace() -> list[dict]:
    rows = []
    for big, small in FACTS:
        for value in TRAIN_VALUES:
            rows.append(trace_row(big, small, value, True))
            rows.append(trace_row(big, small, value, False))
    return rows


def build_transfer() -> list[dict]:
    rows = []
    for big, small in FACTS:
        for value in TRANSFER_VALUES:
            rows.append(transfer_row(big, small, value, True))
            rows.append(transfer_row(big, small, value, False))
    return rows


def verify_trace(rows: list[dict]) -> None:
    for r in rows:
        user = r["messages"][0]["content"]
        if "×" in user or "÷" in user or r["format"] != "trace":
            raise SystemExit(f"bad trace question: {r['id']}")
        expected = r["messages"][1]["content"]
        if f"答案：{r['answer']}" not in expected:
            raise SystemExit(f"bad trace answer: {r['id']}")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--checkpoint", type=Path, default=Path("out/elementary-20m/run1-full.json"))
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    trace, transfer = build_trace(), build_transfer()
    verify_trace(trace)
    vocab = set(json.loads(args.checkpoint.read_text(encoding="utf-8"))["vocabulary"])
    for rows in (trace, transfer):
        for r in rows:
            missing = {ch for m in r["messages"] for ch in m["content"] if ch not in vocab}
            if missing:
                raise SystemExit(f"OOV in {r['id']}: {''.join(sorted(missing))}")
    args.out.mkdir(parents=True)
    hashes = {}
    for name, rows in (("train.jsonl", trace), ("transfer-16-25.jsonl", transfer)):
        digest = hashlib.sha256()
        with (args.out / name).open("wb") as handle:
            for r in rows:
                raw = (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                handle.write(raw)
                digest.update(raw)
        hashes[name] = digest.hexdigest()
    manifest = {
        "schema": "units-elementary-trace-v1",
        "status": "frozen-before-training",
        "train_values": list(TRAIN_VALUES),
        "transfer_values": list(TRANSFER_VALUES),
        "train_rows": len(trace), "transfer_rows": len(transfer),
        "file_hashes": hashes,
        "vocab_checkpoint": str(args.checkpoint),
        "oov_chars": "",
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
