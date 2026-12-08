#!/usr/bin/env python3
"""Full-encoder validation gate for the balanced copy mix.

Uses the real checkpoint vocabulary and the trainer's own encode_row so the
audit matches training behavior: character round-trip, role alternation,
assistant-token supervision count, answer spans, single-line messages, max_seq
fit and deployment=false.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--tools", default="tools")
    ap.add_argument("--max-seq", type=int, default=4096)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch_gpt as tg
    import torch_train as tt

    _, vocab, _ = tg.read_checkpoint(args.model)
    enc = tg.Encoder(vocab)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = tt.PREFIX.format(**persona)

    rows = 0
    max_len = 0
    families = Counter()
    errors = []

    with Path(args.data).open(encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            rows += 1
            fam = (row.get("metadata") or {}).get("family") or row.get("category") or "?"
            families[fam] += 1

            def fail(msg: str) -> None:
                if len(errors) < 20:
                    errors.append(f"line {line_no} id={row.get('id')}: {msg}")

            if row.get("deployment") is not False:
                fail("deployment is not false")
            if row.get("schema") != "tinygpt-course-row-v1":
                fail(f"schema={row.get('schema')}")
            msgs = row.get("messages") or []
            if len(msgs) < 2 or len(msgs) % 2:
                fail(f"message count {len(msgs)}")
                continue
            for i, msg in enumerate(msgs):
                want = "user" if i % 2 == 0 else "assistant"
                if msg.get("role") != want:
                    fail(f"role {msg.get('role')} at {i}")
                content = msg.get("content", "")
                if "\n" in content:
                    fail(f"embedded newline at message {i}")
                if enc.decode(enc.encode(content)) != content:
                    fail(f"character round-trip failed at message {i}")
            try:
                ids, mask, _ = tt.encode_row(row, enc, prefix)
            except Exception as exc:  # noqa: BLE001 - report row-level failure
                fail(f"encode_row: {exc}")
                continue
            max_len = max(max_len, len(ids))
            if len(ids) > args.max_seq:
                fail(f"length {len(ids)} > max_seq {args.max_seq}")
            want_mask = sum(len(enc.encode(m["content"] + "\n")) for m in msgs if m["role"] == "assistant") + 1
            if sum(mask) != want_mask:
                fail(f"supervised tokens {sum(mask)} != {want_mask}")

    report = {
        "data": args.data,
        "rows": rows,
        "max_len": max_len,
        "max_seq": args.max_seq,
        "families": dict(families.most_common()),
        "errors": errors,
        "ok": not errors,
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "families"}, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
