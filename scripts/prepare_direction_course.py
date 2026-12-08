#!/usr/bin/env python3
"""Direction course: teach 是 / 否 / 无法确定 on the same facts.

Stage A: one fact.  Stage B: two-fact chain.  Stage C: six-fact chain.
Every scene emits all query classes on identical facts, sharing one group so
the trainer keeps them in the same batch. Surface forms mix 大/小 so word
order alone cannot decide the answer.
"""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/direction-course/v1"
TRAIN_NAMES = ROOT / "data/train-names.txt"
HOLD_NAMES = ROOT / "data/holdout-names.txt"
PREFIX = "【推理】请根据已知信息回答。"
SEED = 20261209


def load_names(path):
    bad = set("比大吗？。小")
    names = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return [n for n in dict.fromkeys(names) if n and not (set(n) & bad)]


def reach(edges, src, dst):
    adj = {}
    for a, b in edges:
        adj.setdefault(a, set()).add(b)
    seen, stack = {src}, [src]
    while stack:
        cur = stack.pop()
        for nxt in adj.get(cur, ()):
            if nxt == dst:
                return True
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return False


def answer(edges, x, y):
    if x == y:
        return "无法确定"
    if reach(edges, x, y):
        return "是"
    if reach(edges, y, x):
        return "否"
    return "无法确定"


SURFACE = "mixed"


def fact_text(rng, a, b):
    # a > b, expressed either way
    if SURFACE == "da" or rng.random() < 0.5:
        return f"{a}比{b}大。"
    return f"{b}比{a}小。"


def query_text(rng, x, y):
    # asks whether x > y, expressed either way
    if SURFACE == "da" or rng.random() < 0.5:
        return f"{x}比{y}大吗？"
    return f"{y}比{x}小吗？"


def scene(rng, names, hops, index, mode="full"):
    chain = rng.sample(names, hops + 1)
    edges = [(chain[i], chain[i + 1]) for i in range(hops)]
    z = rng.choice(names)
    while z in chain:
        z = rng.choice(names)
    facts = [fact_text(rng, a, b) for a, b in edges]
    rng.shuffle(facts)
    body = PREFIX + "".join(facts)
    if mode == "direct":
        pairs = [(chain[0], chain[1]), (chain[1], chain[0])]
        pairs.append((chain[0], z) if index % 2 == 0 else (z, chain[1]))
    else:
        pairs = [(chain[0], chain[-1]), (chain[-1], chain[0])]
        if hops >= 2:
            pairs.append((chain[0], chain[1]))
            pairs.append((chain[1], chain[0]))
            pairs.append((chain[0], z))
            pairs.append((z, chain[-1]))
        else:
            pairs.append((chain[0], z) if index % 2 == 0 else (z, chain[-1]))
    rows = []
    gid = f"{hops}hop-{index:07d}"
    for x, y in pairs:
        ans = answer(edges, x, y)
        q = body + query_text(rng, x, y)
        rows.append({
            "id": f"{gid}-{x}-{y}", "group": gid, "answer": ans, "question": q,
            "hops": hops,
            "messages": [{"role": "user", "content": q},
                         {"role": "assistant", "content": f"答案：{ans}。"}],
        })
    return rows


def verify(row):
    q = row["question"]
    body = q[len(PREFIX):]
    if not body.endswith("？"):
        raise ValueError(q)
    parts = [p for p in body[:-1].split("。") if p]
    *fact_parts, query = parts
    edges = []
    for chunk in fact_parts:
        if "比" not in chunk:
            raise ValueError(chunk)
        a, rest = chunk.split("比", 1)
        if rest.endswith("大"):
            edges.append((a, rest[:-1]))
        elif rest.endswith("小"):
            edges.append((rest[:-1], a))
        else:
            raise ValueError(chunk)
    if "比" not in query:
        raise ValueError(query)
    x, rest = query.split("比", 1)
    if rest.endswith("大吗"):
        px, py = x, rest[:-2]
    elif rest.endswith("小吗"):
        px, py = rest[:-2], x
    else:
        raise ValueError(query)
    want = answer(edges, px, py)
    if want != row["answer"]:
        raise ValueError(f"{row['answer']} != {want} :: {q}")


def generate(pool, scenes_n, hops, index0, mode="full"):
    rng = random.Random(SEED + hops * 1000 + index0)
    rows = []
    for i in range(scenes_n):
        rows.extend(scene(rng, pool, hops, index0 + i, mode))
    for r in rows:
        verify(r)
    return rows


def dump(path, rows):
    h = hashlib.sha256()
    with path.open("wb") as fh:
        for r in rows:
            raw = (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw)
            h.update(raw)
    return h.hexdigest()


def main():
    global SURFACE, OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-scenes", type=int, default=5_000)
    ap.add_argument("--probe-scenes", type=int, default=200)
    ap.add_argument("--surface", choices=["mixed", "da"], default="mixed")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--stages", default="A,B,C")
    args = ap.parse_args()
    SURFACE = args.surface
    OUT = Path(args.out)
    if OUT.exists():
        raise SystemExit(f"exists: {OUT}")
    wanted = set(args.stages.split(","))
    names = load_names(TRAIN_NAMES)
    hold = load_names(HOLD_NAMES)
    OUT.mkdir(parents=True)
    files = {}
    counts = {}
    answers = {}
    for stage, hops in (("A", 1), ("B0", 2), ("B", 2), ("C", 6)):
        if stage not in wanted:
            continue
        mode = "direct" if stage == "B0" else "full"
        train = generate(names, args.train_scenes, hops, 0, mode)
        files[f"train-{stage}.jsonl"] = dump(OUT / f"train-{stage}.jsonl", train)
        counts[f"train-{stage}"] = len(train)
        answers[stage] = dict(Counter(r["answer"] for r in train))
        for split, pool in (("seen", names), ("holdout", hold)):
            probe = generate(pool, args.probe_scenes, hops, 10_000_000, mode)
            files[f"probe-{stage}-{split}.jsonl"] = dump(OUT / f"probe-{stage}-{split}.jsonl", probe)
            counts[f"probe-{stage}-{split}"] = len(probe)
    man = {
        "schema": "direction-course-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "stages": {"A": "1 fact", "B": "2-fact chain", "C": "6-fact chain"},
        "counts": counts,
        "answers_train": answers,
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for k in sorted(counts):
        print(k, counts[k])


if __name__ == "__main__":
    main()
