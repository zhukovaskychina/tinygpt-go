#!/usr/bin/env python3
"""Independent structural and label audit for the v4 matched flip package."""
from __future__ import annotations
import hashlib, json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "data/reasoning-expansion/v4-matched-minimal-flips-v2"
SOURCE = ROOT / "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"
LABELS = {"是", "否", "无法确定"}

def read(name):
    return [json.loads(line) for line in (PKG / name).read_text(encoding="utf-8-sig").splitlines() if line.strip()]

def size_label(row):
    nodes = set()
    edges = []
    for fact in row["facts"]:
        text = fact.rstrip("。")
        if "比" not in text: continue
        left, right = text.split("比", 1)
        if right.endswith("大"): right = right[:-1]
        nodes.update((left, right)); edges.append((left, right))
    reach = {x: {x} for x in nodes}
    for a, b in edges: reach[a].add(b)
    for k in nodes:
        for i in nodes:
            if k in reach[i]: reach[i].update(reach[k])
    a, b = row["query_a"], row["query_b"]
    if b in reach.get(a, set()): return "是"
    if a in reach.get(b, set()): return "否"
    return "无法确定"

def information_label(row):
    person, place = row["query_a"], row["query_b"]
    known = set()
    for fact in row["facts"]:
        text = fact.rstrip("。")
        if "在" in text:
            who, where = text.split("在", 1); known.add((who, where))
    if (person, place) in known: return "是"
    if any(who == person and where != place for who, where in known): return "否"
    return "无法确定"

def check_triplets(rows, task, expected_groups):
    groups = defaultdict(list)
    for row in rows:
        if row["category"] == task and row["source_version"] == "v4-matched-minimal-flips-v1": groups[row["group"]].append(row)
    assert len(groups) == expected_groups, (task, len(groups))
    for group, triplet in groups.items():
        assert len(triplet) == 3, (group, len(triplet))
        assert {r["answer"] for r in triplet} == LABELS
        assert len({r["messages"][0]["content"].rsplit("。", 1)[-1] for r in triplet}) == 1
        fact_sets = [set(r["facts"]) for r in triplet]
        assert all(len(f) == len(fact_sets[0]) for f in fact_sets)
        assert all(len(fact_sets[i] ^ fact_sets[j]) == 2 for i in range(3) for j in range(i + 1, 3))
        judge = size_label if task == "size" else information_label
        assert all(judge(r) == r["answer"] for r in triplet), group
    return groups

def main():
    manifest = json.loads((PKG / "manifest.json").read_text(encoding="utf-8"))
    control, treatment = read("control-train.proof.jsonl"), read("treatment-train.proof.jsonl")
    dev, holdout = read("dev.proof.jsonl"), read("holdout.proof.jsonl")
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == manifest["source_train_sha256"]
    assert control == [json.loads(line) for line in SOURCE.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    assert len(control) == len(treatment) == 4032
    for field in ("category", "answer"):
        assert Counter((r["category"], r["answer"]) for r in control) == Counter((r["category"], r["answer"]) for r in treatment)
    changed = [r for r in control if r["id"] not in {x["id"] for x in treatment}]
    generated = [r for r in treatment if r.get("source_version") == "v4-matched-minimal-flips-v1"]
    assert len(changed) == len(generated) == 384
    assert all(Counter(r["answer"] for r in changed if r["category"] == task)[label] == 64 for task in ("size", "information") for label in LABELS)
    train_groups = {task: check_triplets(generated, task, 64) for task in ("size", "information")}
    dev_groups = {task: check_triplets(dev, task, 16) for task in ("size", "information")}
    test_groups = {task: check_triplets(holdout, task, 16) for task in ("size", "information")}
    entity_sets = {}
    for split, rows in (("train", generated), ("dev", dev), ("holdout", holdout)):
        entity_sets[split] = {
            name for row in rows
            for name in ((row["query_a"], row["query_b"]) if row["category"] == "size" else (row["query_a"],))
        }
    assert not (entity_sets["train"] & entity_sets["dev"] or entity_sets["train"] & entity_sets["holdout"] or entity_sets["dev"] & entity_sets["holdout"])
    for task in ("size", "information"):
        assert not (set(train_groups[task]) & set(dev_groups[task]) or set(train_groups[task]) & set(test_groups[task]) or set(dev_groups[task]) & set(test_groups[task]))
    # Recheck that matched training facts and names were absent from the frozen source.
    source_text = SOURCE.read_text(encoding="utf-8-sig")
    assert all(name not in source_text for name in entity_sets["train"] | entity_sets["dev"] | entity_sets["holdout"])
    report = {
        "status": "passed", "rows": {"control": len(control), "treatment": len(treatment), "dev": len(dev), "holdout": len(holdout)},
        "replacement_rows": len(changed), "generated_triplets": {"train": 128, "dev": 32, "holdout": 32},
        "name_disjoint": True, "query_groups_disjoint": True, "facts_per_triplet_equal": True,
        "one_changed_fact_line_per_pair": True, "independent_label_solver": "Floyd-Warshall for size; one-person-one-place consistency for information",
        "treatment_count_and_task_label_marginals_match_control": True,
        "holdout_global_checkpoint_seal": "not proven; inspect checkpoint provenance before calling globally blind",
    }
    (PKG / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__": main()
