#!/usr/bin/env python3
"""Build a paired two-hop rule probe.

Training rows come in three forms per logical problem:
- base: facts A>B, B>C; query;
- rename: same logic, bijective rename inside the training name pool;
- counterfactual: facts reversed (B>A, C>B), so 是/否 flip.

Holdouts use names made of seen tokens but never seen in probe training.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/rule-probe-v1"
SEED = 20261201
PREFIX = "【推理】请根据已知信息回答。"
TRAIN_NAMES = [f"{c}球" for c in "甲乙丙丁戊己庚辛"]
HOLDOUT_NAMES = [f"{c}球" for c in "青白红蓝黑紫绿灰"]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def question(facts: list[str], query: str) -> str:
    return PREFIX + "".join(facts) + query


def make_base(names: list[str], label: str, rng: random.Random) -> tuple[list[str], str, list[str]]:
    a, b, c, d = rng.sample(names, 4)
    facts = [f"{a}比{b}大。", f"{b}比{c}大。"]
    if label == "是":
        query = f"{a}比{c}大吗？"
    elif label == "否":
        query = f"{c}比{a}大吗？"
    else:
        query = f"{a}比{d}大吗？"
    return facts, query, [a, b, c, d]


def reverse_facts(facts: list[str]) -> list[str]:
    out = []
    for f in facts:
        body = f[:-1]
        left, right = body.split("比")
        right = right[:-1]
        out.append(f"{right}比{left}大。")
    return out


def renamed(facts: list[str], query: str, mapping: dict[str, str]) -> tuple[list[str], str]:
    def ren(text: str) -> str:
        for old, new in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
            text = text.replace(old, new)
        return text
    return [ren(f) for f in facts], ren(query)


def row(idx: int, split: str, facts: list[str], query: str, label: str, kind: str) -> dict:
    return {
        "id": f"{split}-{idx:03d}-{kind}", "split": split, "kind": kind,
        "question": question(facts, query), "answer": label,
        "group": f"{split}-{idx:03d}",
        "messages": [{"role": "user", "content": question(facts, query)},
                     {"role": "assistant", "content": f"答案：{label}。"}],
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    rng = random.Random(SEED)
    labels = ["是"] * 42 + ["否"] * 43 + ["无法确定"] * 43
    rng.shuffle(labels)

    train, dev, rename_holdout, cf_holdout = [], [], [], []
    for i, label in enumerate(labels):
        facts, query, ents = make_base(TRAIN_NAMES, label, rng)
        # base
        train.append(row(i, "train", facts, query, label, "base"))
        # rename inside training pool (disjoint names)
        spare = [n for n in TRAIN_NAMES if n not in ents]
        dest = rng.sample(spare, 4)
        mapping = dict(zip(ents, dest, strict=True))
        rf, rq = renamed(facts, query, mapping)
        train.append(row(i, "train", rf, rq, label, "rename"))
        # counterfactual: reverse facts, answer flips for 是/否
        cf = {"是": "否", "否": "是", "无法确定": "无法确定"}[label]
        train.append(row(i, "train", reverse_facts(facts), query, cf, "counterfactual"))

        # dev: same names, new problems
        facts_d, query_d, ents_d = make_base(TRAIN_NAMES, label, rng)
        dev.append(row(i, "dev", facts_d, query_d, label, "base"))

        # holdouts: unseen names
        facts_h, query_h, ents_h = make_base(HOLDOUT_NAMES, label, rng)
        rename_holdout.append(row(i, "rename_holdout", facts_h, query_h, label, "base"))
        cf_h = {"是": "否", "否": "是", "无法确定": "无法确定"}[label]
        cf_holdout.append(row(i, "counterfactual_holdout", reverse_facts(facts_h), query_h, cf_h, "base"))

    OUT.mkdir(parents=True)
    files = {
        "train.jsonl": write_jsonl(OUT / "train.jsonl", train),
        "dev.jsonl": write_jsonl(OUT / "dev.jsonl", dev),
        "rename-holdout.jsonl": write_jsonl(OUT / "rename-holdout.jsonl", rename_holdout),
        "counterfactual-holdout.jsonl": write_jsonl(OUT / "counterfactual-holdout.jsonl", cf_holdout),
    }
    manifest = {
        "schema": "rule-probe-v1", "status": "frozen-before-training", "seed": SEED,
        "prefix": PREFIX,
        "train_names": TRAIN_NAMES, "holdout_names": HOLDOUT_NAMES,
        "rows": {"train": len(train), "dev": len(dev), "rename_holdout": len(rename_holdout),
                 "counterfactual_holdout": len(cf_holdout)},
        "pairs": "each training problem has base + rename + counterfactual; counterfactual reverses both facts and flips 是/否",
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["rows"], ensure_ascii=False))
    for r in train[:6]:
        print(r["kind"], "|", r["question"], "=>", r["answer"])


if __name__ == "__main__":
    main()
