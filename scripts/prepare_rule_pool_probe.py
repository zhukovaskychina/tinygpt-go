#!/usr/bin/env python3
"""Large-name-pool two-hop rule probe.

Training uses 1,000 names, never repeating most of them often; held-out tests
use 200 names that never appear in training. Each training problem has base,
rename and counterfactual views; facts are shuffled per row.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/rule-pool-probe-v1"
POOL_FILE = ROOT / "data/reasoning-diagnostics/name-pool-scaling-v2/train.pool3200.jsonl"
SEED = 20261203
PREFIX = "【推理】请根据已知信息回答。"
TRAIN_PROBLEMS = 5000
HELDOUT_PROBLEMS = 1000
TRAIN_NAMES = 1000
HELDOUT_NAMES = 200


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def load_pool() -> list[str]:
    names: set[str] = set()
    for line in POOL_FILE.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        q = json.loads(line)["question"]
        body = q.split("。")
        for part in body:
            if "比" in part:
                left, rest = part.split("比", 1)
                right = rest[:-1] if rest.endswith("大") else rest
                names.add(left)
                if len(right) == 2:
                    names.add(right)
    return sorted(n for n in names if len(n) == 2)


def facts_for(a: str, b: str, c: str) -> list[str]:
    return [f"{a}比{b}大。", f"{b}比{c}大。"]


def query_for(a: str, b: str, c: str, d: str, label: str) -> str:
    if label == "是":
        return f"{a}比{c}大吗？"
    if label == "否":
        return f"{c}比{a}大吗？"
    return f"{a}比{d}大吗？"


def reverse(facts: list[str]) -> list[str]:
    out = []
    for f in facts:
        body = f[:-1]
        left, right = body.split("比")
        right = right[:-1]
        out.append(f"{right}比{left}大。")
    return out


def make_row(idx: int, split: str, kind: str, facts: list[str], query: str, label: str, rng: random.Random) -> dict:
    facts = facts[:]
    rng.shuffle(facts)
    q = PREFIX + "".join(facts) + query
    return {
        "id": f"{split}-{idx:05d}-{kind}", "split": split, "kind": kind,
        "question": q, "answer": label, "group": f"{split}-{idx:05d}",
        "messages": [{"role": "user", "content": q},
                     {"role": "assistant", "content": f"答案：{label}。"}],
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    pool = load_pool()
    if len(pool) < TRAIN_NAMES + HELDOUT_NAMES:
        raise ValueError(f"pool too small: {len(pool)}")
    rng = random.Random(SEED)
    rng.shuffle(pool)
    train_names = pool[:TRAIN_NAMES]
    heldout_names = pool[TRAIN_NAMES:TRAIN_NAMES + HELDOUT_NAMES]

    labels = ["是"] * (TRAIN_PROBLEMS // 3) + ["否"] * (TRAIN_PROBLEMS // 3) + ["无法确定"] * (TRAIN_PROBLEMS - 2 * (TRAIN_PROBLEMS // 3))
    rng.shuffle(labels)
    train: list[dict] = []
    for i, label in enumerate(labels):
        a, b, c, d = rng.sample(train_names, 4)
        facts = facts_for(a, b, c)
        query = query_for(a, b, c, d, label)
        train.append(make_row(i, "train", "base", facts, query, label, rng))
        ra, rb, rc, rd = rng.sample([n for n in rng.sample(train_names, 8) if n not in (a, b, c, d)], 4)
        train.append(make_row(i, "train", "rename", facts_for(ra, rb, rc), query_for(ra, rb, rc, rd, label), label, rng))
        cf = {"是": "否", "否": "是", "无法确定": "无法确定"}[label]
        train.append(make_row(i, "train", "counterfactual", reverse(facts), query, cf, rng))

    hlabels = ["是"] * (HELDOUT_PROBLEMS // 3) + ["否"] * (HELDOUT_PROBLEMS // 3) + ["无法确定"] * (HELDOUT_PROBLEMS - 2 * (HELDOUT_PROBLEMS // 3))
    rng.shuffle(hlabels)
    holdout, holdout_cf, dev = [], [], []
    for i, label in enumerate(hlabels):
        a, b, c, d = rng.sample(heldout_names, 4)
        facts = facts_for(a, b, c)
        query = query_for(a, b, c, d, label)
        holdout.append(make_row(i, "holdout", "base", facts, query, label, rng))
        cf = {"是": "否", "否": "是", "无法确定": "无法确定"}[label]
        holdout_cf.append(make_row(i, "holdout-cf", "counterfactual", reverse(facts), query, cf, rng))
        a2, b2, c2, d2 = rng.sample(train_names, 4)
        dev.append(make_row(i, "dev", "base", facts_for(a2, b2, c2), query_for(a2, b2, c2, d2, label), label, rng))

    OUT.mkdir(parents=True)
    files = {
        "train.jsonl": write_jsonl(OUT / "train.jsonl", train),
        "dev.jsonl": write_jsonl(OUT / "dev.jsonl", dev),
        "holdout.jsonl": write_jsonl(OUT / "holdout.jsonl", holdout),
        "holdout-cf.jsonl": write_jsonl(OUT / "holdout-cf.jsonl", holdout_cf),
    }
    manifest = {
        "schema": "rule-pool-probe-v1", "status": "frozen-before-training", "seed": SEED,
        "pool_file": str(POOL_FILE.relative_to(ROOT)).replace("\\", "/"),
        "train_names": TRAIN_NAMES, "heldout_names": HELDOUT_NAMES,
        "rows": {"train": len(train), "dev": len(dev), "holdout": len(holdout), "holdout_cf": len(holdout_cf)},
        "design": "5k two-hop problems; base/rename/counterfactual in train; facts shuffled; holdout names never seen in training",
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["rows"], ensure_ascii=False))
    for r in train[:2] + holdout[:1]:
        print(r["split"], "|", r["question"], "=>", r["answer"])


if __name__ == "__main__":
    main()
