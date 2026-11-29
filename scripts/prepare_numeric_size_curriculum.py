"""Prepare a grouped numeric-size generalization curriculum, offline only."""
import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/reasoning-size-information-multidepth/v1"
VOCAB = ROOT / "data/reasoning/vocabulary.txt"
MAX_VALUE = 20
SEED = 20261128
TRAIN_PAIRS, DEV_PAIRS, HOLDOUT_PAIRS = 147, 31, 32
HARD_HOLDOUT = {(9, 10), (9, 12), (9, 20), (10, 19), (10, 20)}
PREFIX = "推导：根据已知信息判断；答案："


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    data = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for row in rows)
    path.write_bytes(data.encode("utf-8"))


def numeric_rows(a: int, b: int, split: str, equal: bool) -> list[dict]:
    lo, hi = sorted((a, b))
    group = f"number-equal/{a:02d}" if equal else f"number-pair/{lo:02d}/{hi:02d}"
    examples: list[tuple[str, str, str]] = []
    if equal:
        examples.extend([
            ("number-gt", f"{a}比{a}大吗？", "否"),
            ("number-lt", f"{a}小于{a}吗？", "否"),
            ("number-max", f"比较{a}和{a}，哪个数更大？", str(a)),
            ("number-max", f"在{a}和{a}中，较大的数是多少？", str(a)),
            ("number-min", f"比较{a}和{a}，哪个数更小？", str(a)),
            ("number-sort", f"把{a}和{a}按从小到大排好。", f"{a}和{a}"),
            ("number-sort", f"把{a}和{a}按从大到小排好。", f"{a}和{a}"),
            ("number-equal", f"{a}和{a}相等吗？", "是"),
            ("number-equal", f"{a}和{a}不相等吗？", "否"),
        ])
    else:
        examples.extend([
            ("number-gt", f"{a}是否大于{b}？", "否"),
            ("number-gt", f"{a}比{b}大吗？", "否"),
            ("number-gt", f"{b}是否大于{a}？", "是"),
            ("number-gt", f"{b}比{a}大吗？", "是"),
            ("number-lt", f"{a}是否小于{b}？", "是"),
            ("number-lt", f"{a}比{b}小吗？", "是"),
            ("number-lt", f"{b}是否小于{a}？", "否"),
            ("number-lt", f"{b}比{a}小吗？", "否"),
            ("number-max", f"比较{a}和{b}，哪个数更大？", str(b)),
            ("number-max", f"在{b}和{a}中，较大的数是多少？", str(b)),
            ("number-min", f"比较{b}和{a}，哪个数更小？", str(a)),
            ("number-min", f"在{a}和{b}中，较小的数是多少？", str(a)),
            ("number-sort", f"把{b}和{a}按从小到大排好。", f"{a}和{b}"),
            ("number-sort", f"把{a}和{b}按从大到小排好。", f"{b}和{a}"),
        ])
    result = []
    for index, (category, question, answer) in enumerate(examples):
        result.append({
            "id": f"numeric-{split}-{group.replace('/', '-')}-{index:02d}",
            "task": "size", "category": category, "difficulty": "numeric",
            "group": group, "split": split, "question": question, "answer": answer,
            "trace": "根据数字的大小关系比较",
            "messages": [
                {"role": "user", "content": question},
                {"role": "assistant", "content": PREFIX + answer + "。"},
            ],
        })
    return result


def prepare(out: Path) -> dict:
    if out.exists():
        raise FileExistsError(f"Preserve existing output: {out}")
    source_train = BASE / "train.proof.jsonl"
    source_dev = BASE / "dev.proof.jsonl"
    base_train, base_dev = read_jsonl(source_train), read_jsonl(source_dev)
    pairs = [(a, b) for a in range(MAX_VALUE + 1) for b in range(a + 1, MAX_VALUE + 1)]
    if not HARD_HOLDOUT <= set(pairs) or len(pairs) != 210:
        raise ValueError("unexpected pair universe or hard probes")
    rng = random.Random(SEED)
    ordinary = [pair for pair in pairs if pair not in HARD_HOLDOUT]
    rng.shuffle(ordinary)
    train_pairs = set(ordinary[:TRAIN_PAIRS])
    dev_pairs = set(ordinary[TRAIN_PAIRS:TRAIN_PAIRS + DEV_PAIRS])
    holdout_pairs = set(ordinary[TRAIN_PAIRS + DEV_PAIRS:]) | HARD_HOLDOUT
    if (len(train_pairs), len(dev_pairs), len(holdout_pairs)) != (147, 31, 32):
        raise ValueError("numeric pair split counts differ")
    equal_values = list(range(MAX_VALUE + 1))
    rng.shuffle(equal_values)
    equal_train, equal_dev, equal_holdout = set(equal_values[:14]), set(equal_values[14:17]), set(equal_values[17:])
    if (len(equal_train), len(equal_dev), len(equal_holdout)) != (14, 3, 4):
        raise ValueError("equality split counts differ")

    # Keep all questions and paraphrases of one unordered pair in exactly one fold.
    pair_folds = {"train": train_pairs, "dev": dev_pairs, "holdout": holdout_pairs}
    equality_folds = {"train": equal_train, "dev": equal_dev, "holdout": equal_holdout}
    train_values = {v for pair in train_pairs for v in pair}
    if train_values != set(range(MAX_VALUE + 1)):
        missing = sorted(set(range(MAX_VALUE + 1)) - train_values)
        raise ValueError(f"some numbers never occur in training pairs: {missing}")
    for split in ("dev", "holdout"):
        held = {v for pair in pair_folds[split] for v in pair}
        if not held <= train_values:
            raise ValueError(f"{split} contains a number absent from train: {sorted(held - train_values)}")

    numeric = {split: [] for split in ("train", "dev", "holdout")}
    for split, fold in pair_folds.items():
        for a, b in sorted(fold):
            numeric[split].extend(numeric_rows(a, b, split, equal=False))
    for split, values in equality_folds.items():
        for value in sorted(values):
            numeric[split].extend(numeric_rows(value, value, split, equal=True))

    train = base_train + numeric["train"]
    dev = base_dev + numeric["dev"]
    holdout = numeric["holdout"]
    vocab = set(VOCAB.read_text(encoding="utf-8-sig"))
    for split, rows in (("train", train), ("dev", dev), ("holdout", holdout)):
        ids, questions = set(), set()
        for row in rows:
            if row["id"] in ids:
                raise ValueError(f"duplicate ID in {split}")
            ids.add(row["id"])
            if row["task"] == "size" and row["difficulty"] == "numeric":
                if row["question"] in questions:
                    raise ValueError(f"duplicate numeric question in {split}")
                questions.add(row["question"])
            missing = set(row["question"] + row["messages"][1]["content"]) - vocab
            if missing:
                raise ValueError(f"OOV char(s) in {split}: {sorted(missing)}")
            if row["difficulty"] == "numeric" and len(row["question"].encode("utf-8")) > 180:
                raise ValueError("unexpectedly long number question")
    base_groups_train = {r["group"] for r in base_train}
    base_groups_dev = {r["group"] for r in base_dev}
    if base_groups_train & base_groups_dev:
        raise ValueError("base size/info groups overlap")
    num_groups = {split: {r["group"] for r in rows if r["difficulty"] == "numeric"} for split, rows in (("train", train), ("dev", dev), ("holdout", holdout))}
    if any(num_groups[a] & num_groups[b] for a, b in (("train", "dev"), ("train", "holdout"), ("dev", "holdout"))):
        raise ValueError("unordered pair/equality group crosses folds")
    if any(not num_groups[split] for split in num_groups):
        raise ValueError("empty numeric fold")
    if not HARD_HOLDOUT <= holdout_pairs:
        raise ValueError("critical lexical-order probes are not all held out")

    out.mkdir(parents=True)
    paths = {}
    for name, rows in (("train.jsonl", train), ("dev.jsonl", dev), ("numeric-holdout.jsonl", holdout)):
        path = out / name
        write_jsonl(path, rows)
        paths[name] = {"sha256": sha(path), "rows": len(rows), "numeric_rows": sum(r["difficulty"] == "numeric" for r in rows), "numeric_groups": len(num_groups[name.removesuffix(".jsonl")] if name != "numeric-holdout.jsonl" else num_groups["holdout"])}
    # Correct the fold key for train/dev names.
    paths["train.jsonl"]["numeric_groups"] = len(num_groups["train"])
    paths["dev.jsonl"]["numeric_groups"] = len(num_groups["dev"])
    paths["numeric-holdout.jsonl"]["numeric_groups"] = len(num_groups["holdout"])
    counts = {split: dict(sorted(Counter(r["category"] for r in rows if r["difficulty"] == "numeric").items())) for split, rows in (("train", train), ("dev", dev), ("holdout", holdout))}
    manifest = {
        "schema": "numeric-size-pair-generalization-v1",
        "source": "offline-generated numeric comparison plus frozen project-original size/information multi-depth course; no outside QA",
        "source_files": {"base_train_sha256": sha(source_train), "base_dev_sha256": sha(source_dev), "vocabulary_sha256": sha(VOCAB), "base_manifest_sha256": sha(BASE / "manifest.json"), "generator_sha256": sha(Path(__file__))},
        "numeric_policy": {
            "range_inclusive": [0, MAX_VALUE], "pair_seed": SEED,
            "unequal_pair_universe": len(pairs), "selected_unequal_pairs": len(train_pairs) + len(dev_pairs) + len(holdout_pairs),
            "train_dev_holdout_unequal_pair_counts": {"train": len(train_pairs), "dev": len(dev_pairs), "holdout": len(holdout_pairs)},
            "equality_group_counts": {"train": len(equal_train), "dev": len(equal_dev), "holdout": len(equal_holdout)},
            "all_numbers_seen_in_train_pairs": sorted(train_values), "heldout_numbers_unseen_in_training": [],
            "heldout_lexicographic_traps": [list(p) for p in sorted(HARD_HOLDOUT)],
            "all_orders_paraphrases_and_derived_questions_for_pair_same_group": True,
            "equal_pairs_reported_as_separate_groups": True,
            "runtime_rule_solver": False,
            "unused_pairs_are_not_scored": len(pairs) - len(train_pairs) - len(dev_pairs) - len(holdout_pairs),
            "max_context": 4096,
        },
        "policy": {"base_tasks": ["size", "information"], "excluded_task": "position", "neutral_target": "推导：根据已知信息判断；答案：<answer>。", "base_questions_unchanged": True, "holdout_not_in_training_or_development": True},
        "numeric_category_counts": counts,
        "files": paths,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "README.md").write_text(
        "# 数字大小比较与原两项推理联合课程\n\n"
        "数字子任务首期范围0至20。210个非相等无序数字对中，147对用于训练、31对开发、32对留出；21个相等对另外按14/3/4分组。\n"
        "训练、开发与留出中，同一无序对的正反顺序、问法和目标形式全部同组。留出对里的数字本身均在训练对中出现，重点测‘已见数字、未见组合’。\n"
        "9与10、9与12等会让字符串字典序给出错误结果的组合固定在留出。不同位数/相等类别单独计分。未选入版本的数字对不属于留出成绩。\n"
        "训练集把冻结的大小/信息多深度课程与数字题合并；只离线用整数比较器造数据和评分，运行时不提供比较规则或路由。使用固定649词表和4096上下文。\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "data/numeric-size-joint/v2")
    args = parser.parse_args()
    print(json.dumps(prepare(args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
