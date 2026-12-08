#!/usr/bin/env python3
"""Random-DAG direction course, matching the official two-hop panel's shape.

Each scene: 6 facts over 9-14 names forming a random DAG (branches, multiple
paths, several components). Queries cover distance-1, distance-2, reversed
directions, and pairs that exist in the evidence but are not connected.
Classes are balanced 2/2/2 per scene; 大/小 surface forms are mixed.
"""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/dag-course/v1"
TRAIN_NAMES = ROOT / "data/train-names.txt"
HOLD_NAMES = ROOT / "data/holdout-names.txt"
PREFIX = "【推理】请根据已知信息回答。"
SEED = 20261210
EDGES = 6


def load_names(path):
    bad = set("比大吗？。小")
    names = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return [n for n in dict.fromkeys(names) if n and not (set(n) & bad)]


def tree_edges(rng, nodes):
    order = nodes[:]
    rng.shuffle(order)
    return [(order[rng.randrange(i)], order[i]) for i in range(1, len(order))]


def build_dag(rng, names):
    """Match the official panel: 9 names / 6 facts / 3 components (96%), and
    12 names / 9 facts / 3 components (4%). Each component is a random tree,
    so every name appears in the evidence."""
    big = rng.random() < 0.04
    sizes = (7, 2, 3) if big else (5, 2, 2)
    chosen = rng.sample(names, sum(sizes))
    comp1 = chosen[:sizes[0]]
    comp2 = chosen[sizes[0]:sizes[0] + sizes[1]]
    comp3 = chosen[sizes[0] + sizes[1]:]
    e1 = tree_edges(rng, comp1)
    edges = e1 + tree_edges(rng, comp2) + tree_edges(rng, comp3)
    children = {}
    for a, b in e1:
        children.setdefault(a, []).append(b)
    dist2 = [(a, c) for a in children for b in children[a] for c in children.get(b, [])]
    if not dist2 or not e1:
        return None
    return edges, e1, dist2, comp1, comp2


def reach(edges, src):
    adj = {}
    for a, b in edges:
        adj.setdefault(a, set()).add(b)
    seen, stack = {src}, [src]
    while stack:
        cur = stack.pop()
        for nxt in adj.get(cur, ()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def answer(edges, x, y):
    if x == y:
        return "无法确定"
    if y in reach(edges, x):
        return "是"
    if x in reach(edges, y):
        return "否"
    return "无法确定"


def fact_text(rng, a, b):
    return f"{a}比{b}大。" if rng.random() < 0.5 else f"{b}比{a}小。"


def query_text(rng, x, y):
    return f"{x}比{y}大吗？" if rng.random() < 0.5 else f"{y}比{x}小吗？"


def sample_queries(rng, edges):
    nodes = {n for e in edges for n in e}
    dist2 = []
    for a in nodes:
        for b in reach(edges, a):
            if b == a:
                continue
            for c in reach(edges, b):
                if c != b and c != a and c not in reach(edges, a):
                    dist2.append((a, c))
    direct = edges[:]
    rng.shuffle(direct)
    rng.shuffle(dist2)
    disconnected = []
    node_list = list(nodes)
    rng.shuffle(node_list)
    for i, a in enumerate(node_list):
        for b in node_list[i + 1:]:
            if b in reach(edges, a) or a in reach(edges, b):
                continue
            disconnected.append((a, b))
            if len(disconnected) >= 6:
                break
        if len(disconnected) >= 6:
            break
    if not dist2 or not direct or not disconnected:
        return None
    q = []
    a, b = direct[0]
    q.append((a, b))                      # 是
    q.append((b, a))                      # 否
    a, b = dist2[0]
    q.append((a, b))                      # 是 (distance 2)
    q.append((b, a))                      # 否 (distance 2)
    a, b = disjoint_pair(rng, edges, disconnected)
    q.append((a, b))                      # 无法确定
    q.append((b, a))                      # 无法确定
    return q


def disjoint_pair(rng, edges, disconnected):
    choices = disconnected[:]
    rng.shuffle(choices)
    return choices[0]


def scene(rng, names, index):
    for _ in range(50):
        built = build_dag(rng, names)
        if built is None:
            continue
        edges, e1, dist2, comp1, comp2 = built
        direct = rng.choice(e1)
        d2 = rng.choice(dist2)
        qs = [
            (direct[0], direct[1]),   # direct, 是
            (direct[1], direct[0]),   # direct reversed, 否
            (d2[0], d2[1]),           # distance 2, 是
            (d2[1], d2[0]),           # distance 2 reversed, 否
            (comp1[0], comp2[0]),     # separate component, 无法确定
            (comp2[0], comp1[0]),     # separate component, 无法确定
        ]
        facts = [fact_text(rng, a, b) for a, b in edges]
        rng.shuffle(facts)
        body = PREFIX + "".join(facts)
        rows = []
        gid = f"dag-{index:07d}"
        for x, y in qs:
            ans = answer(edges, x, y)
            q = body + query_text(rng, x, y)
            rows.append({"id": f"{gid}-{x}-{y}", "group": gid, "answer": ans,
                         "question": q, "edges": len(edges),
                         "messages": [{"role": "user", "content": q},
                                      {"role": "assistant", "content": f"答案：{ans}。"}]})
        return rows
    raise RuntimeError("could not build a valid scene")


def verify(row):
    q = row["question"]
    body = q[len(PREFIX):]
    if not body.endswith("？"):
        raise ValueError(q)
    parts = [p for p in body[:-1].split("。") if p]
    *fact_parts, query = parts
    edges = []
    for chunk in fact_parts:
        a, rest = chunk.split("比", 1)
        if rest.endswith("大"):
            edges.append((a, rest[:-1]))
        elif rest.endswith("小"):
            edges.append((rest[:-1], a))
        else:
            raise ValueError(chunk)
    x, rest = query.split("比", 1)
    if rest.endswith("大吗"):
        px, py = x, rest[:-2]
    elif rest.endswith("小吗"):
        px, py = rest[:-2], x
    else:
        raise ValueError(query)
    if answer(edges, px, py) != row["answer"]:
        raise ValueError(f"answer mismatch: {row['answer']} :: {q}")


def generate(pool, scenes_n, index0):
    rng = random.Random(SEED + index0)
    rows = []
    for i in range(scenes_n):
        rows.extend(scene(rng, pool, index0 + i))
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


def stats(rows):
    return {
        "rows": len(rows),
        "answers": dict(Counter(r["answer"] for r in rows)),
        "edges": dict(Counter(len(r["question"][len(PREFIX):].split("。")) - 2 for r in rows)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-scenes", type=int, default=200_000)
    ap.add_argument("--probe-scenes", type=int, default=300)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    names = load_names(TRAIN_NAMES)
    hold = load_names(HOLD_NAMES)
    out.mkdir(parents=True)
    train = generate(names, args.train_scenes, 0)
    files = {"train.jsonl": dump(out / "train.jsonl", train)}
    counts = {"train": len(train)}
    answers = {"train": dict(Counter(r["answer"] for r in train))}
    for split, pool in (("seen", names), ("holdout", hold)):
        probe = generate(pool, args.probe_scenes, 10_000_000)
        files[f"probe-{split}.jsonl"] = dump(out / f"probe-{split}.jsonl", probe)
        counts[f"probe-{split}"] = len(probe)
    man = {
        "schema": "dag-course-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "edges_per_scene": EDGES,
        "counts": counts,
        "answers_train": answers,
        "design": "random DAG topologies, 6 facts, distance-1/2 and unconnected queries, mixed 大/小",
        "file_hashes": files,
    }
    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": counts, "answers": answers["train"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
