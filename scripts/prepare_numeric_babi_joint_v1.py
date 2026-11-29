"""Build a provenance-checked joint replay view for numeric, legacy, and bAbI tasks."""
from __future__ import annotations

import collections
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NUMERIC = ROOT / "data/numeric-size-joint/v4"
BABI = ROOT / "data/babi-zh-stage12/v1"
OUT = BABI / "joint-numeric-v1"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write(path: Path, items: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in items), encoding="utf-8")


def group_key(row: dict) -> str:
    return row.get("scene_group") or row.get("group") or row["id"]


def main() -> None:
    source = {
        "numeric_train": NUMERIC / "train.jsonl",
        "numeric_dev": NUMERIC / "dev.jsonl",
        "numeric_holdout": NUMERIC / "numeric-holdout.jsonl",
        "babi_train": BABI / "curriculum/stage2-with-stage1-replay.train.proof.jsonl",
        "babi_dev": ROOT / "out/reasoning-expansion/babi-zh-stage12-v1/eval-data/stage1-and-stage2.dev.proof.jsonl",
        "babi_holdout": ROOT / "out/reasoning-expansion/babi-zh-stage12-v1/eval-data/stage1-and-stage2.holdout.proof.jsonl",
    }
    for name, path in source.items():
        if not path.is_file():
            raise FileNotFoundError(f"missing {name}: {path}")
    vocab = BABI / "vocabulary.txt"
    numeric_vocab = ROOT / "data/reasoning/vocabulary.txt"
    if sha(vocab) != sha(numeric_vocab):
        raise ValueError("bAbI and numeric training vocabularies differ")

    loaded = {name: rows(path) for name, path in source.items()}
    train = loaded["numeric_train"] + loaded["babi_train"]
    if len({row["id"] for row in train}) != len(train):
        raise ValueError("duplicate training IDs")
    train_groups = {group_key(row) for row in train}
    if len(train_groups) != len(train):
        # Multiple paraphrases/queries in one scene are intentional and remain
        # together in this training view; only split leakage is forbidden.
        pass
    for dev_name, hold_name in (("numeric_dev", "numeric_holdout"), ("babi_dev", "babi_holdout")):
        eval_groups = {group_key(row) for row in loaded[dev_name] + loaded[hold_name]}
        if train_groups & eval_groups:
            raise ValueError(f"train/evaluation scene overlap in {dev_name}/{hold_name}")
        if {group_key(row) for row in loaded[dev_name]} & {group_key(row) for row in loaded[hold_name]}:
            raise ValueError(f"development/holdout scene overlap in {dev_name}/{hold_name}")
    categories = collections.Counter(row.get("category", "") for row in train)
    if "" in categories or len(categories) != 18:
        raise ValueError(f"expected 18 declared categories, got {categories}")
    # train-chat samples categories uniformly; document the actual row mix and
    # resulting per-update category probability explicitly.
    if any(not row.get("messages") or len(row["messages"]) != 2 for row in train):
        raise ValueError("training examples must be single-turn user/assistant rows")
    for row in train:
        if row["messages"][0]["role"] != "user" or row["messages"][1]["role"] != "assistant":
            raise ValueError("unexpected training message roles")
        if not row["messages"][1]["content"].startswith("推导：") or "；答案：" not in row["messages"][1]["content"]:
            raise ValueError("all rows must use the proof answer protocol")

    OUT.mkdir(parents=True, exist_ok=True)
    train_path = OUT / "train.jsonl"
    write(train_path, train)
    combined_dev = loaded["numeric_dev"] + loaded["babi_dev"]
    combined_holdout = loaded["numeric_holdout"] + loaded["babi_holdout"]
    dev_path, holdout_path = OUT / "combined-dev.jsonl", OUT / "combined-holdout.jsonl"
    write(dev_path, combined_dev)
    write(holdout_path, combined_holdout)
    manifest = {
        "schema": "numeric-babi-joint-replay-v1",
        "purpose": "replay original synthetic size/information and numeric relation categories while adding grounded bAbI size/information examples",
        "source_sha256": {name: sha(path) for name, path in source.items()},
        "vocabulary_sha256": sha(vocab),
        "sampling": "train-chat samples each distinct DialogExample.category uniformly; category is never model input or inference routing",
        "category_counts": dict(sorted(categories.items())),
        "category_probability_per_draw": {key: 1 / len(categories) for key in sorted(categories)},
        "rows": {"train": len(train), "numeric_dev": len(loaded["numeric_dev"]), "babi_dev": len(loaded["babi_dev"]), "numeric_holdout": len(loaded["numeric_holdout"]), "babi_holdout": len(loaded["babi_holdout"])},
        "sha256": {"train.jsonl": sha(train_path), "combined-dev.jsonl": sha(dev_path), "combined-holdout.jsonl": sha(holdout_path)},
        "group_overlap": {"train_vs_dev": 0, "train_vs_holdout": 0, "dev_vs_holdout": 0},
        "babi_replay_fraction_by_rows": len(loaded["babi_train"]) / len(train),
        "scope": "only numeric size comparison, legacy size comparison, information sufficiency, and bAbI grounded variants; no other reasoning tasks",
        "runtime_solver": False,
        "max_context": 4096,
        "holdout_used_for_training_or_selection": False,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
