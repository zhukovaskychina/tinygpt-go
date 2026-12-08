#!/usr/bin/env python3
"""Read-only audit of the P1 corpus (cot/essay/chat) against retention eval."""
from __future__ import annotations

import argparse
import collections
import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "data/p1-aligned-20261206/v1"
EVAL = ROOT / "data/generalization-7m/v1"
TAG = re.compile(r"^【[^】]{1,4}】")


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text.strip())


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def rubric(text: str) -> bool:
    n = len(text.strip())
    return 40 <= n <= 900 and len(re.findall(r"[。！？]", text)) >= 5 and len(set(text)) >= 80


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--p1", default=str(P1))
    ap.add_argument("--eval", default=str(EVAL))
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    p1, ev = Path(args.p1), Path(args.eval)

    eval_rows = {a: load(ev / f"{a}.generalization.jsonl") for a in ("cot", "essay", "chat")}
    eval_q = {a: {norm(TAG.sub("", r["messages"][0]["content"])) for r in rows}
              for a, rows in eval_rows.items()}
    eval_pairs = {a: {(norm(TAG.sub("", r["messages"][0]["content"])),
                       norm(r["messages"][-1]["content"])) for r in rows}
                  for a, rows in eval_rows.items() if a == "essay"}

    report = {}
    for ability in ("cot", "essay", "chat"):
        for split in ("train", "dev"):
            rows = load(p1 / f"{ability}.{split}.jsonl")
            fam = collections.Counter(r["metadata"]["family"] for r in rows)
            labels = collections.Counter()
            questions, pairs = set(), set()
            overlap = bad = 0
            chars, turns = [], []
            proof = prefix = single = equal = full_prompt = title_prompt = 0
            for r in rows:
                msgs = r["messages"]
                if not msgs or len(msgs) % 2:
                    bad += 1
                    continue
                for i, m in enumerate(msgs):
                    if m["role"] != ("user" if i % 2 == 0 else "assistant") or "\n" in m["content"]:
                        bad += 1
                for s in r["answer_spans"]:
                    c = msgs[s["message_index"]]["content"]
                    if not 0 <= s["start"] < s["end"] <= len(c):
                        bad += 1
                q = norm(TAG.sub("", msgs[0]["content"]))
                a = msgs[-1]["content"]
                questions.add(q)
                pairs.add((q, norm(a)))
                if ability == "essay":
                    if (q, norm(a)) in eval_pairs["essay"]:
                        overlap += 1
                    chars.append(len(a.strip()))
                    full_prompt += int("写一篇作文" in q)
                    title_prompt += int("为题" in q)
                else:
                    overlap += int(q in eval_q[ability])
                if ability == "cot":
                    proof += int(a.startswith("推导：") and "答案：" in a)
                    prefix += int(a.startswith("推导："))
                    m = re.search(r"答案：([^。]+)", a)
                    if m:
                        labels[m[1]] += 1
                if ability == "chat":
                    turns.append(sum(1 for m in msgs if m["role"] == "user"))
                    single += int(turns[-1] == 1)
                    equal += int(a.startswith("等于"))
                    label = a
                    labels["persona" if any(w in a for w in ("乌拉尔的野兔", "上海", "三年级",
                                                              "zhukovasky")) else
                           "math" if a.startswith("等于") else "other"] += 1
            entry = {
                "rows": len(rows), "unique_questions": len(questions),
                "unique_pairs": len(pairs), "invalid_rows": bad,
                "eval_overlap": overlap, "families": dict(fam), "labels": dict(labels),
            }
            if ability == "cot":
                entry.update({"proof_rows": proof, "answer_prefix_rows": prefix})
            if ability == "essay":
                entry.update({"chars_min": min(chars), "chars_median": statistics.median(chars),
                              "chars_max": max(chars),
                              "rubric_pass": sum(1 for c in
                                                 (r["messages"][-1]["content"] for r in rows)
                                                 if rubric(c)),
                              "full_prompt": full_prompt, "title_prompt": title_prompt})
            if ability == "chat":
                entry.update({"single_turn": single, "equal_style": equal,
                              "max_turns": max(turns)})
            report[f"{ability}.{split}"] = entry
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8")


if __name__ == "__main__":
    main()
