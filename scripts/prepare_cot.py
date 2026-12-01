#!/usr/bin/env python3
"""Chain-of-thought corpus: converted proof files plus generated derivations.

Sources:
  arithmetic / two-digit arithmetic / equations proof files
  bAbI-zh v2-large proof files
  transitive chains with a written derivation
  geometry and word-problem formulas with a written derivation
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
OUT = ROOT / "data/cot-7m/v1"
PREFIX = "【推导】"
TRAIN_ENTS = list("甲乙丙丁戊己庚辛")
GEN_ENTS = list("东西南北中上下")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qhash(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def reachable(edges, u, v):
    adj = defaultdict(set)
    for a, b in edges:
        adj[a].add(b)
    stack, seen = [u], set()
    while stack:
        node = stack.pop()
        if node == v:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(adj[node])
    return False


def transitive_case(rng: random.Random, ents: list[str], length: int) -> tuple[str, str]:
    nodes = rng.sample(ents, length + 1)
    edges = [(nodes[i], nodes[i + 1]) for i in range(length)]
    facts = [f"{a}比{b}大" if rng.random() < 0.5 else f"{b}比{a}小" for a, b in edges]
    u, v = rng.sample(nodes, 2)
    if reachable(edges, u, v):
        answer, reason = f"{u}比{v}大。", f"这些条件连起来可以得到{u}比{v}大"
    elif reachable(edges, v, u):
        answer, reason = f"{u}比{v}小。", f"这些条件连起来可以得到{v}比{u}大"
    else:
        answer, reason = "无法确定。", f"这些条件没有把{u}和{v}连起来"
    question = PREFIX + "请根据已知信息回答。" + "。".join(facts) + f"。{u}和{v}谁大？请写出推导过程。"
    proof = "推导：" + "，".join(facts) + "；" + reason + "。答案：" + answer
    return question, proof


def geometry_case(rng: random.Random, level: str, big: bool) -> tuple[str, str]:
    lo, hi = (1000, 9999) if big else (2, 999)
    if level == "rect-area":
        a, b = rng.randint(lo, hi), rng.randint(lo, hi)
        return (f"{PREFIX}长方形长{a}宽{b}，面积是多少？请写出推导过程。",
                f"推导：长方形面积等于长乘宽；{a}乘{b}等于{a * b}。答案：{a * b}。")
    if level == "rect-perimeter":
        a, b = rng.randint(lo, hi), rng.randint(lo, hi)
        return (f"{PREFIX}长方形长{a}宽{b}，周长是多少？请写出推导过程。",
                f"推导：长方形周长等于长加宽的和乘2；{a}加{b}等于{a + b}，{a + b}乘2等于{2 * (a + b)}。答案：{2 * (a + b)}。")
    if level == "triangle-area":
        a, b = rng.randint(lo, hi), rng.randint(lo, hi)
        if (a * b) % 2:
            b += 1
        return (f"{PREFIX}三角形底{a}高{b}，面积是多少？请写出推导过程。",
                f"推导：三角形面积等于底乘高除以2；{a}乘{b}等于{a * b}，{a * b}除以2等于{a * b // 2}。答案：{a * b // 2}。")
    if level == "cuboid-volume":
        a, b, c = rng.randint(lo, hi), rng.randint(lo, hi), rng.randint(lo, hi)
        return (f"{PREFIX}长方体长{a}宽{b}高{c}，体积是多少？请写出推导过程。",
                f"推导：长方体体积等于长乘宽乘高；{a}乘{b}等于{a * b}，{a * b}乘{c}等于{a * b * c}。答案：{a * b * c}。")
    if level == "shopping":
        a, b = rng.randint(1, 99), rng.randint(1, 99)
        return (f"{PREFIX}小明买{a}支铅笔，每支{b}元，一共多少元？请写出推导过程。",
                f"推导：总价等于单价乘数量；{b}乘{a}等于{a * b}。答案：{a * b}。")
    if level == "distance":
        a, b = rng.randint(1, 99), rng.randint(1, 99)
        return (f"{PREFIX}小明每小时走{a}千米，走{b}小时，一共走多少千米？请写出推导过程。",
                f"推导：路程等于速度乘时间；{a}乘{b}等于{a * b}。答案：{a * b}。")
    if level == "share":
        a, per = rng.randint(2, 99), rng.randint(1, 99)
        return (f"{PREFIX}把{a * per}个苹果平均分给{a}个人，每人多少个？请写出推导过程。",
                f"推导：每人个数等于总数除以人数；{a * per}除以{a}等于{per}。答案：{per}。")
    raise ValueError(level)


GEOMETRY_LEVELS = ["rect-area", "rect-perimeter", "triangle-area", "cuboid-volume",
                   "shopping", "distance", "share"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261207)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving existing CoT package: {OUT}")
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True)
    handles = {split: (OUT / f"{split}.jsonl").open("w", encoding="utf-8") for split in ("train", "dev", "gen")}
    counts = defaultdict(lambda: defaultdict(int))
    seen: set[str] = set()

    def write(split: str, source: str, question: str, proof: str) -> bool:
        text = question + "\n" + proof
        missing = sorted({c for c in text if c not in vocab})
        if missing:
            raise ValueError(f"{source} uses out-of-vocabulary characters: {missing}")
        if text in seen:
            return False
        seen.add(text)
        handles[split].write(json.dumps({"source": source, "messages": [
            {"role": "user", "content": question}, {"role": "assistant", "content": proof}]},
            ensure_ascii=False, separators=(",", ":")) + "\n")
        counts[source][split] += 1
        return True

    # 1. Convert existing proof files.
    proof_globs = [
        "data/arithmetic/v1/*.proof.jsonl",
        "data/arithmetic-two-digit/v1/*.proof.jsonl",
        "data/equations/v1/*.proof.jsonl",
        "data/babi-zh-stage12/v2-large/curriculum/*.proof.jsonl",
    ]
    for pattern in proof_globs:
        for path in sorted(glob.glob(str(ROOT / pattern))):
            name = Path(path).name
            is_dev = ".dev." in name or "-dev." in name
            split = "gen" if ".holdout." in name else "dev" if is_dev else "train"
            source = pattern.split("/")[1]
            for line in open(path, encoding="utf-8-sig"):
                if not line.strip():
                    continue
                row = json.loads(line)
                messages = row.get("messages") or []
                if len(messages) < 2:
                    continue
                question, proof = messages[0]["content"], messages[1]["content"]
                if PREFIX not in question:
                    question = PREFIX + question + "请写出推导过程。"
                write(split, source, question, proof)

    # 2. Transitive derivations.
    rng = random.Random(args.seed)
    for split, ents, lengths, target in (("train", TRAIN_ENTS, [2, 3], 30000),
                                         ("dev", TRAIN_ENTS, [2, 3], 2000),
                                         ("gen", GEN_ENTS, [4, 5, 6], 3000)):
        made = 0
        while made < target:
            q, p = transitive_case(rng, ents, rng.choice(lengths))
            if write(split, "transitive", q, p):
                made += 1

    # 3. Geometry and word-problem formulas.
    for split, big, target in (("train", False, 20000), ("dev", False, 1000), ("gen", True, 1000)):
        made = 0
        while made < target:
            level = GEOMETRY_LEVELS[made % len(GEOMETRY_LEVELS)]
            q, p = geometry_case(rng, level, big)
            if write(split, "formula", q, p):
                made += 1

    for handle in handles.values():
        handle.close()
    files = {p.name: {"rows": sum(1 for _ in p.open(encoding="utf-8")), "sha256": sha(p.read_bytes())}
             for p in sorted(OUT.glob("*.jsonl"))}
    manifest = {
        "schema": "cot-7m-v1", "status": "frozen-before-training", "seed": args.seed,
        "counts": {source: dict(splits) for source, splits in counts.items()},
        "prefix": PREFIX, "files": files,
        "notes": ["converted proof files keep their original derivation text",
                  "generated derivations list the facts and the conclusion",
                  "gen uses longer transitive chains and unseen entity names"],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": {k: dict(v) for k, v in counts.items()},
                      "files": {k: v["rows"] for k, v in files.items()}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
