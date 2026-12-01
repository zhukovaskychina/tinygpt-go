#!/usr/bin/env python3
"""Multi-turn dialogue corpus for the 7.1M elementary model.

Five dialogue types, 2-5 turns each:
  followup      arithmetic result carried into the next turn
  correction    user corrects an operand or operator, assistant updates
  ellipsis      "那如果...呢？" refers back to the previous context
  topic-return  identity -> math -> "你刚才说你叫什么？"
  persona       three-to-five identity questions in one dialogue

Splits are 90/5/5 train/dev/gen by full-dialogue hash, plus a 100-dialogue
evaluation file sampled from gen and stratified by type.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
OUT = ROOT / "data/multiturn-7m/v1"
PREFIX = "【对话】"
PERSONA = [
    ("你叫什么名字？", "我叫乌拉尔的野兔，读小学三年级。"),
    ("你读几年级？", "我读小学三年级。"),
    ("你住在哪里？", "我住在上海。"),
    ("你爸爸叫什么？", "我爸爸叫zhukovasky。"),
    ("你在哪里上学？", "我在上海上学。"),
    ("你喜欢什么？", "我喜欢读书和画画。"),
    ("你几岁了？", "我读小学三年级。"),
    ("你最好的朋友是谁？", "我最好的朋友是班里的小同学。"),
    ("你会做什么？", "我会算数、读故事，还会写短作文。"),
    ("你每天做什么？", "我每天读书、算数和写字。"),
]
RETURN = {
    "你叫什么名字？": ("我叫乌拉尔的野兔，读小学三年级。", "你刚才说你叫什么？", "我叫乌拉尔的野兔。"),
    "你读几年级？": ("我读小学三年级。", "你刚才说你读几年级？", "我读小学三年级。"),
    "你住在哪里？": ("我住在上海。", "你刚才说你住在哪里？", "我住在上海。"),
    "你爸爸叫什么？": ("我爸爸叫zhukovasky。", "你刚才说你爸爸叫什么？", "我爸爸叫zhukovasky。"),
}
KINDS = [("followup", 60_000), ("correction", 50_000), ("ellipsis", 40_000),
         ("topic-return", 30_000), ("persona", 20_000)]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qhash(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def turn(user: str, assistant: str) -> list[dict]:
    return [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]


def make_dialogue(kind: str, rng: random.Random) -> list[dict]:
    if kind == "followup":
        a, b = rng.randint(1, 999), rng.randint(1, 999)
        first = a + b
        op = rng.choice(["加", "减", "乘"])
        if op == "加":
            c = rng.randint(1, 99); second = first + c
        elif op == "减":
            c = rng.randint(1, first); second = first - c
        else:
            c = rng.randint(2, 9); second = first * c
        messages = turn(f"{a}加{b}等于多少？", f"{a}加{b}等于{first}。")
        messages += turn(f"再{op}{c}呢？", f"{first}{op}{c}等于{second}。")
        return messages
    if kind == "correction":
        a, b = rng.randint(1, 999), rng.randint(1, 999)
        first = a + b
        messages = turn(f"{a}加{b}等于多少？", f"{a}加{b}等于{first}。")
        if rng.random() < 0.5:
            b2 = b + rng.randint(1, 9)
            messages += turn(f"不对，是{a}加{b2}。", f"抱歉，{a}加{b2}等于{a + b2}。")
        else:
            if b > a:
                a, b = b, a
            messages += turn(f"不对，是{a}减{b}。", f"抱歉，{a}减{b}等于{a - b}。")
        return messages
    if kind == "ellipsis":
        n = rng.randint(10, 999)
        k1 = rng.randint(1, n - 1)
        messages = turn(f"小明有{n}个苹果，吃了{k1}个，还剩多少个？", f"{n}减{k1}等于{n - k1}个。")
        k2 = rng.randint(1, n - 1)
        messages += turn(f"那如果吃了{k2}个呢？", f"{n}减{k2}等于{n - k2}个。")
        return messages
    if kind == "topic-return":
        q0, (a0, return_q, return_a) = rng.choice(list(RETURN.items()))
        op = rng.choice(["加", "减", "乘"])
        a, b = rng.randint(1, 999), rng.randint(1, 999)
        if op == "加":
            expr, ans = f"{a}加{b}", a + b
        elif op == "减":
            if b > a:
                a, b = b, a
            expr, ans = f"{a}减{b}", a - b
        else:
            a, b = rng.randint(1, 99), rng.randint(1, 99)
            expr, ans = f"{a}乘{b}", a * b
        messages = turn(q0, a0)
        messages += turn(f"{expr}等于多少？", f"{expr}等于{ans}。")
        messages += turn(return_q, return_a)
        return messages
    if kind == "persona":
        count = rng.randint(3, 5)
        messages = []
        for q, a in rng.sample(PERSONA, count):
            messages += turn(q, a)
        return messages
    raise ValueError(kind)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--dev-rate", type=float, default=0.05)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving existing multiturn package: {OUT}")
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8"))
    rng = random.Random(args.seed)
    OUT.mkdir(parents=True)

    handles = {split: (OUT / f"{split}.jsonl").open("w", encoding="utf-8") for split in ("train", "dev", "gen")}
    counts = {kind: {"train": 0, "dev": 0, "gen": 0} for kind, _ in KINDS}
    seen: set[str] = set()
    gen_by_kind: dict[str, list[dict]] = {kind: [] for kind, _ in KINDS}
    for kind, total in KINDS:
        kind_rng = random.Random(args.seed * 1000 + qhash(kind) % 1000)
        for i in range(total):
            messages = make_dialogue(kind, kind_rng)
            if messages and not messages[0]["content"].startswith(PREFIX):
                messages[0] = {"role": "user", "content": PREFIX + messages[0]["content"]}
            text = "\n".join(m["content"] for m in messages)
            missing = sorted({c for c in text if c not in vocab})
            if missing:
                raise ValueError(f"{kind} uses out-of-vocabulary characters: {missing}")
            if text in seen:
                continue
            seen.add(text)
            bucket = qhash(text) % 20
            split = "gen" if bucket == 0 else "dev" if bucket == 1 else "train"
            row = {"kind": kind, "messages": messages}
            handles[split].write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            counts[kind][split] += 1
            if split == "gen":
                gen_by_kind[kind].append(row)
    for handle in handles.values():
        handle.close()

    eval_rows = []
    per_kind = 100 // len(KINDS)
    for kind, _ in KINDS:
        pool = gen_by_kind[kind]
        random.Random(args.seed + len(kind)).shuffle(pool)
        eval_rows.extend(pool[:per_kind])
    with (OUT / "eval.jsonl").open("w", encoding="utf-8") as fh:
        for row in eval_rows:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    files = {p.name: {"rows": sum(1 for _ in p.open(encoding="utf-8")), "sha256": sha(p.read_bytes())}
             for p in sorted(OUT.glob("*.jsonl"))}
    manifest = {
        "schema": "multiturn-7m-v1", "status": "frozen-before-training", "seed": args.seed,
        "kinds": dict(KINDS), "counts": counts, "unique_dialogues": len(seen),
        "split_policy": "full-dialogue hash % 20: 0 -> gen, 1 -> dev, else train",
        "eval_policy": "20 dialogues per kind sampled from gen",
        "prefix": PREFIX, "files": files,
        "notes": ["all characters checked against the 4,161-char unified vocabulary",
                  "answers are generated, so exact-match checks are meaningful for math turns"],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": counts, "unique": len(seen), "files": {k: v["rows"] for k, v in files.items()}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
