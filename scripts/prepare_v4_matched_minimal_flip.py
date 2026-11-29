#!/usr/bin/env python3
"""Prepare one replacement-only, same-query fact-flip data contrast.

The treatment replaces 64 balanced three-label groups per task in the frozen
v4 training file. It does not read v4 dev/test. The control remains byte-for-
byte the original v4 training rows. All generated names are absent as complete
strings from pre-existing JSONL data and are split by entity name.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"
VOCAB = ROOT / "data/reasoning-expansion/v4-all-kinds-v2/vocabulary.txt"
OUT = ROOT / "data/reasoning-expansion/v4-matched-minimal-flips-v2"
SEED = 29011
LABELS = ("是", "否", "无法确定")
STEMS = "甲乙丙丁戊己庚辛"
NOUNS = "球兔猫鸟花木杏果枫树橙橡苹蕉杯盒灯桌书窗石衣心草星"
PLACES = ("树下", "窗边", "门口", "教室", "桌边", "桥边")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


@lru_cache(maxsize=1)
def novel_names() -> list[str]:
    used: set[str] = set()
    candidates = sorted({f"小{s}{n}" for s in STEMS for n in NOUNS} | {f"{s}{n}" for s in STEMS for n in NOUNS})
    pattern = re.compile("|".join(re.escape(name) for name in sorted(candidates, key=len, reverse=True)))
    for path in (ROOT / "data").rglob("*.jsonl"):
        if OUT in path.parents:
            continue
        try:
            raw = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            continue
        used.update(match.group(0) for match in pattern.finditer(raw))
    vocab = set(VOCAB.read_text(encoding="utf-8-sig"))
    return [name for name in candidates if name not in used and set(name) <= vocab]


def _row(task: str, group: str, label: str, query: str, facts: list[str], rules: list[str], names: list[str], difficulty: int) -> dict:
    answer = f"推导：根据已知信息判断；答案：{label}。"
    return {
        "id": f"flip-{group}-{label}", "category": task, "task": task,
        "difficulty": ["basic", "two", "three", "variation"][min(3, max(0, difficulty - 2))],
        "question": query, "answer": label, "group": group, "scene_group": group,
        "query_a": names[0], "query_b": names[1], "facts": facts, "rules": rules,
        "support": ["f1"], "proof_depth": 1 if label != "无法确定" else 0,
        "source": "project-original-minimal-fact-flip-v1", "source_version": "v4-matched-minimal-flips-v1",
        "license": "project-original; no external text copied", "split": "train",
        "messages": [{"role": "user", "content": query}, {"role": "assistant", "content": answer}],
    }


def make_size_triplet(a: str, b: str, c: str, background: list[str], group: str) -> list[dict]:
    query = f"已知信息如下：{'。'.join(background + [f'{a}比{b}大'])}。{a}比{b}大吗？"
    worlds = [([f"{a}比{b}大"], "是"), ([f"{b}比{a}大"], "否"), ([f"{a}比{c}大"], "无法确定")]
    rows = []
    for core, label in worlds:
        facts = [f"{fact}。" for fact in background + core]
        question = f"已知信息如下：{'。'.join(f.rstrip('。') for f in facts)}。{a}比{b}大吗？"
        rows.append(_row("size", group, label, question, facts, [], [a, b], len(facts)))
    return rows


def make_information_triplet(person: str, yes_place: str, no_place: str, other_person: str, background: list[str], group: str) -> list[dict]:
    rule = "每个人只能在一个地方"
    query = f"{rule}。已知信息如下：{'。'.join(background + [f'{person}在{yes_place}'])}。{person}在{yes_place}吗？"
    worlds = [(f"{person}在{yes_place}", "是"), (f"{person}在{no_place}", "否"), (f"{other_person}在{yes_place}", "无法确定")]
    rows = []
    for fact, label in worlds:
        facts = [f"{item}。" for item in background + [fact]]
        question = f"{rule}。已知信息如下：{'。'.join(f.rstrip('。') for f in facts)}。{person}在{yes_place}吗？"
        rows.append(_row("information", group, label, question, facts, [rule], [person, yes_place], len(facts)))
    return rows


def build_dataset() -> dict:
    names = novel_names()
    if len(names) < 176:
        raise ValueError(f"need at least 176 novel in-vocabulary entity names, got {len(names)}")
    train_names, dev_names, holdout_names = set(names[:100]), set(names[100:138]), set(names[138:176])
    rng = random.Random(SEED)
    def worlds(task: str, entity_pool: set[str], count: int, split: str) -> list[dict]:
        pool = sorted(entity_pool)
        out: list[dict] = []
        seen_queries: set[str] = set()
        for idx in range(count):
            group = f"{split}-{task}-{idx:03d}"
            for attempt in range(1000):
                if task == "size":
                    a, b, c = rng.sample(pool, 3)
                    query_key = f"{a}比{b}大吗？"
                    depth = (2, 4, 6, 8, 10)[idx % 5] if split == "train" else 4
                    distractors = []
                    remaining = [x for x in pool if x not in {a, b, c}]
                    for j in range(depth - 1):
                        x, y = rng.sample(remaining, 2)
                        distractors.append(f"{x}比{y}大")
                    rows = make_size_triplet(a, b, c, distractors, group)
                else:
                    person, other = rng.sample(pool, 2)
                    p, q = rng.sample(PLACES, 2)
                    query_key = f"{person}在{p}吗？"
                    depth = (3, 4, 5)[idx % 3] if split == "train" else 4
                    distractors = []
                    others = [x for x in pool if x not in {person, other}]
                    for j in range(depth - 1):
                        distractors.append(f"{rng.choice(others)}在{rng.choice(PLACES)}")
                    rows = make_information_triplet(person, p, q, other, distractors, group)
                if query_key not in seen_queries:
                    break
            else:
                raise ValueError("could not generate a unique exact query")
            question_keys = {r["messages"][0]["content"].rsplit("。", 1)[-1] for r in rows}
            if len(question_keys) != 1:
                raise AssertionError("triplet does not retain one exact final question")
            seen_queries.update(question_keys)
            out.extend(rows)
        return out

    return {
        "train_names": train_names, "dev_names": dev_names, "holdout_names": holdout_names,
        "train_size": worlds("size", train_names, 64, "train"),
        "train_information": worlds("information", train_names, 64, "train"),
        "dev_size": worlds("size", dev_names, 16, "dev"),
        "dev_information": worlds("information", dev_names, 16, "dev"),
        "holdout_size": worlds("size", holdout_names, 16, "holdout"),
        "holdout_information": worlds("information", holdout_names, 16, "holdout"),
    }


def judge(row: dict) -> str:
    if row["category"] == "size":
        a, b = row["query_a"], row["query_b"]
        edges = set()
        for fact in row["facts"]:
            if "比" in fact:
                left, right = fact.rstrip("。").split("比", 1)
                if right.endswith("大"):
                    right = right[:-1]
                edges.add((left, right))
        if (a, b) in edges: return "是"
        if (b, a) in edges: return "否"
        return "无法确定"
    person, place = row["query_a"], row["query_b"]
    locations = {f.rstrip("。").split("在", 1)[1] for f in row["facts"] if f.startswith(person + "在")}
    if place in locations: return "是"
    if locations: return "否"
    return "无法确定"


def main() -> None:
    if OUT.exists(): raise FileExistsError(f"preserving existing output: {OUT}")
    data = build_dataset()
    source_raw = SOURCE.read_bytes()
    original = [json.loads(line) for line in source_raw.decode("utf-8-sig").splitlines() if line.strip()]
    train_add = data["train_size"] + data["train_information"]
    if any(judge(row) != row["answer"] for rows in data.values() if isinstance(rows, list) for row in rows):
        raise AssertionError("independent label audit failed")
    # Remove exactly the same number of rows per task and label, chosen by stable hash.
    remove: set[str] = set()
    for task in ("size", "information"):
        for label in LABELS:
            candidates = [r for r in original if r.get("category") == task and r.get("answer") == label]
            candidates.sort(key=lambda r: hashlib.sha256((task + "\0" + label + "\0" + r["id"]).encode()).hexdigest())
            if len(candidates) < 64: raise ValueError(f"not enough replacement rows for {task}/{label}")
            remove.update(r["id"] for r in candidates[:64])
    treatment = [r for r in original if r["id"] not in remove] + train_add
    if len(treatment) != len(original): raise AssertionError("replacement changed total row count")
    OUT.mkdir(parents=True)
    def write(name: str, rows: list[dict]) -> dict:
        path = OUT / name
        raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
        path.write_bytes(raw)
        return {"rows": len(rows), "sha256": sha(raw)}
    control_info = write("control-train.proof.jsonl", original)
    treatment_info = write("treatment-train.proof.jsonl", treatment)
    files = {"control-train.proof.jsonl": control_info, "treatment-train.proof.jsonl": treatment_info}
    for split in ("dev", "holdout"):
        rows = data[f"{split}_size"] + data[f"{split}_information"]
        files[f"{split}.proof.jsonl"] = write(f"{split}.proof.jsonl", rows)
    manifest = {
        "schema": "v4-matched-minimal-flips-v1", "status": "generated-not-trained",
        "seed": SEED, "source_train_sha256": sha(source_raw), "vocabulary_sha256": sha(VOCAB.read_bytes()),
        "intervention": "replace 64 rows per task and per label with 64 exact-query matched triplets; same count and task/label marginals",
        "removed_original_ids_sha256": sha("\n".join(sorted(remove)).encode()),
        "entity_split_counts": {"train": len(data["train_names"]), "dev": len(data["dev_names"]), "holdout": len(data["holdout_names"])},
        "files": files, "labels_checked_offline": True, "runtime_solver": False,
        "dev_is_new_entity_names": True, "holdout_is_new_entity_names": True,
        "warning": "Entity names are unseen as complete strings in existing JSONL sources; component characters are known. Holdout is not globally checkpoint-sealed until all checkpoint training provenance is audited.",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
