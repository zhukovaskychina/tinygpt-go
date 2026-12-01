#!/usr/bin/env python3
"""E06: two-hop relation composition with held-out operator pairs.

Training uses seven of the nine ordered operator pairs over {>, =, <}.
The two held-out pairs are (> then =) and (= then <). Test sets use entity
names that never appear in training, so memorising a combo-to-answer table
cannot pass; only composing the two facts can.

Answer space: 大于 / 小于 / 等于 / 无法确定.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAMILY = ROOT / "data/reasoning-diagnostics/real-entity-bigvocab-v1/train.realall.jsonl"
OUT = ROOT / "data/reasoning-diagnostics/rule-composition-v1"
SEED = 20261201
OPS = (">", "=", "<")
HELDOUT_PAIRS = ((">", "="), ("=", "<"))
TRAIN_ROWS = 20_000
SEEN_TEST_ROWS = 1_050
HELDOUT_TEST_ROWS = 1_000
TEST_ENTITIES = 2_000
# Names must not contain characters used as template delimiters.
BLOCK = set("已知比大小和一样是什么关系？大于等于无法确定，。：")

FORMAT = {">": "比{}大", "=": "和{}一样大", "<": "比{}小"}
COMBO_ID = {"".join((a, b)): i for i, (a, b) in enumerate((a, b) for a in OPS for b in OPS)}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def split_pair(part: str) -> tuple[str, str]:
    for suffix in ("吗？", "？", "。"):
        if part.endswith(suffix):
            part = part[:-len(suffix)]
            break
    if part.endswith(("大", "小")):
        part = part[:-1]
    left, right = part.split("比", 1)
    return left, right


def names_in(question: str) -> set[str]:
    found: set[str] = set()
    body = question
    if body.startswith("请根据已知信息回答。"):
        body = body[len("请根据已知信息回答。"):]
    elif body.startswith("已知"):
        body = body[len("已知"):]
    if body.endswith("是什么关系？"):
        body = body[:-len("是什么关系？")]
    parts = body.split("。")
    query = parts[-1]
    for part in parts[:-1]:
        if not part:
            continue
        if "比" in part:
            found |= set(split_pair(part))
        elif "和" in part and part.endswith("一样大"):
            left, right = part[:-3].split("和", 1)
            found |= {left, right}
    if "和" in query:
        found |= set(query.split("和", 1))
    elif "比" in query:
        found |= set(split_pair(query))
    return found


def compose(op1: str, op2: str) -> str:
    labels = {">": "大于", "=": "等于", "<": "小于"}
    if op1 == "=":
        return labels[op2]
    if op2 == "=":
        return labels[op1]
    if op1 == op2:
        return labels[op1]
    # A > B and B < C (or the reverse) leaves A versus C undetermined.
    return "无法确定"


def fact(a: str, op: str, b: str) -> str:
    return a + FORMAT[op].format(b) + "。"


def question(a: str, op1: str, b: str, op2: str, c: str) -> str:
    return f"已知{fact(a, op1, b)}{fact(b, op2, c)}{a}和{c}是什么关系？"


def row(a: str, op1: str, b: str, op2: str, c: str, index: int) -> dict:
    q = question(a, op1, b, op2, c)
    answer = compose(op1, op2)
    return {
        "id": f"e06-{index:06d}", "task": "rule-composition",
        "category": f"e06-{op1}{op2}", "difficulty": "two-hop",
        "answer": answer, "question": q, "template": COMBO_ID[op1 + op2], "combo": f"{op1}{op2}",
        "group": f"e06-{op1}{op2}-{index:06d}", "scene_group": f"e06-{op1}{op2}-{index:06d}",
        "messages": [{"role": "user", "content": q},
                     {"role": "assistant", "content": f"答案：{answer}。"}],
    }


def combos_for(answer: str) -> list[tuple[str, str]]:
    return [(o1, o2) for o1 in OPS for o2 in OPS
            if (o1, o2) not in HELDOUT_PAIRS and compose(o1, o2) == answer]


def generate(pool: list[str], plan: list[tuple[str, str, str]], start: int) -> list[dict]:
    """plan entries are (op1, op2, answer); entities are sampled per row."""
    rows: list[dict] = []
    rng = random.Random(SEED)
    for offset, (op1, op2, answer) in enumerate(plan):
        a, b, c = rng.sample(pool, 3)
        r = row(a, op1, b, op2, c, start + offset)
        if r["answer"] != answer:
            raise ValueError(f"compose mismatch: {op1}{op2} -> {r['answer']} != {answer}")
        rows.append(r)
    return rows


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    # Recover the entity family from the big-vocabulary training file.
    family: set[str] = set()
    for row_obj in read_jsonl(FAMILY):
        family |= names_in(row_obj["question"])
    family = {n for n in family if not (set(n) & BLOCK) and 2 <= len(n) <= 4}
    if len(family) < TEST_ENTITIES + 1000:
        raise ValueError(f"entity family too small after filtering: {len(family)}")
    family_list = sorted(family)
    random.Random(SEED).shuffle(family_list)
    test_pool = family_list[:TEST_ENTITIES]
    train_pool = family_list[TEST_ENTITIES:]

    answers = ("大于", "小于", "等于", "无法确定")
    per_answer = TRAIN_ROWS // len(answers)
    plan: list[tuple[str, str, str]] = []
    for answer in answers:
        options = combos_for(answer)
        if not options:
            raise ValueError(f"no training combos for answer {answer}")
        for i in range(per_answer):
            op1, op2 = options[i % len(options)]
            plan.append((op1, op2, answer))
    random.Random(SEED).shuffle(plan)

    OUT.mkdir(parents=True)
    files: dict[str, str] = {}
    train = generate(train_pool, plan, 0)
    train_entities = {n for r in train for n in names_in(r["question"])}
    if not train_entities <= set(train_pool):
        raise ValueError("training entities leak outside the training pool")
    files["train.jsonl"] = write_jsonl(OUT / "train.jsonl", train)

    seen_combos = [(o1, o2) for o1 in OPS for o2 in OPS if (o1, o2) not in HELDOUT_PAIRS]
    seen_plan: list[tuple[str, str, str]] = []
    for i in range(SEEN_TEST_ROWS):
        op1, op2 = seen_combos[i % len(seen_combos)]
        seen_plan.append((op1, op2, compose(op1, op2)))
    files["seen-combos.test.jsonl"] = write_jsonl(OUT / "seen-combos.test.jsonl",
                                                  generate(test_pool, seen_plan, 100_000))

    heldout_plan: list[tuple[str, str, str]] = []
    for i in range(HELDOUT_TEST_ROWS):
        op1, op2 = HELDOUT_PAIRS[i % len(HELDOUT_PAIRS)]
        heldout_plan.append((op1, op2, compose(op1, op2)))
    files["heldout-combos.test.jsonl"] = write_jsonl(OUT / "heldout-combos.test.jsonl",
                                                     generate(test_pool, heldout_plan, 200_000))

    for pair in HELDOUT_PAIRS:
        combo = pair[0] + pair[1]
        if any(r["combo"] == combo for r in train):
            raise ValueError(f"held-out pair leaked: {combo}")
    train_entities = {n for r in train for n in names_in(r["question"])}
    test_entities = {n for r in read_jsonl(OUT / "seen-combos.test.jsonl") for n in names_in(r["question"])}
    test_entities |= {n for r in read_jsonl(OUT / "heldout-combos.test.jsonl") for n in names_in(r["question"])}
    if train_entities & test_entities:
        raise ValueError("test entities overlap training entities")

    manifest = {
        "schema": "rule-composition-v1",
        "status": "frozen-before-training",
        "design": "two-hop relation chains over {>,=,<}; train on seven ordered pairs; hold out (> then =) and (= then <); test with unseen entities",
        "seed": SEED,
        "ops": list(OPS),
        "heldout_pairs": ["".join(p) for p in HELDOUT_PAIRS],
        "train_combos": ["".join(c) for c in seen_combos],
        "answers": list(answers),
        "counts": {"train": len(train), "seen_test": SEEN_TEST_ROWS, "heldout_test": HELDOUT_TEST_ROWS},
        "entities": {"family_after_filter": len(family), "train_pool": len(train_pool),
                     "test_pool": len(test_pool), "train_used": len(train_entities),
                     "test_used": len(test_entities)},
        "answer_counts": {"train": {a: sum(1 for r in train if r["answer"] == a) for a in answers}},
        "file_hashes": files,
        "limitations": [
            "two-hop only; three-hop composition is not covered",
            "the 462-name real pool and this family share the same corpora, so 'unseen entity' means unseen in this dataset",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": manifest["counts"], "entities": manifest["entities"],
                      "answer_counts": manifest["answer_counts"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
