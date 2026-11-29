"""Create a deterministic sampler-weight diagnostic without inventing new questions."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-information-or-focus/v1/information"
SOURCE_MANIFEST = ROOT / "data/reasoning-information-or-focus/v1/manifest.json"
PERSONA = ROOT / "data/reasoning-information-or-focus/v1/persona.json"
TARGETS = {"semantic-or-outside-positive", "semantic-or-outside-negative"}
ALLOWED_COPY_FIELDS = {"id", "category", "sampling_copy", "sampling_source_id"}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_rows(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for r in rows), encoding="utf-8")


def build(out: Path) -> dict:
    if out.exists():
        raise FileExistsError(f"Preserve existing output directory: {out}")
    source_train = SOURCE / "train.direct.jsonl"
    source_dev = SOURCE / "dev.direct.jsonl"
    source_train_rows = read_rows(source_train)
    source_dev_rows = read_rows(source_dev)
    counts = Counter(row["category"] for row in source_train_rows)
    if counts != Counter({
        "semantic-in-outside": 448,
        "semantic-in-inside": 64,
        "semantic-or-outside-positive": 288,
        "semantic-or-outside-negative": 288,
        "semantic-or-inside-first": 96,
        "semantic-or-inside-second": 96,
        "semantic-not-outside": 448,
        "semantic-not-inside": 64,
    }):
        raise ValueError(f"Unexpected source categories: {dict(counts)}")
    if len({r["id"] for r in source_train_rows}) != len(source_train_rows) or len({r["question"] for r in source_train_rows}) != len(source_train_rows):
        raise ValueError("Source training rows must have unique IDs and questions")
    if any(r["category"] in TARGETS and r["answer"] not in {"是", "否"} for r in source_train_rows):
        raise ValueError("OR-outside target classes changed")

    weighted = []
    for row in source_train_rows:
        if row["category"] not in TARGETS:
            weighted.append(dict(row))
            continue
        for copy_index in range(3):
            clone = dict(row)
            clone["sampling_source_id"] = row["id"]
            clone["sampling_copy"] = copy_index
            clone["id"] = f"{row['id']}-or-outside-copy-{copy_index}"
            clone["category"] = f"{row['category']}-sampler-copy-{copy_index}"
            weighted.append(clone)
    weighted_counts = Counter(row["category"] for row in weighted)
    if len(weighted) != 2944 or len(weighted_counts) != 12 or any(
        weighted_counts[f"{cat}-sampler-copy-{copy_index}"] != 288
        for cat in TARGETS for copy_index in range(3)
    ):
        raise ValueError(f"Unexpected weighted layout: rows={len(weighted)}, categories={dict(weighted_counts)}")
    for cat in TARGETS:
        target_answers = Counter(r["answer"] for r in weighted if r["category"].startswith(f"{cat}-sampler-copy-"))
        original_answers = Counter(r["answer"] for r in source_train_rows if r["category"] == cat)
        if target_answers != Counter({label: count * 3 for label, count in original_answers.items()}):
            raise ValueError("The two outside query polarities changed under resampling")

    out.mkdir(parents=True)
    train_out = out / "train.direct.jsonl"
    dev_out = out / "dev.direct.jsonl"
    write_rows(train_out, weighted)
    dev_out.write_bytes(source_dev.read_bytes())

    source_map = {r["id"]: r for r in source_train_rows}
    grouped: dict[str, list[dict]] = {}
    for r in read_rows(train_out):
        origin = r.get("sampling_source_id", r["id"])
        grouped.setdefault(origin, []).append(r)
    if set(grouped) != set(source_map):
        raise ValueError("Weighted rows lost or invented a source ID")
    for origin, original in source_map.items():
        copies = grouped[origin]
        expected = 3 if original["category"] in TARGETS else 1
        if len(copies) != expected:
            raise ValueError(f"Wrong copy count for {origin}")
        for copy in copies:
            normalized = {k: v for k, v in copy.items() if k not in ALLOWED_COPY_FIELDS}
            original_normalized = {k: v for k, v in original.items() if k not in ALLOWED_COPY_FIELDS}
            if normalized != original_normalized:
                raise ValueError(f"A question, answer, or semantic source field changed: {origin}")
    if dev_out.read_bytes() != source_dev.read_bytes():
        raise ValueError("Development file must remain byte-identical")
    if any(r.get("sampling_copy") is not None for r in source_dev_rows):
        raise ValueError("Sampler clones must never enter development")
    if any(any("sampler-copy" in str(m.get("content", "")) for m in r["messages"]) for r in weighted):
        raise ValueError("Sampler metadata must not enter model-visible messages")

    manifest = {
        "schema": "information-or-outside-sampler-weight-v1",
        "source_manifest_sha256": sha(SOURCE_MANIFEST),
        "source_train_sha256": sha(source_train),
        "source_dev_sha256": sha(source_dev),
        "generator_sha256": sha(Path(__file__)),
        "policy": {
            "purpose": "Diagnostic resampling only; no new semantic questions or labels",
            "category_sampler": "C7 uniformly samples category then row",
            "base_categories": 8,
            "weighted_categories": 12,
            "or_outside_category_copies": 3,
            "or_outside_expected_draw_share": "6/12 = 50% (base 2/8 = 25%)",
            "question_and_answer_text_changed": False,
            "dev_copied_byte_identically": True,
            "holdout_included_or_read": False,
        },
        "files": {
            "train.direct.jsonl": {"sha256": sha(train_out), "rows": len(weighted), "unique_source_rows": len(source_train_rows), "category_counts": dict(sorted(weighted_counts.items()))},
            "dev.direct.jsonl": {"sha256": sha(dev_out), "rows": len(source_dev_rows)},
        },
        "target_source_rows": {cat: dict(Counter(r["answer"] for r in source_train_rows if r["category"] == cat)) for cat in sorted(TARGETS)},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    readme = """# OR-outside 采样权重诊断\n\n本包不生成新问答。它从`reasoning-information-or-focus/v1`原始1792题训练集构建2944行采样视图：原有两个OR候选外类别各自复制为3个仅供采样器使用的category，其余6类不变。C7均匀选category时，OR-outside总抽样概率由2/8=25%提高为6/12=50%；肯定与否定问法仍各占3个类别。题面、答案、事实和场景均不变，`id`副本带有原始ID血缘。重复行不是新增独立样本。\n\n开发640题按源文件原字节复制，不含复制行；封存留出未读取。category和复制标识只作训练元数据，不进入模型消息。训练与评分合同见manifest及`out/reasoning-expansion/information-or-boost-v1/`。\n"""
    (out / "README.md").write_text(readme, encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not args.out.is_absolute():
        args.out = ROOT / args.out
    manifest = build(args.out)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
