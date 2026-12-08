#!/usr/bin/env python3
"""Turn a (possibly truncated) JSON array of {"ID","content"} into JSONL rows.

HF serves the corpus as one 552 MB JSON array and the link is slow here, so we
download a byte range and keep every complete object before the cut. Truncated
tail objects are dropped, never repaired.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DECODER = json.JSONDecoder()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    data = args.src.read_text(encoding="utf-8", errors="strict")
    start = data.find("[")
    if start < 0:
        raise SystemExit("no JSON array found")
    pos, rows, bad = start + 1, 0, 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "x", encoding="utf-8", newline="\n") as fh:
        while pos < len(data):
            while pos < len(data) and data[pos] in " \t\r\n,":
                pos += 1
            if pos >= len(data) or data[pos] == "]":
                break
            try:
                obj, end = DECODER.raw_decode(data, pos)
            except json.JSONDecodeError:
                bad += 1
                break
            if isinstance(obj, dict) and isinstance(obj.get("content"), str):
                fh.write(json.dumps({"ID": obj.get("ID"), "content": obj["content"]},
                                    ensure_ascii=False) + "\n")
                rows += 1
            pos = end
    print(json.dumps({"rows": rows, "truncated_at": pos, "bytes": len(data),
                      "tail_decode_errors": bad}, ensure_ascii=False))


if __name__ == "__main__":
    main()
