#!/usr/bin/env python3
"""Cross-family two-hop rule probe.

The same 128 logical problems are expressed with three name families:
A 天干+球, B real two-character names, C synthetic non-球 names.

Training uses family A only (base + rename + counterfactual).
Tests use the same logic with B/C names, and counterfactual flips.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/rule-probe-cross-v1"
SEED = 20261202
PREFIX = "【推理】请根据已知信息回答。"
FAMILIES = {
    "A": [f"{c}球" for c in "甲乙丙丁戊己庚辛"],
    "B": ["上海", "广东", "黄河", "广西", "成都", "西安", "太原", "中东"],
    "C": ["青木", "白水", "红石", "黑土", "紫金", "绿林", "灰岩", "兰海"],
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def build(family: list[str], roles: list[int], label: str, flip: bool = False):
    names = [family[i] for i in roles]
    a, b, c, d = names
    facts = [f"{a}比{b}大。", f"{b}比{c}大。"]
    if label == "是":
        query = f"{a}比{c}大吗？"
    elif label == "否":
        query = f"{c}比{a}大吗？"
    else:
        query = f"{a}比{d}大吗？"
    if flip:
        out = []
        for f in facts:
            body = f[:-1]
            left, right = body.split("比")
            right = right[:-1]
            out.append(f"{right}比{left}大。")
        facts = out
        label = {"是": "否", "否": "是", "无法确定": "无法确定"}[label]
    return facts, query, label


def row(idx: int, split: str, family_name: str, facts: list[str], query: str, label: str) -> dict:
    q = PREFIX + "".join(facts) + query
    return {
        "id": f"{split}-{idx:03d}-{family_name}", "split": split, "family": family_name,
        "question": q, "answer": label, "group": f"{split}-{idx:03d}",
        "messages": [{"role": "user", "content": q},
                     {"role": "assistant", "content": f"答案：{label}。"}],
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    rng = random.Random(SEED)
    labels = ["是"] * 42 + ["否"] * 43 + ["无法确定"] * 43
    rng.shuffle(labels)

    train, test_a, test_b, test_c, test_b_cf, test_c_cf = [], [], [], [], [], []
    for i, label in enumerate(labels):
        roles = rng.sample(range(8), 4)
        spare = [x for x in range(8) if x not in roles]
        rename_roles = rng.sample(spare, 4)

        fa, qa, la = build(FAMILIES["A"], roles, label)
        train.append(row(i, "train", "A-base", fa, qa, la))
        fr, qr, lr_ = build(FAMILIES["A"], rename_roles, label)
        train.append(row(i, "train", "A-rename", fr, qr, lr_))
        fc, qc, lc = build(FAMILIES["A"], roles, label, flip=True)
        train.append(row(i, "train", "A-counterfactual", fc, qc, lc))

        fb, qb, lb = build(FAMILIES["B"], roles, label)
        test_b.append(row(i, "test-B", "B-base", fb, qb, lb))
        fbc, qbc, lbc = build(FAMILIES["B"], roles, label, flip=True)
        test_b_cf.append(row(i, "test-B-cf", "B-counterfactual", fbc, qbc, lbc))

        fcc, qcc, lcc = build(FAMILIES["C"], roles, label)
        test_c.append(row(i, "test-C", "C-base", fcc, qcc, lcc))
        fccf, qccf, lccf = build(FAMILIES["C"], roles, label, flip=True)
        test_c_cf.append(row(i, "test-C-cf", "C-counterfactual", fccf, qccf, lccf))

        test_a.append(row(i, "test-A", "A-base", fa, qa, la))

    OUT.mkdir(parents=True)
    files = {
        "train.jsonl": write_jsonl(OUT / "train.jsonl", train),
        "test-A.jsonl": write_jsonl(OUT / "test-A.jsonl", test_a),
        "test-B.jsonl": write_jsonl(OUT / "test-B.jsonl", test_b),
        "test-C.jsonl": write_jsonl(OUT / "test-C.jsonl", test_c),
        "test-B-cf.jsonl": write_jsonl(OUT / "test-B-cf.jsonl", test_b_cf),
        "test-C-cf.jsonl": write_jsonl(OUT / "test-C-cf.jsonl", test_c_cf),
    }
    manifest = {
        "schema": "rule-probe-cross-v1", "status": "frozen-before-training", "seed": SEED,
        "families": FAMILIES,
        "design": "same 128 logical problems in three name families; train on A only; test A/B/C base and B/C counterfactual",
        "rows": {"train": len(train), "test-A": len(test_a), "test-B": len(test_b),
                 "test-C": len(test_c), "test-B-cf": len(test_b_cf), "test-C-cf": len(test_c_cf)},
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["rows"], ensure_ascii=False))
    for r in train[:3] + test_b[:1] + test_c_cf[:1]:
        print(r["split"], "|", r["question"], "=>", r["answer"])


if __name__ == "__main__":
    main()
