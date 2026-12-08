#!/usr/bin/env python3
"""Training data mirroring prepare_open_rewire.py's scene construction.

Per scene: three independent chains, h edges each (h=2 for 96%, h=3 for 4%).
All six facts are shuffled; 大/小 predicates alternate and are then shuffled;
every name in a scene has the same length (2/3/4). Queries are the six the
official panel uses:

    (a head, a tail) 是      (a tail, a head) 否
    (a head, b tail) 无法确定 (b tail, a head) 无法确定
    (c head, c tail) 是      (c tail, c head) 否

The per-scene query surface (大 or 小) is fixed, as in the official generator.
"""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/official-shape/v2"
TRAIN_NAMES = ROOT / "data/train-names.txt"
HOLD_NAMES = ROOT / "data/holdout-names.txt"
PREFIX = "【推理】请根据已知信息回答。"
SEED = 20261212


def load_pools(path):
    bad = set("比大吗？。小")
    pools = {2: [], 3: [], 4: []}
    seen = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        n = line.strip()
        if not n or n in seen or set(n) & bad or len(n) not in pools:
            continue
        seen.add(n)
        pools[len(n)].append(n)
    return pools


def comp(u, v, flip):
    return f"{v}比{u}小" if flip else f"{u}比{v}大"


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
    if y in reach(edges, x):
        return "是"
    if x in reach(edges, y):
        return "否"
    return "无法确定"


def scene(rng, pools, index):
    h = 3 if rng.random() < 0.04 else 2
    usable = [L for L in (2, 3, 4) if len(pools[L]) >= 3 * (h + 1)]
    length = rng.choice(usable)
    ns = rng.sample(pools[length], 3 * (h + 1))
    nodes = [ns[k * (h + 1):(k + 1) * (h + 1)] for k in range(3)]
    a, b, c = nodes
    chain = [(p[i], p[i + 1]) for p in nodes for i in range(h)]
    order = list(range(len(chain)))
    rng.shuffle(order)
    small = [(u + index) % 2 for u in range(len(chain))]
    rng.shuffle(small)
    surface = rng.randrange(2)
    queries = [
        (a[0], a[-1]), (a[-1], a[0]),
        (a[0], b[-1]), (b[-1], a[0]),
        (c[0], c[-1]), (c[-1], c[0]),
    ]
    facts = "".join(comp(*chain[k], small[k]) + "。" for k in order)
    rows = []
    gid = f"off-{index:07d}"
    for x, y in queries:
        ans = answer(chain, x, y)
        q = PREFIX + facts + comp(x, y, surface) + "吗？"
        rows.append({"id": f"{gid}-{x}-{y}", "group": gid, "answer": ans,
                     "question": q, "hops": h, "name_len": length,
                     "messages": [{"role": "user", "content": q},
                                  {"role": "assistant", "content": f"答案：{ans}。"}]})
    return rows


def verify(row):
    body = row["question"][len(PREFIX):]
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
        raise ValueError(f"{row['answer']} :: {row['question']}")


def generate(pools, scenes_n, index0):
    rng = random.Random(SEED + index0)
    rows = []
    for i in range(scenes_n):
        rows.extend(scene(rng, pools, index0 + i))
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-scenes", type=int, default=200_000)
    ap.add_argument("--probe-scenes", type=int, default=300)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    pools = load_pools(TRAIN_NAMES)
    hold = load_pools(HOLD_NAMES)
    out.mkdir(parents=True)
    train = generate(pools, args.train_scenes, 0)
    files = {"train.jsonl": dump(out / "train.jsonl", train)}
    counts = {"train": len(train)}
    for split, pool in (("seen", pools), ("holdout", hold)):
        probe = generate(pool, args.probe_scenes, 10_000_000)
        files[f"probe-{split}.jsonl"] = dump(out / f"probe-{split}.jsonl", probe)
        counts[f"probe-{split}"] = len(probe)
    man = {
        "schema": "official-shape-v2",
        "status": "frozen-before-training",
        "seed": SEED,
        "counts": counts,
        "answers_train": dict(Counter(r["answer"] for r in train)),
        "lengths": dict(Counter(r["name_len"] for r in train)),
        "design": "3 chains of 3 (96%) or 4 (4%); facts fully shuffled; alternating predicates; equal-length names; six official query shapes including both unknown directions",
        "file_hashes": files,
    }
    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": counts, "answers": man["answers_train"], "lengths": man["lengths"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
