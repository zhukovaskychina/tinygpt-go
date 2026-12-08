#!/usr/bin/env python3
"""Build the 2-6 hop rule curriculum on the frozen million-name pools.

Same name pools as rule-megapool-probe-v1 (1,000,000 train / 20,000 held-out,
disjoint). Facts are shuffled and numbered F1..Fk; the assistant target cites
the numbered facts in chain order and ends with the three-way answer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POOL_DIR = ROOT / "data/reasoning-diagnostics/rule-megapool-probe-v1"
OUT = ROOT / "data/reasoning-diagnostics/rule-multihop-v1"
PREFIX = "【推理】请根据已知信息回答。"
HOPS = (2, 3, 4, 5, 6)
SEED = 20261206
LABELS = ("是", "否", "无法确定")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_names(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build_problem(pool: list[str], k: int, rng: random.Random) -> dict:
    chain = rng.sample(pool, k + 1)
    facts = [(chain[i], chain[i + 1]) for i in range(k)]
    order = facts[:]
    rng.shuffle(order)
    pos = {edge: i + 1 for i, edge in enumerate(order)}
    label = LABELS[rng.randrange(3)]
    if label == "是":
        q = (chain[0], chain[-1])
    elif label == "否":
        q = (chain[-1], chain[0])
    else:
        used = set(chain)
        d = rng.choice(pool)
        while d in used:
            d = rng.choice(pool)
        q = (chain[0], d)
    fact_text = "".join(f"F{i + 1}：{a}比{b}大。" for i, (a, b) in enumerate(order))
    question = f"{PREFIX}{fact_text}{q[0]}比{q[1]}大吗？"
    if label == "无法确定":
        proof = "推导：无传递链；"
    else:
        steps = "；".join(
            f"F{pos[(chain[i], chain[i + 1])]}得{chain[i]}比{chain[i + 1]}大" for i in range(k)
        )
        proof = f"推导：{steps}；"
    return {
        "kind": label,
        "length": k,
        "question": question,
        "answer": label,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": f"{proof}答案：{label}。"},
        ],
    }


def emit(rows: list[dict] | None, handle, split: str, k: int, idx: int, rng: random.Random,
         pool: list[str]) -> dict:
    row = build_problem(pool, k, rng)
    out = {
        "id": f"{split}-hops{k}-{idx:05d}",
        "split": split,
        "kind": row["kind"],
        "length": row["length"],
        "question": row["question"],
        "answer": row["answer"],
        "group": f"{split}-hops{k}-{idx:05d}",
        "messages": row["messages"],
    }
    if rows is not None:
        rows.append(out)
    if handle is not None:
        handle.write(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows-per-hop", type=int, default=50_000)
    ap.add_argument("--probe-per-hop", type=int, default=2_000)
    ap.add_argument("--hops", type=str, default="2,3,4,5,6")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--smoke", type=int, default=0, help="build only N rows per hop into a scratch dir")
    args = ap.parse_args()

    hops = tuple(int(x) for x in args.hops.split(","))
    out = args.out
    if args.smoke:
        rows_per_hop = args.smoke
        probe = max(3, args.smoke // 10)
    else:
        rows_per_hop = args.rows_per_hop
        probe = args.probe_per_hop
    if out.exists():
        raise FileExistsError(f"preserving frozen package: {out}")
    if not POOL_DIR.exists():
        raise FileNotFoundError(POOL_DIR)

    train_pool = load_names(POOL_DIR / "train-names.txt")
    holdout_pool = load_names(POOL_DIR / "holdout-names.txt")
    if len(train_pool) != 1_000_000 or len(holdout_pool) != 20_000:
        raise ValueError(f"unexpected pool sizes {len(train_pool)}/{len(holdout_pool)}")
    if set(train_pool) & set(holdout_pool):
        raise ValueError("train/held-out name pools overlap")

    rng = random.Random(SEED)
    out.mkdir(parents=True)
    files: dict[str, str] = {}
    counts: dict[str, dict] = {}
    mixed_path = out / "train.mixed.jsonl"
    mixed = mixed_path.open("w", encoding="utf-8", newline="\n")
    for k in hops:
        path = out / f"train.hops{k}.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            label_count = {lbl: 0 for lbl in LABELS}
            for i in range(rows_per_hop):
                row = emit(None, fh, "train", k, i, rng, train_pool)
                mixed.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                label_count[row["answer"]] += 1
        counts[path.name] = label_count
        for name, split, pool, n in (
            (f"probe.train.hops{k}.jsonl", "probe-train", train_pool, probe),
            (f"probe.holdout.hops{k}.jsonl", "probe-holdout", holdout_pool, probe),
        ):
            rows = []
            for i in range(n):
                emit(rows, None, split, k, i, rng, pool)
            raw = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows).encode()
            (out / name).write_bytes(raw)
            files[name] = sha(raw)
            counts[name] = {lbl: sum(1 for r in rows if r["answer"] == lbl) for lbl in LABELS}
    mixed.close()
    files[mixed_path.name] = sha(mixed_path.read_bytes())
    for path in out.glob("train.hops*.jsonl"):
        files[path.name] = sha(path.read_bytes())

    manifest = {
        "schema": "rule-multihop-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "prefix": PREFIX,
        "pools": {
            "source": "rule-megapool-probe-v1",
            "train_names": len(train_pool),
            "heldout_names": len(holdout_pool),
            "train_names_sha256": sha((POOL_DIR / "train-names.txt").read_bytes()),
            "heldout_names_sha256": sha((POOL_DIR / "holdout-names.txt").read_bytes()),
        },
        "design": {
            "hops": list(hops),
            "rows_per_hop": rows_per_hop,
            "probe_per_hop": probe,
            "facts_shuffled": True,
            "distractors": False,
            "target": "推导：F{i}得A比B大；…；答案：是三分类。",
        },
        "counts": counts,
        "file_hashes": files,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(out), "hops": list(hops), "rows_per_hop": rows_per_hop, "probe": probe}, ensure_ascii=False))
    for k in hops:
        row = json.loads((out / f"train.hops{k}.jsonl").read_text(encoding="utf-8").splitlines()[0])
        print(k, "|", row["question"])
        print("  =>", row["messages"][1]["content"])


if __name__ == "__main__":
    main()
