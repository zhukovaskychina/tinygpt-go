#!/usr/bin/env python3
"""Long multi-turn dialogues (4-6 turns) for the 7.1M elementary model.

Types:
  math-chain        add -> follow-up -> follow-up -> correct an earlier result
  identity-chain    identity -> math -> follow-up -> identity return -> identity
  story-chain       take apples -> take again -> buy more -> take again
  persona-long      five to six identity questions
  mixed-topic       identity -> math -> follow-up -> return -> second math
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
OUT = ROOT / "data/multiturn-long-7m/v1"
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
KINDS = [("math-chain", 24_000), ("identity-chain", 24_000), ("story-chain", 24_000),
         ("persona-long", 24_000), ("mixed-topic", 24_000)]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qhash(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def turn(user: str, assistant: str) -> list[dict]:
    return [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]


def arithmetic(rng: random.Random, a: int, b: int, op: str) -> tuple[str, int]:
    if op == "加":
        return f"{a}加{b}", a + b
    if op == "减":
        if b > a:
            a, b = b, a
        return f"{a}减{b}", a - b
    return f"{a}乘{b}", a * b


def make_dialogue(kind: str, rng: random.Random) -> list[dict]:
    if kind == "math-chain":
        a, b = rng.randint(1, 999), rng.randint(1, 999)
        messages = turn(f"{a}加{b}等于多少？", f"{a}加{b}等于{a + b}。")
        first = a + b
        op1 = rng.choice(["加", "减", "乘"])
        c = rng.randint(1, first) if op1 == "减" else rng.randint(1, 99) if op1 == "加" else rng.randint(2, 9)
        expr1, second = arithmetic(rng, first, c, op1)
        messages += turn(f"再{op1}{c}呢？", f"{expr1}等于{second}。")
        op2 = rng.choice(["加", "减", "乘"]) if second > 0 else rng.choice(["加", "乘"])
        d = rng.randint(1, second) if op2 == "减" else rng.randint(1, 99) if op2 == "加" else rng.randint(2, 9)
        expr2, third = arithmetic(rng, second, d, op2)
        messages += turn(f"再{op2}{d}呢？", f"{expr2}等于{third}。")
        op3 = rng.choice(["加", "减"]) if second > 0 else "加"
        e = rng.randint(1, second) if op3 == "减" else rng.randint(1, 99)
        expr3, corrected = arithmetic(rng, second, e, op3)
        messages += turn(f"不对，是{expr3}。", f"抱歉，{expr3}等于{corrected}。")
        return messages
    if kind == "identity-chain":
        q0, (a0, return_q, return_a) = rng.choice(list(RETURN.items()))
        a, b = rng.randint(1, 99), rng.randint(1, 99)
        messages = turn(q0, a0)
        messages += turn(f"{a}加{b}等于多少？", f"{a}加{b}等于{a + b}。")
        op = rng.choice(["加", "减", "乘"])
        c = rng.randint(1, a + b) if op == "减" else rng.randint(1, 20) if op == "加" else rng.randint(2, 9)
        expr, result = arithmetic(rng, a + b, c, op)
        messages += turn(f"再{op}{c}呢？", f"{expr}等于{result}。")
        messages += turn(return_q, return_a)
        q5, a5 = rng.choice([p for p in PERSONA if p[0] != q0])
        messages += turn(q5, a5)
        return messages
    if kind == "story-chain":
        n = rng.randint(10, 99)
        k1 = rng.randint(1, n - 1)
        messages = turn(f"小明有{n}个苹果，吃了{k1}个，还剩多少个？", f"{n}减{k1}等于{n - k1}个。")
        k2 = rng.randint(1, n - 1)
        remaining = n - k2
        messages += turn(f"那如果吃了{k2}个呢？", f"{n}减{k2}等于{remaining}个。")
        m = rng.randint(1, 20)
        messages += turn(f"再买{m}个呢？", f"{remaining}加{m}等于{remaining + m}个。")
        total = remaining + m
        k3 = rng.randint(1, max(1, total - 1))
        messages += turn(f"如果又吃了{k3}个呢？", f"{total}减{k3}等于{total - k3}个。")
        return messages
    if kind == "persona-long":
        messages = []
        for q, a in rng.sample(PERSONA, rng.randint(5, 6)):
            messages += turn(q, a)
        return messages
    if kind == "mixed-topic":
        q0, (a0, return_q, return_a) = rng.choice(list(RETURN.items()))
        messages = turn(q0, a0)
        a, b = rng.randint(1, 99), rng.randint(1, 99)
        messages += turn(f"{a}加{b}等于多少？", f"{a}加{b}等于{a + b}。")
        op = rng.choice(["加", "减", "乘"])
        c = rng.randint(1, a + b) if op == "减" else rng.randint(1, 20) if op == "加" else rng.randint(2, 9)
        expr, result = arithmetic(rng, a + b, c, op)
        messages += turn(f"再{op}{c}呢？", f"{expr}等于{result}。")
        messages += turn(return_q, return_a)
        x, y = rng.randint(1, 99), rng.randint(1, 99)
        messages += turn(f"{x}加{y}等于多少？", f"{x}加{y}等于{x + y}。")
        return messages
    raise ValueError(kind)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261202)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving existing long-multiturn package: {OUT}")
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True)
    handles = {split: (OUT / f"{split}.jsonl").open("w", encoding="utf-8") for split in ("train", "dev", "gen")}
    counts = {kind: {"train": 0, "dev": 0, "gen": 0} for kind, _ in KINDS}
    seen: set[str] = set()
    gen_by_kind: dict[str, list[dict]] = {kind: [] for kind, _ in KINDS}
    for kind, total in KINDS:
        kind_rng = random.Random(args.seed * 1000 + qhash(kind) % 1000)
        for _ in range(total):
            messages = make_dialogue(kind, kind_rng)
            if not messages[0]["content"].startswith(PREFIX):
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
    for kind, _ in KINDS:
        pool = gen_by_kind[kind]
        random.Random(args.seed + len(kind)).shuffle(pool)
        eval_rows.extend(pool[:20])
    with (OUT / "eval.jsonl").open("w", encoding="utf-8") as fh:
        for row in eval_rows:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    files = {p.name: {"rows": sum(1 for _ in p.open(encoding="utf-8")), "sha256": sha(p.read_bytes())}
             for p in sorted(OUT.glob("*.jsonl"))}
    manifest = {
        "schema": "multiturn-long-7m-v1", "status": "frozen-before-training", "seed": args.seed,
        "kinds": dict(KINDS), "counts": counts, "unique_dialogues": len(seen),
        "split_policy": "full-dialogue hash % 20: 0 -> gen, 1 -> dev, else train",
        "eval_policy": "20 dialogues per kind sampled from gen",
        "prefix": PREFIX, "files": files,
        "notes": ["4-6 turns per dialogue", "all characters checked against the unified vocabulary"],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": counts, "unique": len(seen), "files": {k: v["rows"] for k, v in files.items()}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
