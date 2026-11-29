#!/usr/bin/env python3
"""Independently check the mixed identity/renamed training and held-out set."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "data/reasoning-diagnostics/mixed-name-views-v1"
SOURCE = ROOT / "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"
INIT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8-sig").splitlines() if x.strip()]


def relation(question: str) -> tuple[str, str, str, str]:
    prefix = "请根据已知信息回答。"
    assert question.startswith(prefix)
    fact, query = question[len(prefix):].split("。")
    fm = re.fullmatch(r"(.+)比(.+)大", fact)
    qm = re.fullmatch(r"(.+)比(.+)大吗？", query)
    assert fm and qm
    return fm.group(1), fm.group(2), qm.group(1), qm.group(2)


def expected(question: str) -> str:
    a, b, x, y = relation(question)
    return "是" if (a, b) == (x, y) else "否" if (a, b) == (y, x) else "无法确定"


def main() -> None:
    manifest = json.loads((PKG / "manifest.json").read_text(encoding="utf-8-sig"))
    source = read_jsonl(SOURCE)
    train = read_jsonl(PKG / "train.mixed-name-views.jsonl")
    holdout = read_jsonl(PKG / "new-name-pair-and-unknown-holdout.direct.jsonl")
    mappings = json.loads((PKG / "row-mappings.json").read_text(encoding="utf-8-sig"))
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    src_names = {n for r in source for n in (r["query_subject"], r["query_object"])}
    aliases, held_names = set(manifest["training_alias_pool"]), set(manifest["heldout_names"])
    train_text = (PKG / "train.mixed-name-views.jsonl").read_text(encoding="utf-8-sig")

    assert manifest["status"] == "frozen-before-training"
    assert digest(SOURCE) == manifest["source_sha256"]
    assert len(train) == len(source) == 1600 and len(holdout) == 48 and len(mappings) == 1600
    for name, expected_hash in manifest["file_hashes"].items():
        assert digest(PKG / name) == expected_hash
    assert [r["id"] for r in source] == [r["id"] for r in train] == [r["id"] for r in mappings]
    assert aliases.isdisjoint(held_names) and aliases.isdisjoint(src_names)
    assert all(len(n) == 2 and set(n) <= vocab for n in aliases | held_names)
    assert all(n not in train_text for n in held_names)
    assert manifest["heldout_names_absent_from_training"]
    assert Counter(r["answer"] for r in source) == Counter(r["answer"] for r in train)
    assert Counter(r["category"] for r in source) == Counter(r["category"] for r in train)

    per_category = defaultdict(Counter)
    for original, renamed, rec in zip(source, train, mappings, strict=True):
        view, mapping = rec["view"], rec["mapping"]
        assert view in {"identity", "renamed"} and set(mapping) == src_names
        if view == "identity":
            assert set(mapping.items()) == {(n, n) for n in src_names}
        else:
            assert set(mapping.values()) == aliases
        per_category[original["category"]][view] += 1
        assert renamed["answer"] == original["answer"]
        assert renamed["question"] == renamed["messages"][0]["content"]
        assert expected(renamed["question"]) == renamed["answer"]
    assert dict((cat, dict(c)) for cat, c in per_category.items()) == manifest["per_category_view_counts"]
    assert all(c["identity"] == c["renamed"] for c in per_category.values())

    groups = defaultdict(list)
    for row in holdout:
        groups[row["group"]].append(row)
        assert expected(row["question"]) == row["answer"]
    used = set()
    for rows in groups.values():
        assert len(rows) == 6 and Counter(r["answer"] for r in rows) == Counter({"是": 2, "否": 2, "无法确定": 2})
        names = {n for row in rows for n in relation(row["question"])}
        assert len(names) == 3 and names <= held_names and not used & names
        used |= names
    assert len(groups) == 8 and used == held_names
    assert not ("乙球" in aliases or "丁球" in aliases)
    print(json.dumps({"status": "PASS", "train_rows": len(train), "per_category_views": dict(per_category),
                      "new_name_groups": len(groups), "holdout_rows": len(holdout),
                      "holdout_labels": dict(Counter(r["answer"] for r in holdout)),
                      "heldout_names_in_train": sorted(n for n in held_names if n in train_text), "OOV_chars": 0},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
