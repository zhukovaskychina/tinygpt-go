#!/usr/bin/env python3
"""Small elementary-unit prototype: facts, conversions and mixed units.

Facts are memorized Q&A; conversions are rule application on new numbers;
mixed units combine a whole unit and a sub-unit. The verifier recomputes every
row from the unit table, then mutation tests check that a changed number is
rejected.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paraphrase_bank import canonicalize, paraphrase

UNITS = {
    "千米": ("length", 1_000_000), "米": ("length", 1_000), "分米": ("length", 100),
    "厘米": ("length", 10), "毫米": ("length", 1),
    "吨": ("mass", 1_000_000), "千克": ("mass", 1_000), "克": ("mass", 1),
    "周": ("time", 604_800), "天": ("time", 86_400), "小时": ("time", 3_600),
    "分钟": ("time", 60), "秒": ("time", 1),
    "元": ("currency", 100), "角": ("currency", 10), "分": ("currency", 1),
    "平方米": ("area", 10_000), "平方分米": ("area", 100), "平方厘米": ("area", 1),
    "立方米": ("volume", 1_000_000), "立方分米": ("volume", 1_000),
    "升": ("volume", 1_000), "立方厘米": ("volume", 1), "毫升": ("volume", 1),
}

FACTS = [
    ("千米", "米"), ("米", "分米"), ("分米", "厘米"), ("厘米", "毫米"),
    ("米", "厘米"), ("米", "毫米"),
    ("吨", "千克"), ("千克", "克"),
    ("周", "天"), ("天", "小时"), ("小时", "分钟"), ("分钟", "秒"), ("小时", "秒"),
    ("元", "角"), ("角", "分"), ("元", "分"),
    ("平方米", "平方分米"), ("平方分米", "平方厘米"), ("平方米", "平方厘米"),
    ("立方米", "立方分米"), ("立方分米", "立方厘米"), ("立方分米", "升"),
    ("立方厘米", "毫升"), ("升", "毫升"),
]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def factor(big: str, small: str) -> int:
    return UNITS[big][1] // UNITS[small][1]


def convert(value: int, frm: str, to: str) -> int:
    if UNITS[frm][0] != UNITS[to][0]:
        raise SystemExit(f"cross-family conversion: {frm}->{to}")
    numerator = value * UNITS[frm][1]
    if numerator % UNITS[to][1]:
        raise SystemExit(f"non-integer conversion: {value}{frm}->{to}")
    return numerator // UNITS[to][1]


def row(kind: str, fmt: str, family: str, user: str, assistant: str,
        answer: int, from_unit: str = "", to_unit: str = "") -> dict:
    return {"id": f"{kind}-{family}-{sha((user + assistant).encode())[:12]}",
            "kind": kind, "format": fmt, "family": family,
            "from_unit": from_unit, "to_unit": to_unit,
            "answer": answer,
            "messages": [{"role": "user", "content": user},
                         {"role": "assistant", "content": assistant}]}


def build_rows() -> list[dict]:
    rows = []
    for big, small in FACTS:
        f = factor(big, small)
        family = f"{UNITS[big][0]}:{big}-{small}"
        user = f"1{big}等于多少{small}？"
        assistant = f"1{big}={f}{small}。"
        rows.append(row("fact", "fact", family, user, assistant, f, big, small))
        user = f"{f}{small}等于多少{big}？"
        assistant = f"{f}{small}=1{big}。"
        rows.append(row("fact", "fact", family, user, assistant, 1, small, big))
    for big, small in FACTS:
        f = factor(big, small)
        family = f"{UNITS[big][0]}:{big}-{small}"
        value = 2 + len(rows) % 4
        result = value * f
        user = f"{value}{big}等于多少{small}？"
        assistant = f"答案：{result}{small}。"
        rows.append(row("apply", "direct", family, user, assistant, result, big, small))
        z = 2 + len(rows) % 4
        value = z * f
        user = f"{value}{small}等于多少{big}？"
        if f == 1:
            assistant = f"推导：1{small}=1{big}；{value}÷1={z}；答案：{z}{big}。"
        else:
            assistant = f"推导：1{big}={f}{small}；{value}÷{f}={z}；答案：{z}{big}。"
        rows.append(row("apply", "trace", family, user, assistant, z, small, big))
    mixed = [
        ("米", "厘米", "厘米", 100, "length"),
        ("千克", "克", "克", 1000, "mass"),
        ("小时", "分钟", "分钟", 60, "time"),
        ("升", "毫升", "毫升", 1000, "volume"),
    ]
    for whole, part, target, mult, fam in mixed:
        for i in range(3):
            a, b = 1 + i, 10 + i * 7
            result = a * mult + b
            user = f"{a}{whole}{b}{part}等于多少{target}？"
            assistant = f"{a}{whole}={a * mult}{target}，{a * mult}+{b}={result}{target}；答案：{result}{target}。"
            rows.append(row("mixed", "mixed", f"{fam}:{whole}-{part}", user, assistant,
                            result, whole, target))
    return rows


def build_transfer_rows() -> list[dict]:
    rows = []
    for big, small in FACTS:
        f = factor(big, small)
        family = f"{UNITS[big][0]}:{big}-{small}"
        for value in (6, 7, 8, 9, 12, 13, 14, 15):
            result = value * f
            user = f"{value}{big}等于多少{small}？"
            assistant = f"答案：{result}{small}。"
            rows.append(row("apply-transfer", "direct", family, user, assistant, result, big, small))
        for z in (6, 7, 8, 9, 12, 13, 14, 15):
            value = z * f
            user = f"{value}{small}等于多少{big}？"
            if f == 1:
                assistant = f"推导：1{small}=1{big}；{value}÷1={z}；答案：{z}{big}。"
            else:
                assistant = f"推导：1{big}={f}{small}；{value}÷{f}={z}；答案：{z}{big}。"
            rows.append(row("apply-transfer", "trace", family, user, assistant, z, small, big))
    return rows


def expected_row(row: dict) -> tuple[int, str]:
    user = canonicalize(row["messages"][0]["content"], "units")
    m = re.match(r"^(\d+)([^\d]+?)(\d+)([^\d]+?)等于多少(.+?)？$", user)
    if m:
        a, whole, b, part, target = int(m.group(1)), m.group(2), int(m.group(3)), m.group(4), m.group(5)
        if UNITS[whole][0] != UNITS[part][0] or UNITS[whole][0] != UNITS[target][0]:
            raise SystemExit(f"mixed units cross dimensions: {user}")
        whole_in_target = convert(a, whole, target)
        part_in_target = convert(b, part, target)
        result = whole_in_target + part_in_target
        return (result,
                f"{a}{whole}={whole_in_target}{target}，{whole_in_target}+{part_in_target}={result}{target}；"
                f"答案：{result}{target}。")
    m = re.match(r"^(\d+)(.+?)等于多少(.+?)？$", user)
    if m:
        value, frm, to = int(m.group(1)), m.group(2), m.group(3)
        result = convert(value, frm, to)
        if row["format"] == "fact":
            if value == 1:
                return result, f"1{frm}={result}{to}。"
            return result, f"{value}{frm}={result}{to}。"
        if row["format"] == "direct":
            return result, f"答案：{result}{to}。"
        if row["format"] == "trace":
            if UNITS[to][1] > UNITS[frm][1]:
                f = factor(to, frm)
                return result, f"推导：1{to}={f}{frm}；{value}÷{f}={result}；答案：{result}{to}。"
            f = factor(frm, to)
            return result, f"推导：1{frm}={f}{to}；{value}÷{f}={result}；答案：{result}{to}。"
    raise SystemExit(f"unsupported row: {user}")


def verify(rows: list[dict]) -> None:
    for r in rows:
        if len(r["messages"]) != 2:
            raise SystemExit(f"{r['id']}: not one turn")
        if r["messages"][0]["role"] != "user" or r["messages"][1]["role"] != "assistant":
            raise SystemExit(f"{r['id']}: bad roles")
        result, expected = expected_row(r)
        if r["answer"] != result:
            raise SystemExit(f"{r['id']}: answer {r['answer']} != {result}")
        if r["messages"][1]["content"] != expected:
            raise SystemExit(f"{r['id']}:\n got {r['messages'][1]['content']}\nwant {expected}")


def mutate_number(r: dict) -> dict:
    out = json.loads(json.dumps(r))
    user = out["messages"][0]["content"]
    out["messages"][0]["content"] = re.sub(
        r"\d+", lambda m: str(int(m.group()) + 1), user, count=1)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/units-elementary-proto-v1")
    ap.add_argument("--seed", type=int, default=20261223)
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    rows = build_rows()
    canonical_users = {r["id"]: r["messages"][0]["content"] for r in rows}
    transfer = build_transfer_rows()
    verify(transfer)
    rng = random.Random(args.seed)
    for r in rows:
        mode = "holdout" if rng.random() < 0.25 else "train"
        user, _ = paraphrase(r["messages"][0]["content"], "units", rng, mode=mode)
        r["messages"][0]["content"] = user
        r["paraphrase_mode"] = mode
        r["paraphrase_holdout"] = mode == "holdout"
        verify([r])
    rejected = 0
    for r in rows:
        try:
            verify([mutate_number(r)])
        except SystemExit:
            rejected += 1
        else:
            raise SystemExit(f"number mutation accepted: {r['id']}")
    holdout = [r for r in rows if r["paraphrase_holdout"]]
    pool = [r for r in rows if not r["paraphrase_holdout"]]
    by_kind = {}
    for r in pool:
        by_kind.setdefault(r["kind"], []).append(r)
    dev, train = [], []
    for kind in sorted(by_kind):
        take = 4 if kind == "fact" else 3
        dev.extend(by_kind[kind][:take])
        train.extend(by_kind[kind][take:])
    canonical_holdout = []
    for r in holdout:
        copy = json.loads(json.dumps(r))
        copy["messages"][0]["content"] = canonical_users[r["id"]]
        copy["variant"] = "paraphrase_holdout_canonical"
        verify([copy])
        canonical_holdout.append(copy)
    out.mkdir(parents=True)
    hashes = {}
    for name, split in (("train", train), ("dev", dev),
                        ("paraphrase_holdout", holdout),
                        ("paraphrase_holdout_canonical", canonical_holdout),
                        ("number_transfer_holdout", transfer)):
        digest = hashlib.sha256()
        with (out / f"{name}.jsonl").open("wb") as fh:
            for r in split:
                raw = (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                fh.write(raw)
                digest.update(raw)
        hashes[f"{name}.jsonl"] = digest.hexdigest()
    manifest = {
        "schema": "units-elementary-proto-v1",
        "status": "prototype-for-review",
        "rows": len(rows),
        "transfer_rows": len(transfer),
        "splits": {"train": len(train), "dev": len(dev),
                   "paraphrase_holdout": len(holdout),
                   "paraphrase_holdout_canonical": len(canonical_holdout),
                   "number_transfer_holdout": len(transfer)},
        "kinds": dict(sorted(Counter(r["kind"] for r in rows).items())),
        "families": dict(sorted(Counter(r["family"].split(":")[0] for r in rows).items())),
        "tests": {"number_mutations": len(rows), "rejected": rejected},
        "file_hashes": hashes,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
