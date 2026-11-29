"""Freeze the existing multi-depth size/information rows as an isolated course."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning"
TASKS = {"size", "information"}
DIFFICULTIES = {"basic", "two", "three", "variation"}
NEUTRAL_PREFIX = "推导：根据已知信息判断；答案："


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> list[dict]:
    return [json.loads(s) for s in path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]


def encode(rows: list[dict]) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for r in rows).encode("utf-8")


def prepare(out: Path) -> dict:
    if out.exists():
        raise FileExistsError(f"Preserve existing output: {out}")
    source_train_path = SOURCE / "decision-train.jsonl"
    source_dev_path = SOURCE / "dev.jsonl"
    vocabulary_path = SOURCE / "vocabulary.txt"
    source_train = load(source_train_path)
    source_dev = load(source_dev_path)
    train = [dict(r) for r in source_train if r.get("task") in TASKS]
    dev = [dict(r) for r in source_dev if r.get("task") in TASKS]
    if len(train) != 4000 or len(dev) != 400:
        raise ValueError(f"Unexpected filtered row totals: train={len(train)}, dev={len(dev)}")
    for rows, split in ((train, "train"), (dev, "dev")):
        ids, questions, groups = set(), set(), set()
        for r in rows:
            if r.get("task") not in TASKS or r.get("difficulty") not in DIFFICULTIES:
                raise ValueError("Unexpected task/difficulty in filtered rows")
            if not r.get("id") or not r.get("group") or r.get("id") in ids or r.get("question") in questions:
                raise ValueError(f"Duplicate or missing identity in {split}")
            if r.get("answer") not in {"是", "否", "无法确定"}:
                raise ValueError("Unexpected answer class")
            # The source files themselves define these folds; add provenance metadata only.
            r["split"] = split
            ids.add(r["id"]); questions.add(r["question"]); groups.add(r["group"])
            # Keep every model-visible question byte-for-byte; use one neutral answer protocol.
            msgs = r.get("messages")
            if not isinstance(msgs, list) or len(msgs) != 2 or msgs[0].get("content") != r["question"]:
                raise ValueError("Unexpected source message schema")
            r["messages"] = [msgs[0], {"role": "assistant", "content": NEUTRAL_PREFIX + r["answer"] + "。"}]
        if len(ids) != len(rows):
            raise ValueError(f"Duplicate IDs in {split}")
    train_groups = {r["group"] for r in train}
    dev_groups = {r["group"] for r in dev}
    if train_groups & dev_groups:
        raise ValueError("A core source scene crosses train/dev")
    counts = {
        "train_task_difficulty": dict(sorted(Counter(f"{r['task']}/{r['difficulty']}" for r in train).items())),
        "dev_task_difficulty": dict(sorted(Counter(f"{r['task']}/{r['difficulty']}" for r in dev).items())),
        "train_task_label": dict(sorted(Counter(f"{r['task']}/{r['answer']}" for r in train).items())),
        "dev_task_label": dict(sorted(Counter(f"{r['task']}/{r['answer']}" for r in dev).items())),
        "train_difficulty_depth": dict(sorted(Counter(f"{r['task']}/{r['difficulty']}/{r.get('proof_depth','unspecified')}" for r in train).items())),
    }
    if set(counts["train_task_difficulty"].values()) != {200, 600} or set(counts["dev_task_difficulty"].values()) != {50}:
        raise ValueError("Unexpected course category balance")
    # Preserve the leading LF token; the project vocabulary intentionally includes it.
    vocab = vocabulary_path.read_text(encoding="utf-8-sig")
    if len(vocab) != 647 or len(set(vocab)) != 647:
        raise ValueError("Source vocabulary differs from frozen 649-token baseline")
    known = set(vocab)
    for row in train + dev:
        for message in row["messages"]:
            missing = set(message["content"]) - known
            if missing:
                raise ValueError(f"OOV characters: {sorted(missing)}")
    out.mkdir(parents=True)
    train_path, dev_path = out / "train.proof.jsonl", out / "dev.proof.jsonl"
    train_path.write_bytes(encode(train)); dev_path.write_bytes(encode(dev))
    manifest = {
        "schema": "size-information-multidepth-course-v1",
        "source": "project-original synthetic reasoning rows; only size/information selected; no external text",
        "source_files": {
            "decision_train_sha256": sha(source_train_path),
            "dev_sha256": sha(source_dev_path),
            "vocabulary_sha256": sha(vocabulary_path),
            "source_manifest_sha256": sha(SOURCE / "manifest.json"),
            "generator_sha256": sha(Path(__file__)),
        },
        "policy": {
            "selected_tasks": ["size", "information"],
            "excluded_task": "position",
            "training_only": "existing project train rows; never read source test/heldout during preparation",
            "neutral_target": "推导：根据已知信息判断；答案：<class>。",
            "development_labels_used_for_training": False,
            "new_split_or_label_generation": False,
            "core_groups_train_dev_disjoint": True,
            "model_input_question_changed": False,
            "max_context": 4096,
        },
        "counts": counts,
        "files": {
            "train.proof.jsonl": {"sha256": sha(train_path), "rows": len(train), "groups": len(train_groups)},
            "dev.proof.jsonl": {"sha256": sha(dev_path), "rows": len(dev), "groups": len(dev_groups)},
        },
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "README.md").write_text(
        "# 大小比较与信息不足多层级课程\n\n"
        "从已有项目合成语料中只选择大小与信息不足题，不包含位置任务。训练4,000条、开发400条，按原有核心场景分组，train/dev不共享场景。"
        "大小覆盖basic/two/three/variation，其中two/three为真实最短有向关系路径；信息任务的two/three主要增加无关事实，不能误称为证明深度。"
        "模型可见用户问题逐字保留，助手目标统一为中性格式“推导：根据已知信息判断；答案：…。”，不提供黄金中间步骤。"
        "数据使用原有649词表，准备阶段未读取源test。此课程只供研究训练；开发集不是新盲测，最终能力须看自由生成及原多事实公开回归。\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=ROOT / "data/reasoning-size-information-multidepth/v1")
    args = p.parse_args()
    print(json.dumps(prepare(args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
