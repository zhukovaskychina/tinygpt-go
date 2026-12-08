#!/usr/bin/env python3
"""Read-only audit of the P0 corpus against the six-ability retention eval.

Reports family/label coverage, exact-question overlap, answer-span validity and
supervised character volume. Writes JSON when --out is given.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "data/generalization-7m/v1"
P0 = ROOT / "data/p0-aligned-20261206/v1"


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text)


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--p0", default=str(P0))
    ap.add_argument("--eval", default=str(EVAL))
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    p0, ev = Path(args.p0), Path(args.eval)

    eval_q = {}
    for ability in ("math", "reasoning", "tools"):
        questions = set()
        for row in load(ev / f"{ability}.generalization.jsonl"):
            if row["messages"][0]["role"] == "user":
                questions.add(norm(re.sub(r"^【[^】]{1,4}】", "", row["messages"][0]["content"])))
        eval_q[ability] = questions

    report = {}
    for ability in ("math", "reasoning", "tools"):
        for split in ("train", "dev"):
            path = p0 / f"{ability}.{split}.jsonl"
            rows = load(path)
            fam = collections.Counter(r["metadata"]["family"] for r in rows)
            labels = collections.Counter()
            chars = 0
            overlap = 0
            bad = 0
            dup = 0
            seen = set()
            for r in rows:
                msgs = r["messages"]
                if not msgs or len(msgs) % 2:
                    bad += 1
                    continue
                for i, m in enumerate(msgs):
                    if m["role"] != ("user" if i % 2 == 0 else "assistant") or "\n" in m["content"]:
                        bad += 1
                    if m["role"] == "assistant":
                        chars += len(m["content"])
                for s in r["answer_spans"]:
                    c = msgs[s["message_index"]]["content"]
                    if not 0 <= s["start"] < s["end"] <= len(c):
                        bad += 1
                q = norm(msgs[0]["content"])
                family = r["metadata"]["family"]
                numeric = ability != "tools" or family in ("add-large", "mul-large")
                if numeric and q in eval_q[ability]:
                    overlap += 1
                if q in seen:
                    dup += 1
                seen.add(q)
                m = re.search(r"答案：([^。；]*)", msgs[-1]["content"])
                if m:
                    labels[m[1]] += 1
            report[f"{ability}.{split}"] = {
                "rows": len(rows), "unique_questions": len(seen),
                "assistant_chars": chars, "invalid_rows": bad,
                "duplicate_questions": dup,
                "eval_question_overlap": overlap,
                "families": dict(fam),
                "labels": dict(labels) if len(labels) <= 20 else
                          {k: v for k, v in labels.items() if k in
                           ("是", "否", "无法确定", "大于", "小于", "等于")},
            }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8")


if __name__ == "__main__":
    main()
