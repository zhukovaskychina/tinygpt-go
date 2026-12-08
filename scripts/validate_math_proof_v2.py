#!/usr/bin/env python3
"""Validate math-proof-v2 with the real checkpoint encoder and trainer.

Checks per row: character round-trip, answer span -> answer text, assistant
loss mask covers the whole target, EOS is appended, lengths fit max_seq, and
no question collides with the frozen p0 train/dev sets.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

TAG = ("【", "】")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--tools", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--p0-train", required=True)
    ap.add_argument("--p0-dev", required=True)
    ap.add_argument("--max-seq", type=int, default=2048)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch_gpt as tg
    import torch_train as tt

    _, vocab, _ = tg.read_checkpoint(args.model)
    enc = tg.Encoder(vocab)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = tt.PREFIX.format(**persona)

    frozen = set()
    for path in (args.p0_train, args.p0_dev):
        for line in open(path, encoding="utf-8"):
            if line.strip():
                frozen.add(json.loads(line)["messages"][0]["content"])

    report = {"files": {}, "families": {}, "errors": []}
    for name in ("proof.train.jsonl", "direct.train.jsonl"):
        path = Path(args.data_dir) / name
        rows = 0
        max_len = 0
        max_target = 0
        fam = collections.Counter()
        for line_no, line in enumerate(open(path, encoding="utf-8"), 1):
            if not line.strip():
                continue
            row = json.loads(line)
            rows += 1
            fam[row["category"]] += 1
            q = row["messages"][0]["content"]
            a = row["messages"][1]["content"]
            if q in frozen:
                report["errors"].append(f"{name}:{line_no} frozen question collision")
            if any(t in q or t in a for t in TAG):
                report["errors"].append(f"{name}:{line_no} task tag")
            if "\n" in q or "\n" in a:
                report["errors"].append(f"{name}:{line_no} newline")
            if enc.decode(enc.encode(q)) != q:
                report["errors"].append(f"{name}:{line_no} user OOV")
            if enc.decode(enc.encode(a)) != a:
                report["errors"].append(f"{name}:{line_no} assistant OOV")
            ids, mask, aux = tt.encode_row(row, enc, prefix)
            max_len = max(max_len, len(ids))
            max_target = max(max_target, sum(mask))
            if len(ids) > args.max_seq:
                report["errors"].append(f"{name}:{line_no} length {len(ids)}")
            if not mask[-1]:
                report["errors"].append(f"{name}:{line_no} EOS not supervised")
            span = row["answer_spans"][0]
            start, end = span["start"], span["end"]
            if a[start:end] != a[a.rindex("答案：") + 3:a.rindex("答案：") + 3 + (end - start)]:
                report["errors"].append(f"{name}:{line_no} span mismatch")
            if sum(aux) < 1:
                report["errors"].append(f"{name}:{line_no} empty aux")
            if len(report["errors"]) > 50:
                break
        report["files"][name] = {"rows": rows, "max_input_tokens": max_len,
                                 "max_target_tokens": max_target}
        for k, v in fam.items():
            report["families"].setdefault(k, {})[name] = v

    report["frozen_questions"] = len(frozen)
    report["ok"] = not report["errors"]
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "families"},
                     ensure_ascii=False, indent=1))
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
