#!/usr/bin/env python3
"""2-hop training rows with harder "无法确定" negatives.

Round 1 of the 2-hop ceiling study: data only, everything else identical to
the answer-format arm. Unknown cases now put both query names inside the
evidence as two separate components, and prefer names that share a character,
so "no path" cannot be spotted by an unfamiliar name.
"""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-multihop-pool-hard/v1"
TRAIN_NAMES = ROOT / "data/train-names.txt"
SEED = 20261207
PREFIX = "【推理】请根据已知信息回答。"
HOPS = 2


def load_names(path):
    bad = set("比大吗？。")
    names = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return [n for n in dict.fromkeys(names) if n and not (set(n) & bad)]


def reach(adj, src, dst):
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
    adj = {}
    for a, b in edges:
        adj.setdefault(a, set()).add(b)
    if reach(adj, x, y):
        return "是"
    if reach(adj, y, x):
        return "否"
    return "无法确定"


def pick_chain(rng, names, hops):
    return rng.sample(names, hops + 1)


def pick_lookalike(rng, names, anchor, taken):
    """A name sharing the first character with anchor when one exists."""
    for _ in range(200):
        cand = names[rng.randrange(len(names))]
        if cand not in taken and cand[0] == anchor[0]:
            return cand
    while True:
        cand = names[rng.randrange(len(names))]
        if cand not in taken:
            return cand


def make_problem(rng, names, unknown_rate, hops):
    if rng.random() < unknown_rate:
        first = pick_chain(rng, names, hops)
        taken = set(first)
        second = [pick_lookalike(rng, names, first[-1], taken)]
        taken.add(second[0])
        for _ in range(hops):
            nxt = pick_lookalike(rng, names, second[-1], taken)
            second.append(nxt)
            taken.add(nxt)
        edges = [(first[i], first[i + 1]) for i in range(hops)]
        edges += [(second[i], second[i + 1]) for i in range(hops)]
        qx, qy = first[0], second[-1]
        kind = "unknown"
    else:
        chain = pick_chain(rng, names, hops)
        edges = [(chain[i], chain[i + 1]) for i in range(hops)]
        if rng.random() < 0.5:
            qx, qy, kind = chain[0], chain[-1], "yes"
        else:
            qx, qy, kind = chain[-1], chain[0], "no"
    ans = answer(edges, qx, qy)
    facts = edges[:]
    rng.shuffle(facts)
    question = PREFIX + "".join(f"{a}比{b}大。" for a, b in facts) + f"{qx}比{qy}大吗？"
    entities = list(dict.fromkeys([n for e in edges for n in e] + [qx, qy]))
    return question, ans, kind, entities


def rename_question(rng, names, question, entities):
    mapping, used = {}, set(entities)
    for ent in entities:
        cand = names[rng.randrange(len(names))]
        guard = 0
        while cand in used and guard < 200:
            cand = names[rng.randrange(len(names))]
            guard += 1
        mapping[ent] = cand
        used.add(cand)
    for old, new in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
        question = question.replace(old, new)
    return question


def verify(question, ans):
    body = question[len(PREFIX):-1]
    parts = [p for p in body.split("。") if p]
    *fact_parts, query = parts
    edges = []
    for chunk in fact_parts:
        a, rest = chunk.split("比", 1)
        edges.append((a, rest[:-1]))
    x, rest = query.split("比", 1)
    y = rest[:-2]
    want = answer(edges, x, y)
    if want != ans:
        raise ValueError(f"{ans} != {want}")


def row(gid, kind, question, ans):
    return {"id": gid, "split": "train", "kind": kind, "question": question,
            "answer": ans, "group": gid,
            "messages": [{"role": "user", "content": question},
                         {"role": "assistant", "content": f"答案：{ans}。"}]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=50_000)
    ap.add_argument("--unknown-rate", type=float, default=0.40)
    args = ap.parse_args()
    if OUT.exists():
        raise SystemExit(f"exists: {OUT}")
    names = load_names(TRAIN_NAMES)
    rng = random.Random(SEED)
    OUT.mkdir(parents=True)
    rows, kinds = [], Counter()
    i = 0
    while len(rows) < args.rows:
        q, a, kind, entities = make_problem(rng, names, args.unknown_rate, HOPS)
        verify(q, a)
        gid = f"train-2hop-hard-{i:07d}"
        rows.append(row(gid, "base", q, a))
        q2 = rename_question(rng, names, q, entities)
        verify(q2, a)
        rows.append(row(gid, "rename", q2, a))
        kinds[kind] += 1
        i += 1
    h = hashlib.sha256()
    with (OUT / "train.hops2.jsonl").open("wb") as fh:
        for r in rows:
            raw = (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw)
            h.update(raw)
    man = {
        "schema": "reasoning-multihop-pool-hard-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "rows": len(rows),
        "problems": i,
        "unknown_rate": args.unknown_rate,
        "kinds": dict(kinds),
        "design": "unknown cases use two separate components and look-alike names; yes/no unchanged",
        "file_hashes": {"train.hops2.jsonl": h.hexdigest()},
    }
    (OUT / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: man[k] for k in ("rows", "problems", "kinds", "file_hashes")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
