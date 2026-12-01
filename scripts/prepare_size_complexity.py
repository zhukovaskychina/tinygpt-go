#!/usr/bin/env python3
"""Match the public size-test complexity distribution, with disjoint entities.

Public size test: 2/4/6/8/10 facts per question, 16 entities of the form
甲球 / 小甲球, proof targets. This package generates the same distribution with
entity names that never appear in the public test, so a model trained here can
be evaluated on the public 528 to answer: can the current model learn the
public distribution at all?
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/size-complexity-v1"
VOCAB = ROOT / "out/reasoning-expansion/real-bigvocab-v1/init-bigvocab-warm.json"
SEED = 20261201
TRAIN_ROWS = 20_000
DEV_ROWS = 2_000
TEST_ROWS = 2_000
POOL = list("青白黑红绿蓝紫灰金银铜铁花草木石山水云雨雪风星月天地海河湖江林森沙岛岸峰谷洞井泉溪潮春夏秋冬东西南北中")
TRAIN_CHARS = POOL[:39]
HELD_CHARS = POOL[39:]
FACT_COUNTS = (2, 4, 6, 8, 10)
FACT_WEIGHTS = (36, 60, 180, 132, 120)
PREFIX = "请根据已知信息回答。"
PROOF = "推导：根据已知信息判断；答案：{}。"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def names_for(chars: list[str]) -> list[str]:
    return [c + "球" for c in chars] + ["小" + c + "球" for c in chars]


def closure(facts: list[tuple[str, str]]) -> dict[str, set[str]]:
    adj: dict[str, set[str]] = {}
    for a, b in facts:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set())

    def reach_from(start: str) -> set[str]:
        seen: set[str] = set()
        stack = [start]
        while stack:
            node = stack.pop()
            for nxt in adj.get(node, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen

    return {node: reach_from(node) for node in adj}


def pick_facts(rng: random.Random, entities: list[str], k: int) -> list[tuple[str, str]]:
    order = entities[:]
    rng.shuffle(order)
    rank = {name: i for i, name in enumerate(order)}
    facts = []
    for _ in range(k):
        a, b = rng.sample(entities, 2)
        if rank[a] > rank[b]:
            a, b = b, a
        facts.append((a, b))
    return facts


def make_row(rng: random.Random, names: list[str], index: int, want: str) -> dict | None:
    k = rng.choices(FACT_COUNTS, weights=FACT_WEIGHTS)[0]
    entities = rng.sample(names, min(16, len(names)))
    for _ in range(30):
        facts = pick_facts(rng, entities, k)
        reach = closure(facts)
        pairs = [(x, y) for x in entities for y in entities if x != y]
        if want == "是":
            candidates = [(x, y) for x, y in pairs if y in reach.get(x, set())]
        elif want == "否":
            candidates = [(x, y) for x, y in pairs if x in reach.get(y, set())]
        else:
            candidates = [(x, y) for x, y in pairs
                          if y not in reach.get(x, set()) and x not in reach.get(y, set())]
        if candidates:
            x, y = rng.choice(candidates)
            break
    else:
        return None
    fact_text = "".join(f"{a}比{b}大。" for a, b in facts)
    question = f"{PREFIX}{fact_text}{x}比{y}大吗？"
    group = f"size-complexity-{index:06d}"
    return {
        "id": f"scx-{index:06d}", "task": "size", "difficulty": f"facts-{k}",
        "answer": want, "question": question, "template": k,
        "group": group, "scene_group": group,
        "messages": [{"role": "user", "content": question},
                     {"role": "assistant", "content": PROOF.format(want)}],
    }


def generate(rows: int, names: list[str], start: int) -> list[dict]:
    rng = random.Random(SEED + start)
    out: list[dict] = []
    classes = ("是", "否", "无法确定")
    while len(out) < rows:
        want = classes[len(out) % 3]
        row = make_row(rng, names, start + len(out), want)
        if row is not None:
            out.append(row)
    return out


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    vocab = set(json.loads(VOCAB.read_text(encoding="utf-8-sig"))["vocabulary"])
    missing = [c for c in POOL if c not in vocab]
    if missing:
        raise ValueError(f"characters missing from vocabulary: {missing}")
    test_entities = {"甲球", "乙球", "丙球", "丁球", "戊球", "己球", "庚球", "辛球",
                     "小甲球", "小乙球", "小丙球", "小丁球", "小戊球", "小己球", "小庚球", "小辛球"}
    train_names = names_for(TRAIN_CHARS)
    held_names = names_for(HELD_CHARS)
    if set(train_names) & test_entities or set(held_names) & test_entities or set(train_names) & set(held_names):
        raise ValueError("entity pools overlap")

    OUT.mkdir(parents=True)
    train = generate(TRAIN_ROWS, train_names, 0)
    dev = generate(DEV_ROWS, held_names, 100_000)
    test = generate(TEST_ROWS, held_names, 200_000)
    files = {
        "train.jsonl": write_jsonl(OUT / "train.jsonl", train),
        "dev.jsonl": write_jsonl(OUT / "dev.jsonl", dev),
        "test.jsonl": write_jsonl(OUT / "test.jsonl", test),
    }
    counts = {name: {f"facts-{k}": sum(1 for r in rows if r["template"] == k) for k in FACT_COUNTS}
              for name, rows in (("train", train), ("dev", dev), ("test", test))}
    manifest = {
        "schema": "size-complexity-v1",
        "status": "frozen-before-training",
        "purpose": "match the public size-test complexity distribution (2/4/6/8/10 facts) with entities disjoint from the public test",
        "seed": SEED,
        "fact_counts": list(FACT_COUNTS),
        "fact_weights": list(FACT_WEIGHTS),
        "entities": {"train": len(train_names), "heldout": len(held_names),
                     "public_test": sorted(test_entities)},
        "counts": {"train": len(train), "dev": len(dev), "test": len(test)},
        "fact_distribution": counts,
        "answer_distribution": {name: {a: sum(1 for r in rows if r["answer"] == a) for a in ("是", "否", "无法确定")}
                                for name, rows in (("train", train), ("dev", dev), ("test", test))},
        "file_hashes": files,
        "limitations": [
            "the public 528 is used as the evaluation target, so it is not a sealed holdout",
            "the new distribution keeps the same template family and entity surface form (X球 / 小X球)",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": manifest["counts"], "entities": manifest["entities"],
                      "answer_distribution": manifest["answer_distribution"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
