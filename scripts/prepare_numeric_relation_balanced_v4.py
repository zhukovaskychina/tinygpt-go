"""Prepare a label-balanced, pair-grouped numeric comparison course."""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/reasoning-size-information-multidepth/v1"
VOCAB = ROOT / "data/reasoning/vocabulary.txt"
MAX_VALUE = 20
SEED = 20261130
TRAIN_PAIRS, DEV_PAIRS, HOLDOUT_PAIRS = 147, 31, 32
HARD_HOLDOUT = {(9, 10), (9, 12), (9, 20), (10, 19), (10, 20)}
PREFIX = "推导：根据已知信息判断；答案："


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_bytes("".join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for r in rows).encode("utf-8"))


def pair_examples(a: int, b: int, split: str) -> list[dict]:
    equal = a == b
    lo, hi = sorted((a, b))
    group = f"number-equal/{a:02d}" if equal else f"number-pair/{lo:02d}/{hi:02d}"
    examples: list[tuple[str, str, str]] = []
    if equal:
        examples.extend([
            ("number-gt-no", f"{a}是否大于{a}？", "否"),
            ("number-gt-no", f"{a}比{a}大吗？", "否"),
            ("number-lt-no", f"{a}是否小于{a}？", "否"),
            ("number-lt-no", f"{a}比{a}小吗？", "否"),
            ("number-eq-yes", f"{a}和{a}相等吗？", "是"),
            ("number-eq-yes", f"{a}是否和{a}一样大？", "是"),
            ("number-eq-no", f"{a}和{a}不相等吗？", "否"),
            ("number-eq-no", f"{a}和{a}不是一样大吗？", "否"),
        ])
    else:
        examples.extend([
            ("number-gt-no", f"{lo}是否大于{hi}？", "否"),
            ("number-gt-no", f"{lo}比{hi}大吗？", "否"),
            ("number-gt-yes", f"{hi}是否大于{lo}？", "是"),
            ("number-gt-yes", f"{hi}比{lo}大吗？", "是"),
            ("number-lt-yes", f"{lo}是否小于{hi}？", "是"),
            ("number-lt-yes", f"{lo}比{hi}小吗？", "是"),
            ("number-lt-no", f"{hi}是否小于{lo}？", "否"),
            ("number-lt-no", f"{hi}比{lo}小吗？", "否"),
            ("number-eq-no", f"{lo}和{hi}相等吗？", "否"),
            ("number-eq-no", f"{hi}是否和{lo}一样大？", "否"),
        ])
    rows = []
    for i, (category, question, answer) in enumerate(examples):
        rows.append({
            "id": f"relation-{split}-{group.replace('/', '-')}-{i:02d}",
            "task": "size", "category": category, "difficulty": "numeric", "group": group,
            "split": split, "question": question, "answer": answer, "trace": "比较两个整数的实际数值",
            "messages": [{"role": "user", "content": question}, {"role": "assistant", "content": PREFIX + answer + "。"}],
        })
    return rows


def prepare(out: Path) -> dict:
    if out.exists():
        raise FileExistsError(f"Preserve existing output: {out}")
    base_train_path, base_dev_path = BASE / "train.proof.jsonl", BASE / "dev.proof.jsonl"
    base_train, base_dev = read_jsonl(base_train_path), read_jsonl(base_dev_path)
    pairs = [(a, b) for a in range(MAX_VALUE + 1) for b in range(a + 1, MAX_VALUE + 1)]
    rng = random.Random(SEED)
    ordinary = [pair for pair in pairs if pair not in HARD_HOLDOUT]
    rng.shuffle(ordinary)
    folds = {
        "train": set(ordinary[:TRAIN_PAIRS]),
        "dev": set(ordinary[TRAIN_PAIRS:TRAIN_PAIRS + DEV_PAIRS]),
        "holdout": set(ordinary[TRAIN_PAIRS + DEV_PAIRS:]) | HARD_HOLDOUT,
    }
    equal_values = list(range(MAX_VALUE + 1))
    rng.shuffle(equal_values)
    equal_folds = {"train": set(equal_values[:14]), "dev": set(equal_values[14:17]), "holdout": set(equal_values[17:])}
    if tuple(len(folds[k]) for k in ("train", "dev", "holdout")) != (147, 31, 32):
        raise ValueError("unexpected pair split sizes")
    if tuple(len(equal_folds[k]) for k in ("train", "dev", "holdout")) != (14, 3, 4):
        raise ValueError("unexpected equality split sizes")
    if set.union(*folds.values()) != set(pairs) or any(folds[x] & folds[y] for x, y in (("train", "dev"), ("train", "holdout"), ("dev", "holdout"))):
        raise ValueError("unequal pair group leakage or omission")
    if set.union(*equal_folds.values()) != set(equal_values) or any(equal_folds[x] & equal_folds[y] for x, y in (("train", "dev"), ("train", "holdout"), ("dev", "holdout"))):
        raise ValueError("equality pair group leakage or omission")
    train_values = {x for pair in folds["train"] for x in pair}
    if train_values != set(range(MAX_VALUE + 1)):
        raise ValueError(f"not all values occur in training pairs: {sorted(set(range(MAX_VALUE + 1)) - train_values)}")

    numeric = {split: [] for split in ("train", "dev", "holdout")}
    for split, group_set in folds.items():
        for a, b in sorted(group_set):
            numeric[split].extend(pair_examples(a, b, split))
    for split, values in equal_folds.items():
        for value in sorted(values):
            numeric[split].extend(pair_examples(value, value, split))
    train, dev, holdout = base_train + numeric["train"], base_dev + numeric["dev"], numeric["holdout"]

    vocab = set(VOCAB.read_text(encoding="utf-8-sig"))
    for split, rows in (("train", train), ("dev", dev), ("holdout", holdout)):
        ids = set()
        for row in rows:
            if row["id"] in ids:
                raise ValueError(f"duplicate ID in {split}")
            ids.add(row["id"])
            if set(row["question"] + row["messages"][1]["content"]) - vocab:
                raise ValueError(f"OOV characters in {split} row {row['id']}")
    if {r["group"] for r in numeric["train"]} & {r["group"] for r in numeric["dev"]}:
        raise ValueError("numeric pair crosses train/dev")
    if {r["group"] for r in numeric["train"]} & {r["group"] for r in numeric["holdout"]}:
        raise ValueError("numeric pair crosses train/holdout")
    if {r["group"] for r in numeric["dev"]} & {r["group"] for r in numeric["holdout"]}:
        raise ValueError("numeric pair crosses dev/holdout")
    if not HARD_HOLDOUT <= folds["holdout"]:
        raise ValueError("lexicographic trap probes not held out")

    out.mkdir(parents=True)
    files = {}
    for name, rows in (("train.jsonl", train), ("dev.jsonl", dev), ("numeric-holdout.jsonl", holdout)):
        path = out / name
        write_jsonl(path, rows)
        split = "holdout" if name == "numeric-holdout.jsonl" else name.removesuffix(".jsonl")
        files[name] = {"sha256": sha(path), "rows": len(rows), "numeric_rows": len(numeric[split]), "numeric_groups": len(folds[split]) + len(equal_folds[split])}
    manifest = {
        "schema": "numeric-size-relation-balanced-v1",
        "source_files": {"base_train_sha256": sha(base_train_path), "base_dev_sha256": sha(base_dev_path), "vocabulary_sha256": sha(VOCAB), "generator_sha256": sha(Path(__file__))},
        "numeric_policy": {"range_inclusive": [0, MAX_VALUE], "seed": SEED,
            "unequal_pairs_total": len(pairs), "unequal_pairs_by_split": {k: len(v) for k, v in folds.items()},
            "equality_values_by_split": {k: len(v) for k, v in equal_folds.items()},
            "numbers_seen_in_train_pairs": sorted(train_values), "heldout_numbers_unseen_in_training": [],
            "heldout_lexicographic_traps": [list(p) for p in sorted(HARD_HOLDOUT)],
            "all_orders_and_paraphrases_for_a_pair_stay_in_same_split": True,
            "class_balanced_sampling_categories": sorted({r["category"] for r in numeric["train"]}),
            "max_context": 4096, "runtime_comparator": False},
        "base_tasks": ["size", "information"], "excluded_task": "position", "files": files,
        "numeric_category_counts": {k: dict(sorted(Counter(r["category"] for r in numeric[k]).items())) for k in numeric},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "README.md").write_text(
        "# 数字大小关系均衡课程\n\n"
        "联合冻结的大小/信息多深度题，数字范围预先设为0至20。所有210个非相等无序数对和21个相等数对恰好分入一个折；训练147/14组，开发31/3组，留出32/4组。\n"
        "每个数值0至20都在训练的非相等数对中出现。留出测的是已见数值之间的未见组合；9/10、9/12等词典序陷阱留出。反向问法、比较方向和同一对的改写都跟随整对分组。\n"
        "本课程只生成是/否数值关系问题，避免上一版最大值/最小值/排序任务中的数字拷贝格式成为主要错误来源。六个训练类别按方向和标签平衡抽样。运行时没有比较器。\n"
        "0至20是本轮已声明范围，不代表模型具备0至100或任意位数的能力。前一试验的相同范围拆分已公开用于诊断；本轮训练从冻结原检查点开始，且将新拆分的留出留待模型选择后再测，所以结果作为组隔离留出，不称为完全未被研究者查看的盲测。\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "data/numeric-size-joint/v4")
    args = parser.parse_args()
    print(json.dumps(prepare(args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

