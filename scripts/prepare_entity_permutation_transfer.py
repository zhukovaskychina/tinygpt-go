#!/usr/bin/env python3
"""Create one label-preserving, per-example entity-permutation training view."""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/entity-permutation-transfer-v1"
TRAIN = ROOT / "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"
INIT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"
OLD = ROOT / "data/reasoning-diagnostics/answer-only-values-v2/manifest.json"
ANCHOR = ROOT / "data/reasoning-diagnostics/answer-only-values-v2/exact-anchor-and-same-pair-two-by-two.direct.jsonl"
UNKNOWN = ROOT / "data/reasoning-diagnostics/answer-only-values-v2/old-size-unknown-regression.direct.jsonl"
SEED = 20261130


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen transfer package: {OUT}")
    rows = read_jsonl(TRAIN)
    old_manifest = json.loads(OLD.read_text(encoding="utf-8-sig"))
    init = json.loads(INIT.read_text(encoding="utf-8-sig"))
    vocab = set(init["vocabulary"])
    train_text = TRAIN.read_text(encoding="utf-8-sig")
    previous_eval_names = set(old_manifest["new_names"])
    source_names = sorted({name for row in rows for name in (row["query_subject"], row["query_object"])})
    if len(source_names) != 8 or any(len(name) != 2 for name in source_names):
        raise ValueError(f"expected the fixed eight two-rune source names, got {source_names}")

    stems = "甲乙丙丁戊己庚辛"
    nouns = "杯兔猫鸟花木杏果枫树橙橡苹蕉盒灯桌书窗石衣心草星"
    candidates = sorted({f"{stem}{noun}" for stem in stems for noun in nouns})
    candidates = [name for name in candidates if len(name) == 2 and set(name) <= vocab
                  and name not in source_names and name not in previous_eval_names and name not in train_text]
    rng = random.Random(SEED)
    rng.shuffle(candidates)
    alias_pool = candidates[:8]
    holdout_names = candidates[8:32]
    if len(alias_pool) != 8 or len(holdout_names) != 24 or len(set(alias_pool + holdout_names)) != 32:
        raise ValueError("not enough disjoint two-rune aliases for treatment and held-out cases")

    augmented: list[dict] = []
    mappings: list[dict] = []
    for index, row in enumerate(rows):
        row_rng = random.Random(SEED * 100_003 + index)
        destinations = alias_pool.copy()
        row_rng.shuffle(destinations)
        mapping = dict(zip(source_names, destinations, strict=True))
        repl = sorted(mapping.items(), key=lambda item: -len(item[0]))

        def rename(text: str) -> str:
            for old, new in repl:
                text = text.replace(old, new)
            return text

        question = rename(row["question"])
        messages = [{"role": message["role"], "content": rename(message["content"])} for message in row["messages"]]
        if messages[0]["content"] != question:
            raise ValueError(f"renamed question/message mismatch: {row['id']}")
        augmented.append({"id": row["id"], "category": row["category"], "answer": row["answer"],
                          "question": question, "messages": messages})
        mappings.append({"id": row["id"], "mapping": mapping})

    test_rows: list[dict] = []
    for group_index in range(8):
        a, b, c = holdout_names[group_index * 3:group_index * 3 + 3]
        cases = [
            (a, b, a, b, "是"), (a, b, b, a, "否"),
            (b, a, a, b, "否"), (b, a, b, a, "是"),
            (a, b, a, c, "无法确定"), (a, b, c, a, "无法确定"),
        ]
        for direction, (fa, fb, qa, qb, answer) in enumerate(cases):
            fact = f"{fa}比{fb}大。"
            question = f"请根据已知信息回答。{fact}{qa}比{qb}大吗？"
            group = f"unseen-alias-triple-{group_index:02d}"
            test_rows.append({"id": f"entity-permute-test-{group_index:02d}-{direction}", "task": "size",
                              "category": f"size-label-{answer}", "difficulty": "basic", "answer": answer,
                              "question": question, "group": group, "scene_group": group,
                              "messages": [{"role": "user", "content": question},
                                           {"role": "assistant", "content": f"答案：{answer}。"}]})

    OUT.mkdir(parents=True)
    hashes = {
        "train.entity-permuted.jsonl": write_jsonl(OUT / "train.entity-permuted.jsonl", augmented),
        "new-name-pair-and-unknown-holdout.direct.jsonl": write_jsonl(OUT / "new-name-pair-and-unknown-holdout.direct.jsonl", test_rows),
    }
    mapping_path = OUT / "entity-mappings.json"
    mapping_path.write_text(json.dumps(mappings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    hashes["entity-mappings.json"] = sha(mapping_path.read_bytes())
    held_names = set(holdout_names)
    manifest = {
        "schema": "entity-permutation-transfer-v1",
        "status": "frozen-before-training",
        "intervention": "same 1600 source rows, categories, answer labels and update budget; each row receives one deterministic bijective rename of the eight entities; no added or removed rows",
        "seed": SEED,
        "training_source": str(TRAIN.relative_to(ROOT)).replace("\\", "/"),
        "training_source_sha256": sha(TRAIN.read_bytes()),
        "training_source_rows": len(rows),
        "training_alias_pool": alias_pool,
        "heldout_names": sorted(held_names),
        "heldout_pairs": 8,
        "heldout_rows": len(test_rows),
        "heldout_rows_per_pair": 6,
        "heldout_new_names_absent_from_treatment_train": all(name not in "\n".join(json.dumps(row, ensure_ascii=False) for row in augmented) for name in held_names),
        "old_anchor_and_info_regressions": {
            "same_pair_four_direction_file": str(ANCHOR.relative_to(ROOT)).replace("\\", "/"),
            "same_pair_four_direction_sha256": sha(ANCHOR.read_bytes()),
            "size_unknown_file": str(UNKNOWN.relative_to(ROOT)).replace("\\", "/"),
            "size_unknown_sha256": sha(UNKNOWN.read_bytes()),
        },
        "init_checkpoint": str(INIT.relative_to(ROOT)).replace("\\", "/"),
        "init_sha256": sha(INIT.read_bytes()),
        "vocabulary_source": "embedded in init checkpoint; treatment alias and holdout names are checked against direct characters",
        "file_hashes": hashes,
        "limitations": ["holdout strings are unseen in this treatment dataset, not claimed globally unseen to historical checkpoints",
                        "one fixed seed and one 500-update treatment cannot establish broad generalization"],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
