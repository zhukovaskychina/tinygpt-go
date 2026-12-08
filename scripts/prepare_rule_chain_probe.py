#!/usr/bin/env python3
"""Long-chain two-hop..six-hop rule probe with a large name pool.

Train lengths 2-6 (1,000 problems each), holdout names for lengths 2-6,
extrapolation lengths 7-9. Each training problem has base/rename/counterfactual.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/rule-chain-probe-v1"
POOL_FILE = ROOT / "data/reasoning-diagnostics/name-pool-scaling-v2/train.pool3200.jsonl"
SEED = 20261204
PREFIX = "【推理】请根据已知信息回答。"
TRAIN_LENGTHS = [2, 3, 4, 5, 6]
EXTRAP_LENGTHS = [7, 8, 9]
PER_LENGTH = 1000
HELDOUT_PER_LENGTH = 200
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
        for part in q.split("。"):
            if "比" in part:
                left, rest = part.split("比", 1)
                right = rest[:-1] if rest.endswith("大") else rest
                names.add(left)
                if len(right) == 2:
                    names.add(right)
    return sorted(n for n in names if len(n) == 2)


def chain_facts(chain: list[str]) -> list[str]:
    return [f"{chain[i]}比{chain[i + 1]}大。" for i in range(len(chain) - 1)]


def make_query(chain: list[str], distractor: str, label: str) -> str:
    if label == "是":
        return f"{chain[0]}比{chain[-1]}大吗？"
    if label == "否":
        return f"{chain[-1]}比{chain[0]}大吗？"
    return f"{chain[0]}比{distractor}大吗？"


def reverse(facts: list[str]) -> list[str]:
    out = []
    for f in facts:
        body = f[:-1]
        left, right = body.split("比")
        right = right[:-1]
        out.append(f"{right}比{left}大。")
    return out


def make_row(idx: int, split: str, kind: str, length: int, facts: list[str], query: str, label: str, rng: random.Random) -> dict:
    facts = facts[:]
    rng.shuffle(facts)
    q = PREFIX + "".join(facts) + query
    return {
        "id": f"{split}-{length}-{idx:05d}-{kind}", "split": split, "kind": kind, "length": length,
        "question": q, "answer": label, "group": f"{split}-{length}-{idx:05d}",
        "messages": [{"role": "user", "content": q},
                     {"role": "assistant", "content": f"答案：{label}。"}],
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    pool = load_pool()
    rng = random.Random(SEED)
    rng.shuffle(pool)
    train_names = pool[:TRAIN_NAMES]
    heldout_names = pool[TRAIN_NAMES:TRAIN_NAMES + HELDOUT_NAMES]

    train, holdout, holdout_cf, extrap = [], [], [], []
    for length in TRAIN_LENGTHS:
        labels = ["是"] * (PER_LENGTH // 3) + ["否"] * (PER_LENGTH // 3) + ["无法确定"] * (PER_LENGTH - 2 * (PER_LENGTH // 3))
        rng.shuffle(labels)
        for i, label in enumerate(labels):
            chain = rng.sample(train_names, length + 2)
            body, distractor = chain[:length + 1], chain[length + 1]
            facts = chain_facts(body)
            query = make_query(body, distractor, label)
            train.append(make_row(i, "train", "base", length, facts, query, label, rng))
            other = rng.sample([n for n in train_names if n not in chain], length + 2)
            train.append(make_row(i, "train", "rename", length, chain_facts(other[:-1]), make_query(other[:-1], other[-1], label), label, rng))
            cf = {"是": "否", "否": "是", "无法确定": "无法确定"}[label]
            train.append(make_row(i, "train", "counterfactual", length, reverse(facts), query, cf, rng))

        hlabels = ["是"] * (HELDOUT_PER_LENGTH // 3) + ["否"] * (HELDOUT_PER_LENGTH // 3) + ["无法确定"] * (HELDOUT_PER_LENGTH - 2 * (HELDOUT_PER_LENGTH // 3))
        rng.shuffle(hlabels)
        for i, label in enumerate(hlabels):
            chain = rng.sample(heldout_names, length + 2)
            body, distractor = chain[:length + 1], chain[length + 1]
            facts = chain_facts(body)
            query = make_query(body, distractor, label)
            holdout.append(make_row(i, "holdout", "base", length, facts, query, label, rng))
            cf = {"是": "否", "否": "是", "无法确定": "无法确定"}[label]
            holdout_cf.append(make_row(i, "holdout-cf", "counterfactual", length, reverse(facts), query, cf, rng))

    for length in EXTRAP_LENGTHS:
        labels = ["是"] * (HELDOUT_PER_LENGTH // 3) + ["否"] * (HELDOUT_PER_LENGTH // 3) + ["无法确定"] * (HELDOUT_PER_LENGTH - 2 * (HELDOUT_PER_LENGTH // 3))
        rng.shuffle(labels)
        for i, label in enumerate(labels):
            chain = rng.sample(heldout_names, length + 2)
            body, distractor = chain[:length + 1], chain[length + 1]
            extrap.append(make_row(i, "extrap", "base", length, chain_facts(body), make_query(body, distractor, label), label, rng))

    OUT.mkdir(parents=True)
    files = {
        "train.jsonl": write_jsonl(OUT / "train.jsonl", train),
        "holdout.jsonl": write_jsonl(OUT / "holdout.jsonl", holdout),
        "holdout-cf.jsonl": write_jsonl(OUT / "holdout-cf.jsonl", holdout_cf),
        "extrap.jsonl": write_jsonl(OUT / "extrap.jsonl", extrap),
    }
    manifest = {
        "schema": "rule-chain-probe-v1", "status": "frozen-before-training", "seed": SEED,
        "pool_file": str(POOL_FILE.relative_to(ROOT)).replace("\\", "/"),
        "train_names": TRAIN_NAMES, "heldout_names": HELDOUT_NAMES,
        "train_lengths": TRAIN_LENGTHS, "extrap_lengths": EXTRAP_LENGTHS,
        "rows": {"train": len(train), "holdout": len(holdout), "holdout_cf": len(holdout_cf), "extrap": len(extrap)},
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["rows"], ensure_ascii=False))
    for r in train[:2] + holdout[:1] + extrap[:1]:
        print(r["split"], r["length"], "|", r["question"][:120], "=>", r["answer"])


if __name__ == "__main__":
    main()
