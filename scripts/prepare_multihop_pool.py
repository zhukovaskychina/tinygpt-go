#!/usr/bin/env python3
"""Multi-hop transitivity data on the megapool name lists.

Same schema as rule-megapool-probe-v1: 【推理】 prompt, 3-class answer,
base + rename views sharing a group. Facts are shuffled so position cannot
stand in for the relation.

Chain lengths 2-9; per length 50k rows train, 2k eval problems on seen names
and 2k on held-out names.
"""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-multihop-pool/v1"
TRAIN_NAMES = ROOT / "data/train-names.txt"
HOLDOUT_NAMES = ROOT / "data/holdout-names.txt"
SEED = 20261206
PREFIX = "【推理】请根据已知信息回答。"
LENS = (2, 3, 4, 5, 6, 7, 8, 9)


def load_names(path):
    bad = set("比大吗？。")
    names = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return [n for n in dict.fromkeys(names) if n and not (set(n) & bad)]


def answer_for(facts, x, y):
    adj = {}
    for a, b in facts:
        adj.setdefault(a, set()).add(b)

    def reach(src, dst):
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

    if x == y:
        return "无法确定"
    if reach(x, y):
        return "是"
    if reach(y, x):
        return "否"
    return "无法确定"


def render(facts, qx, qy):
    return PREFIX + "".join(f"{a}比{b}大。" for a, b in facts) + f"{qx}比{qy}大吗？"


def make_problem(rng, pool, hops):
    sampled = rng.sample(pool, hops + 2)
    people = sampled[:-1]
    facts = [(people[i], people[i + 1]) for i in range(hops)]
    x, y = people[0], people[-1]
    pick = rng.random()
    if pick < 1 / 3:
        qx, qy = x, y
    elif pick < 2 / 3:
        qx, qy = y, x
    else:
        qx, qy = x, sampled[-1]
    ans = answer_for(facts, qx, qy)
    rng.shuffle(facts)
    question = render(facts, qx, qy)
    return {"people": people, "facts": facts, "qx": qx, "qy": qy, "ans": ans, "question": question}


def rename_problem(rng, prob, pool):
    old_names = list(dict.fromkeys(prob["people"] + [prob["qx"], prob["qy"]]))
    if len(pool) < 2 * len(old_names):
        raise ValueError("not enough distinct names for disjoint base and rename views")
    unavailable = set(old_names)
    mapping = {}
    for p in old_names:
        cand = rng.choice(pool)
        while cand in unavailable:
            cand = rng.choice(pool)
        mapping[p] = cand
        unavailable.add(cand)
    facts = [(mapping[a], mapping[b]) for a, b in prob["facts"]]
    return render(facts, mapping[prob["qx"]], mapping[prob["qy"]]), mapping


def row(prefix_id, split, kind, question, ans, group):
    return {
        "id": f"{prefix_id}-{kind}", "split": split, "kind": kind,
        "question": question, "answer": ans, "group": group,
        "messages": [{"role": "user", "content": question},
                     {"role": "assistant", "content": f"答案：{ans}。"}],
    }


def verify(question, ans):
    body = question[len(PREFIX):]
    if not body.endswith("？"):
        raise ValueError(f"bad question {question}")
    parts = [p for p in body[:-1].split("。") if p]
    *fact_parts, query = parts
    facts = []
    for chunk in fact_parts:
        if not chunk.endswith("大") or "比" not in chunk:
            raise ValueError(f"bad fact {chunk}")
        a, rest = chunk.split("比", 1)
        facts.append((a, rest[:-1]))
    if not query.endswith("大吗") or "比" not in query:
        raise ValueError(f"bad query {query}")
    x, rest = query.split("比", 1)
    y = rest[:-2]
    want = answer_for(facts, x, y)
    if want != ans:
        raise ValueError(f"answer {ans} != {want}")


def emit(rng, pool, split, hops, rows_target, exposed=None):
    for i in range(rows_target // 2):
        prob = make_problem(rng, pool, hops)
        verify(prob["question"], prob["ans"])
        gid = f"{split}-{hops}hop-{hops * 10_000_000 + i:07d}"
        q2, mapping = rename_problem(rng, prob, pool)
        verify(q2, prob["ans"])
        if exposed is not None:
            exposed.update(mapping)
            exposed.update(mapping.values())
        yield row(gid, split, "base", prob["question"], prob["ans"], gid)
        yield row(gid, split, "rename", q2, prob["ans"], gid)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-rows-per-hop", type=int, default=50_000)
    ap.add_argument("--eval-problems", type=int, default=2_000)
    ap.add_argument("--hops", default=",".join(str(h) for h in LENS))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    out = Path(args.out)
    lens = [int(x) for x in args.hops.split(",")]
    if not lens or len(set(lens)) != len(lens) or any(h not in LENS for h in lens):
        ap.error("--hops must contain distinct hop lengths from 2 through 9")
    if args.train_rows_per_hop < 2 or args.train_rows_per_hop % 2 or args.eval_problems < 1:
        ap.error("training rows must be positive and even; evaluation problems must be positive")
    if out.exists():
        raise SystemExit(f"exists: {out}")
    train_names = load_names(TRAIN_NAMES)
    hold_names = load_names(HOLDOUT_NAMES)
    if set(train_names) & set(hold_names):
        raise SystemExit("name pools overlap")
    rng = random.Random(args.seed)
    out.mkdir(parents=True)
    exposed = set()
    labels = Counter()
    files = {}
    counts = {}

    def dump(split, filename, pool, rows_per_hop):
        h = hashlib.sha256()
        count = 0
        with (out / filename).open("xb") as fh:
            for hops in lens:
                rows = emit(rng, pool, split, hops, rows_per_hop, exposed if split == "train" else None)
                for r in rows:
                    raw = (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                    fh.write(raw)
                    h.update(raw)
                    count += 1
                    if split == "train":
                        labels[r["answer"]] += 1
        files[filename] = h.hexdigest()
        counts[Path(filename).stem.replace("-", "_")] = count

    dump("train", "train.jsonl", train_names, args.train_rows_per_hop)
    seen_pool = [name for name in train_names if name in exposed]
    dump("seen", "eval-seen.jsonl", seen_pool, args.eval_problems * 2)
    dump("holdout", "eval-holdout.jsonl", hold_names, args.eval_problems * 2)
    man = {
        "schema": "reasoning-multihop-pool-v2",
        "status": "frozen-before-training",
        "seed": args.seed,
        "source_hashes": {str(path.name): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in (TRAIN_NAMES, HOLDOUT_NAMES, Path(__file__))},
        "pools": {"train_names": len(train_names), "holdout_names": len(hold_names)},
        "exposed_train_names": len(seen_pool),
        "eval_seen_pool": "names occurring in training facts or queries, in source-list order",
        "hop_lengths": list(lens),
        "counts": counts,
        "views": "base + rename per problem (eval files also carry both)",
        "answers": dict(labels),
        "facts": "shuffled",
        "prompt": PREFIX,
        "file_hashes": files,
    }
    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: man[k] for k in ("pools", "counts", "answers", "file_hashes")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
