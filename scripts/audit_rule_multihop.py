#!/usr/bin/env python3
"""Independent checker for the 2-6 hop rule curriculum.

Re-derives the closure from the facts in every question and verifies the label,
the cited proof steps and the train/held-out name isolation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


def parse_question(question: str) -> tuple[list[tuple[int, str, str]], str, str]:
    body = question.split("回答。", 1)[1]
    facts_body, query = body.rsplit("。", 1)
    facts = []
    for i, part in enumerate(facts_body.split("。")):
        ref, rest = part.split("：", 1)
        if ref != f"F{i + 1}":
            raise ValueError(f"bad fact ref {ref} at {i}")
        if not rest.endswith("大"):
            raise ValueError(f"bad fact tail {rest}")
        left, right = rest[:-1].split("比", 1)
        facts.append((i + 1, left, right))
    if not query.endswith("吗？"):
        raise ValueError(f"bad query {query}")
    q_body = query[:-2]
    if not q_body.endswith("大"):
        raise ValueError(f"bad query tail {query}")
    qa, qb = q_body[:-1].split("比", 1)
    return facts, qa, qb


def closure(facts: list[tuple[int, str, str]]) -> dict[str, set[str]]:
    graph: dict[str, set[str]] = defaultdict(set)
    for _, a, b in facts:
        graph[a].add(b)
    reach: dict[str, set[str]] = {}

    def walk(node: str) -> set[str]:
        if node in reach:
            return reach[node]
        seen: set[str] = set()
        for nxt in graph.get(node, ()):
            seen.add(nxt)
            seen |= walk(nxt)
        reach[node] = seen
        return seen

    for _, a, _ in facts:
        walk(a)
    return reach


def parse_target(target: str) -> tuple[list[tuple[int, str, str]], str]:
    if not target.startswith("推导：") or "答案：" not in target:
        raise ValueError(f"bad target {target}")
    proof, answer = target.split("推导：", 1)[1].split("答案：", 1)
    answer = answer.rstrip("。")
    if proof == "无传递链；":
        return [], answer
    steps = []
    for part in proof.rstrip("；").split("；"):
        ref, rest = part.split("得", 1)
        if not ref.startswith("F"):
            raise ValueError(f"bad step ref {part}")
        left, right = rest[:-1].split("比", 1)
        if not rest.endswith("大"):
            raise ValueError(f"bad step {part}")
        steps.append((int(ref[1:]), left, right))
    return steps, answer


def check_row(row: dict) -> str:
    facts, qa, qb = parse_question(row["question"])
    k = row["length"]
    if len(facts) != k:
        raise ValueError(f"{row['id']}: {len(facts)} facts for length {k}")
    if len({a for _, a, _ in facts} | {b for _, _, b in facts}) != k + 1:
        raise ValueError(f"{row['id']}: not a simple chain")
    reach = closure(facts)
    if qb in reach.get(qa, set()):
        expected = "是"
    elif qa in reach.get(qb, set()):
        expected = "否"
    else:
        expected = "无法确定"
    if row["answer"] != expected:
        raise ValueError(f"{row['id']}: answer {row['answer']} != closure {expected}")
    steps, answer = parse_target(row["messages"][1]["content"])
    if answer != row["answer"]:
        raise ValueError(f"{row['id']}: target answer {answer} != {row['answer']}")
    if expected == "无法确定":
        if steps:
            raise ValueError(f"{row['id']}: proof for unknown label")
        return expected
    fact_by_ref = {i: (a, b) for i, a, b in facts}
    for ref, a, b in steps:
        if fact_by_ref[ref] != (a, b):
            raise ValueError(f"{row['id']}: step F{ref} does not match fact")
    if expected == "是":
        src, dst = qa, qb
    else:
        src, dst = qb, qa
    if steps[0][1] != src or steps[-1][2] != dst:
        raise ValueError(f"{row['id']}: proof endpoints {steps[0][1]}..{steps[-1][2]} != {src}..{dst}")
    for (_, _, prev_dst), (_, next_src, _) in zip(steps, steps[1:]):
        if prev_dst != next_src:
            raise ValueError(f"{row['id']}: proof chain break")
    if len(steps) != k:
        raise ValueError(f"{row['id']}: {len(steps)} proof steps for {k} hops")
    return expected


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    args = ap.parse_args()
    manifest = json.loads((args.dir / "manifest.json").read_text(encoding="utf-8"))
    hashes_ok = True
    for name, want in manifest["file_hashes"].items():
        got = hashlib.sha256((args.dir / name).read_bytes()).hexdigest()
        if got != want:
            hashes_ok = False
            print(f"HASH MISMATCH {name}: {got} != {want}")
    label_counts = Counter()
    split_counts = Counter()
    lengths = Counter()
    total = 0
    names_by_split: dict[str, set[str]] = defaultdict(set)
    for path in sorted(args.dir.glob("*.jsonl")):
        split = path.name
        questions = set()
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            total += 1
            split_counts[split] += 1
            label_counts[(split, row["answer"])] += 1
            lengths[(split, row["length"])] += 1
            if row["question"] in questions:
                raise ValueError(f"duplicate question: {row['question']}")
            questions.add(row["question"])
            if not split.startswith("probe.holdout"):
                check_row(row)
            else:
                check_row(row)
            facts, qa, qb = parse_question(row["question"])
            for _, a, b in facts:
                names_by_split[split].update({a, b})
            names_by_split[split].update({qa, qb})
    train_names = set()
    holdout_names = set()
    for split, names in names_by_split.items():
        if split.startswith("probe.holdout"):
            holdout_names |= names
        else:
            train_names |= names
    overlap = train_names & holdout_names
    pool_dir = Path(__file__).resolve().parents[1] / "data/reasoning-diagnostics/rule-megapool-probe-v1"
    pool_train = {x.strip() for x in (pool_dir / "train-names.txt").read_text(encoding="utf-8").splitlines() if x.strip()}
    pool_holdout = {x.strip() for x in (pool_dir / "holdout-names.txt").read_text(encoding="utf-8").splitlines() if x.strip()}
    leak_holdout = holdout_names - pool_holdout
    leak_train = train_names - pool_train
    print(json.dumps({
        "rows": total,
        "rows_by_split": dict(sorted(split_counts.items())),
        "label_counts": {f"{s}|{l}": c for (s, l), c in sorted(label_counts.items())},
        "hashes_ok": hashes_ok,
        "train_names_seen": len(train_names),
        "holdout_names_seen": len(holdout_names),
        "overlap": len(overlap),
        "holdout_outside_pool": len(leak_holdout),
        "train_outside_pool": len(leak_train),
        "lengths": {f"{s}|{l}": c for (s, l), c in sorted(lengths.items())},
    }, ensure_ascii=False))
    if overlap:
        raise ValueError(f"{len(overlap)} names leak across train/held-out")
    if leak_holdout or leak_train:
        raise ValueError(f"names outside declared pools: holdout {len(leak_holdout)}, train {len(leak_train)}")
    if not hashes_ok:
        raise ValueError("manifest hashes do not match files")


if __name__ == "__main__":
    main()
