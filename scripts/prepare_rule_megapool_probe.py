#!/usr/bin/env python3
"""Build a million-name two-hop rule probe.

Name pool = real names mined from NER corpora + THUOCL person/place lists +
synthetic 2-4 character names from the in-vocabulary characters, up to 1,000,000
training names. A disjoint 20,000-name slice is held out.

Training: 20,000 two-hop problems, each with base / rename / counterfactual.
Held-out: 2,000 problems on unseen names (base + counterfactual).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/rule-megapool-probe-v1"
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
REAL_NER = ROOT / "data/reasoning-diagnostics/real-entity-bigvocab-v1/train.realall.jsonl"
THUOCL_DIR = Path("C:/Users/zx187/Downloads/name-data")
SEED = 20261205
PREFIX = "【推理】请根据已知信息回答。"
TRAIN_POOL = 1_000_000
HELDOUT_POOL = 20_000
TRAIN_PROBLEMS = 20_000
HELDOUT_PROBLEMS = 2_000
BLOCK = set("请根据已知信息回答。答案：比大吗是否无法确定在，；？0123456789 《》")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def usable(name: str, vocab: set[str]) -> bool:
    return 2 <= len(name) <= 4 and all("一" <= c <= "鿿" for c in name) and set(name) <= vocab and not (set(name) & BLOCK)


def load_real(vocab: set[str]) -> set[str]:
    names: set[str] = set()
    for line in REAL_NER.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        body = r["question"][len(PREFIX):]
        parts = body.split("。")
        fact = parts[0] if parts else ""
        if "比" not in fact:
            continue
        left, rest = fact.split("比", 1)
        right = rest[:-1] if rest.endswith("大") else rest
        if usable(left, vocab):
            names.add(left)
        if usable(right, vocab):
            names.add(right)
    for f in ("THUOCL_diming.txt", "THUOCL_lishimingren.txt"):
        for line in (THUOCL_DIR / f).read_text(encoding="utf-8", errors="replace").splitlines():
            word = line.split("\t")[0].strip().lstrip("\ufeff")
            if word and usable(word, vocab):
                names.add(word)
    return names


def facts(a: str, b: str, c: str) -> list[str]:
    return [f"{a}比{b}大。", f"{b}比{c}大。"]


def query(a: str, b: str, c: str, d: str, label: str) -> str:
    if label == "是":
        return f"{a}比{c}大吗？"
    if label == "否":
        return f"{c}比{a}大吗？"
    return f"{a}比{d}大吗？"


def flip(facts_: list[str]) -> list[str]:
    out = []
    for f in facts_:
        body = f[:-1]
        left, right = body.split("比")
        right = right[:-1]
        out.append(f"{right}比{left}大。")
    return out


def make_row(idx: int, split: str, kind: str, facts_: list[str], q: str, label: str, rng: random.Random) -> dict:
    facts_ = facts_[:]
    rng.shuffle(facts_)
    text = PREFIX + "".join(facts_) + q
    return {
        "id": f"{split}-{idx:05d}-{kind}", "split": split, "kind": kind,
        "question": text, "answer": label, "group": f"{split}-{idx:05d}",
        "messages": [{"role": "user", "content": text},
                     {"role": "assistant", "content": f"答案：{label}。"}],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-pool", type=int, default=TRAIN_POOL)
    ap.add_argument("--heldout-pool", type=int, default=HELDOUT_POOL)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8")) - {"﻿"}
    real = load_real(vocab)
    chars = sorted(c for c in vocab if "一" <= c <= "鿿" and c not in BLOCK)
    rng = random.Random(SEED)
    pool: set[str] = set(real)
    # synthetic 2-4 char names until the pool is large enough
    while len(pool) < args.train_pool + args.heldout_pool:
        length = rng.choice((2, 2, 3, 4))
        name = "".join(rng.choice(chars) for _ in range(length))
        if usable(name, vocab):
            pool.add(name)
    names = sorted(pool)
    rng.shuffle(names)
    train_names = names[: args.train_pool]
    heldout_names = names[args.train_pool: args.train_pool + args.heldout_pool]

    labels = ["是"] * (TRAIN_PROBLEMS // 3) + ["否"] * (TRAIN_PROBLEMS // 3) + ["无法确定"] * (TRAIN_PROBLEMS - 2 * (TRAIN_PROBLEMS // 3))
    rng.shuffle(labels)
    train: list[dict] = []
    for i, label in enumerate(labels):
        a, b, c, d = rng.sample(train_names, 4)
        base = facts(a, b, c)
        train.append(make_row(i, "train", "base", base, query(a, b, c, d, label), label, rng))
        ra, rb, rc, rd = rng.sample(train_names, 4)
        train.append(make_row(i, "train", "rename", facts(ra, rb, rc), query(ra, rb, rc, rd, label), label, rng))
        cf = {"是": "否", "否": "是", "无法确定": "无法确定"}[label]
        train.append(make_row(i, "train", "counterfactual", flip(base), query(a, b, c, d, label), cf, rng))

    hlabels = ["是"] * (HELDOUT_PROBLEMS // 3) + ["否"] * (HELDOUT_PROBLEMS // 3) + ["无法确定"] * (HELDOUT_PROBLEMS - 2 * (HELDOUT_PROBLEMS // 3))
    rng.shuffle(hlabels)
    holdout, holdout_cf = [], []
    for i, label in enumerate(hlabels):
        a, b, c, d = rng.sample(heldout_names, 4)
        base = facts(a, b, c)
        holdout.append(make_row(i, "holdout", "base", base, query(a, b, c, d, label), label, rng))
        cf = {"是": "否", "否": "是", "无法确定": "无法确定"}[label]
        holdout_cf.append(make_row(i, "holdout-cf", "counterfactual", flip(base), query(a, b, c, d, label), cf, rng))

    OUT.mkdir(parents=True)
    files = {
        "train.jsonl": write_jsonl(OUT / "train.jsonl", train),
        "holdout.jsonl": write_jsonl(OUT / "holdout.jsonl", holdout),
        "holdout-cf.jsonl": write_jsonl(OUT / "holdout-cf.jsonl", holdout_cf),
    }
    # persist the pools for audit/reproducibility
    files["train-names.txt"] = sha((OUT / "train-names.txt").write_text("\n".join(train_names) + "\n", encoding="utf-8") or b"") if False else ""
    (OUT / "train-names.txt").write_text("\n".join(train_names) + "\n", encoding="utf-8")
    (OUT / "holdout-names.txt").write_text("\n".join(heldout_names) + "\n", encoding="utf-8")
    files["train-names.txt"] = sha((OUT / "train-names.txt").read_bytes())
    files["holdout-names.txt"] = sha((OUT / "holdout-names.txt").read_bytes())
    manifest = {
        "schema": "rule-megapool-probe-v1", "status": "frozen-before-training", "seed": SEED,
        "pool": {"real_names": len(real), "train_names": len(train_names), "heldout_names": len(heldout_names),
                 "total": len(names), "length_mix": {str(k): sum(1 for n in names if len(n) == k) for k in (2, 3, 4)}},
        "problems": {"train": TRAIN_PROBLEMS, "heldout": HELDOUT_PROBLEMS},
        "rows": {"train": len(train), "holdout": len(holdout), "holdout_cf": len(holdout_cf)},
        "sources": {
            "ner": str(REAL_NER.relative_to(ROOT)).replace("\\", "/"),
            "thuocl": [str(THUOCL_DIR / f) for f in ("THUOCL_diming.txt", "THUOCL_lishimingren.txt")],
            "thuocl_license": "MIT",
        },
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["pool"], ensure_ascii=False))
    print(json.dumps(manifest["rows"], ensure_ascii=False))
    for r in train[:2] + holdout[:1]:
        print(r["split"], "|", r["question"], "=>", r["answer"])


if __name__ == "__main__":
    main()
