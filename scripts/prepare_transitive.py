#!/usr/bin/env python3
"""Transitive size relations over a small directed graph.

Train: 2-3 edges, entities 甲乙丙丁戊己庚辛.
Gen:   4-6 edges, unseen entities 东西南北中上下.

Facts mix "X比Y大" and "Y比X小". Queries ask X and Y; answers are
"X比Y大", "X比Y小" or "无法确定", computed by reachability.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
OUT = ROOT / "data/transitive-7m/v1"
PREFIX = "【推理】"
TRAIN_ENTS = list("甲乙丙丁戊己庚辛")
GEN_ENTS = list("东西南北中上下")
KINDS = [("chain", 50_000), ("mixed-direction", 50_000), ("incomparable", 40_000),
         ("branch", 30_000), ("distractor", 30_000)]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qhash(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def reachable(edges: list[tuple[str, str]], u: str, v: str) -> bool:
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


def answer_for(edges: list[tuple[str, str]], u: str, v: str) -> str:
    if reachable(edges, u, v):
        return f"{u}比{v}大。"
    if reachable(edges, v, u):
        return f"{u}比{v}小。"
    return "无法确定。"


def fact_text(edges: list[tuple[str, str]], rng: random.Random) -> list[str]:
    facts = []
    for a, b in edges:
        if rng.random() < 0.5:
            facts.append(f"{a}比{b}大")
        else:
            facts.append(f"{b}比{a}小")
    return facts


def make_dialogue(kind: str, rng: random.Random, ents: list[str], length: int) -> tuple[str, str]:
    if kind == "incomparable":
        half = max(1, length // 2)
        left = rng.sample(ents, half + 1)
        rest = [e for e in ents if e not in left]
        right = rng.sample(rest, min(len(rest), length - half + 1))
        edges = [(left[i], left[i + 1]) for i in range(len(left) - 1)]
        edges += [(right[i], right[i + 1]) for i in range(len(right) - 1)]
        u, v = rng.choice(left), rng.choice(right)
    elif kind == "branch":
        length = min(length, len(ents) - 2)
        nodes = rng.sample(ents, length + 2)
        leaf_a, leaf_b, base = nodes[0], nodes[1], nodes[2]
        edges = [(leaf_a, base), (leaf_b, base)]
        for i in range(3, len(nodes)):
            edges.append((nodes[i - 1], nodes[i]))
        u, v = leaf_a, leaf_b
    else:
        nodes = rng.sample(ents, length + 1)
        edges = [(nodes[i], nodes[i + 1]) for i in range(length)]
        if kind == "distractor":
            extra = rng.sample(ents, 2)
            if extra[0] != extra[1]:
                edges.append((extra[0], extra[1]))
        u, v = rng.sample(nodes, 2)
    facts = fact_text(edges, rng)
    question = PREFIX + "请根据已知信息回答。" + "。".join(facts) + f"。{u}和{v}谁大？"
    return question, answer_for(edges, u, v)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261206)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving existing transitive package: {OUT}")
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True)
    handles = {split: (OUT / f"{split}.jsonl").open("w", encoding="utf-8") for split in ("train", "dev", "gen")}
    counts = {kind: {"train": 0, "dev": 0, "gen": 0} for kind, _ in KINDS}
    seen: set[str] = set()

    def write(split: str, kind: str, ents: list[str], length: int) -> bool:
        question, answer = make_dialogue(kind, kind_rng, ents, length)
        text = question + "\n" + answer
        missing = sorted({c for c in text if c not in vocab})
        if missing:
            raise ValueError(f"{kind} uses out-of-vocabulary characters: {missing}")
        if text in seen:
            return False
        seen.add(text)
        row = {"kind": kind, "messages": [{"role": "user", "content": question},
                                          {"role": "assistant", "content": answer}]}
        handles[split].write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        counts[kind][split] += 1
        return True

    for kind, total in KINDS:
        kind_rng = random.Random(args.seed * 1000 + qhash(kind) % 1000)
        made = 0
        while made < total:
            length = kind_rng.choice([2, 3])
            # 80% train, 10% dev; each kind is kept separate for the manifest.
            if write("train", kind, TRAIN_ENTS, length):
                made += 1
        dev_made = 0
        while dev_made < 1000:
            if write("dev", kind, TRAIN_ENTS, kind_rng.choice([2, 3])):
                dev_made += 1
        gen_made = 0
        while gen_made < 1000:
            if write("gen", kind, GEN_ENTS, kind_rng.choice([4, 5, 6])):
                gen_made += 1
    for handle in handles.values():
        handle.close()

    files = {p.name: {"rows": sum(1 for _ in p.open(encoding="utf-8")), "sha256": sha(p.read_bytes())}
             for p in sorted(OUT.glob("*.jsonl"))}
    manifest = {
        "schema": "transitive-7m-v1", "status": "frozen-before-training", "seed": args.seed,
        "kinds": dict(KINDS), "counts": counts, "unique_questions": len(seen),
        "train_entities": "".join(TRAIN_ENTS), "gen_entities": "".join(GEN_ENTS),
        "train_chain_edges": [2, 3], "gen_chain_edges": [4, 5, 6],
        "prefix": PREFIX, "files": files,
        "notes": ["answers computed by graph reachability",
                  "gen combines longer chains and unseen entity names"],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": counts, "unique": len(seen), "files": {k: v["rows"] for k, v in files.items()}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
