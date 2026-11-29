#!/usr/bin/env python3
"""Freeze a 50/50 identity/renamed view of the same single-fact training rows."""
from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/mixed-name-views-v1"
TRAIN = ROOT / "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"
INIT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"
PRIOR_DIAG = ROOT / "data/reasoning-diagnostics/answer-only-values-v2/manifest.json"
PRIOR_PERM = ROOT / "data/reasoning-diagnostics/entity-permutation-transfer-v1/manifest.json"
SEED = 20261201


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
        raise FileExistsError(f"preserving existing mixed-view package: {OUT}")
    source = read_jsonl(TRAIN)
    source_text = TRAIN.read_text(encoding="utf-8-sig")
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    source_names = sorted({n for r in source for n in (r["query_subject"], r["query_object"])})
    if len(source_names) != 8 or any(len(n) != 2 for n in source_names):
        raise ValueError(f"unexpected source entities: {source_names}")

    old_diag = json.loads(PRIOR_DIAG.read_text(encoding="utf-8-sig"))
    old_perm = json.loads(PRIOR_PERM.read_text(encoding="utf-8-sig"))
    previously_used = set(old_diag["new_names"]) | set(old_perm["heldout_names"])
    previously_used |= set(old_perm["training_alias_pool"])
    stems, nouns = "甲乙丙丁戊己庚辛", "杯兔猫鸟花木杏果枫树橙橡苹蕉盒灯桌书窗石衣心草星"
    candidates = sorted({f"{s}{n}" for s in stems for n in nouns})
    candidates = [n for n in candidates if len(n) == 2 and set(n) <= vocab and n not in source_names
                  and n not in previously_used and n not in source_text]
    rng = random.Random(SEED)
    rng.shuffle(candidates)
    aliases, heldout_names = candidates[:8], candidates[8:32]
    if len(aliases) != 8 or len(heldout_names) != 24 or set(aliases) & set(heldout_names):
        raise ValueError("insufficient disjoint alias/heldout names")

    by_category: dict[str, list[int]] = defaultdict(list)
    for i, row in enumerate(source):
        by_category[row["category"]].append(i)
    augmented_indices: set[int] = set()
    for category, indices in sorted(by_category.items()):
        if len(indices) % 2:
            raise ValueError(f"category {category} must have an even row count for exact 50/50 split")
        category_rng = random.Random(SEED * 1009 + len(category))
        shuffled = indices.copy()
        category_rng.shuffle(shuffled)
        augmented_indices.update(shuffled[:len(shuffled) // 2])

    train_rows, maps = [], []
    for index, row in enumerate(source):
        view = "renamed" if index in augmented_indices else "identity"
        if view == "renamed":
            row_rng = random.Random(SEED * 100_003 + index)
            destinations = aliases.copy()
            row_rng.shuffle(destinations)
            mapping = dict(zip(source_names, destinations, strict=True))
        else:
            mapping = {name: name for name in source_names}

        def rename(text: str) -> str:
            for old, new in sorted(mapping.items(), key=lambda item: -len(item[0])):
                text = text.replace(old, new)
            return text

        question = rename(row["question"])
        messages = [{"role": m["role"], "content": rename(m["content"])} for m in row["messages"]]
        if question != messages[0]["content"]:
            raise ValueError(f"question/message mismatch at {row['id']}")
        train_rows.append({"id": row["id"], "category": row["category"], "answer": row["answer"],
                           "question": question, "messages": messages})
        maps.append({"id": row["id"], "view": view, "mapping": mapping})

    test_rows = []
    for group_index in range(8):
        a, b, c = heldout_names[group_index * 3:group_index * 3 + 3]
        specs = [(a, b, a, b, "是"), (a, b, b, a, "否"), (b, a, a, b, "否"),
                 (b, a, b, a, "是"), (a, b, a, c, "无法确定"), (a, b, c, a, "无法确定")]
        for direction, (fa, fb, qa, qb, answer) in enumerate(specs):
            fact = f"{fa}比{fb}大。"
            question = f"请根据已知信息回答。{fact}{qa}比{qb}大吗？"
            group = f"mixed-view-unseen-triple-{group_index:02d}"
            test_rows.append({"id": f"mixed-view-test-{group_index:02d}-{direction}", "task": "size",
                              "category": f"size-label-{answer}", "difficulty": "basic", "answer": answer,
                              "question": question, "group": group,
                              "messages": [{"role": "user", "content": question},
                                           {"role": "assistant", "content": f"答案：{answer}。"}]})

    OUT.mkdir(parents=True)
    hashes = {
        "train.mixed-name-views.jsonl": write_jsonl(OUT / "train.mixed-name-views.jsonl", train_rows),
        "new-name-pair-and-unknown-holdout.direct.jsonl": write_jsonl(OUT / "new-name-pair-and-unknown-holdout.direct.jsonl", test_rows),
    }
    map_path = OUT / "row-mappings.json"
    map_path.write_text(json.dumps(maps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    hashes["row-mappings.json"] = sha(map_path.read_bytes())
    (OUT / "manifest.json").write_text(json.dumps({
        "schema": "mixed-name-views-v1", "status": "frozen-before-training",
        "intervention": "per category, exactly half of the same rows retain original names and half receive a consistent bijective rename; same total rows, labels and categories",
        "seed": SEED, "source": str(TRAIN.relative_to(ROOT)).replace("\\", "/"),
        "source_sha256": sha(TRAIN.read_bytes()), "source_rows": len(source),
        "view_counts": {"identity": len(source) - len(augmented_indices), "renamed": len(augmented_indices)},
        "per_category_view_counts": {cat: {"identity": len(ids) - sum(i in augmented_indices for i in ids),
                                             "renamed": sum(i in augmented_indices for i in ids)}
                                     for cat, ids in sorted(by_category.items())},
        "training_alias_pool": aliases, "heldout_names": heldout_names,
        "heldout_groups": 8, "heldout_rows": len(test_rows), "rows_per_group": 6,
        "prior_evaluation_names_excluded": sorted(previously_used),
        "heldout_names_absent_from_training": all(n not in "\n".join(json.dumps(r, ensure_ascii=False) for r in train_rows) for n in heldout_names),
        "init": str(INIT.relative_to(ROOT)).replace("\\", "/"), "init_sha256": sha(INIT.read_bytes()),
        "file_hashes": hashes,
        "limitations": ["heldout names are unseen in these repair-training views, not claimed globally unseen to historical checkpoints",
                        "single seed and 500 updates; one trial cannot establish transferable reasoning"],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print((OUT / "manifest.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
