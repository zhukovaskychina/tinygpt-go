"""Rewrite only assistant rationale targets for the fixed v4 training rows."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"
INIT = ROOT / "out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json"
OUT = ROOT / "data/reasoning-expansion/v4-explicit-support-target-v1"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_target(row: dict) -> str:
    support = row.get("support") or []
    facts = row.get("facts") or []
    rules = row.get("rules") or []
    evidence: list[str] = []
    if row["task"] == "information":
        evidence.extend(rules)
    for ref in support:
        if not ref.startswith("f") or not ref[1:].isdigit():
            raise ValueError(f"unsupported support reference {ref!r} in {row['id']}")
        index = int(ref[1:]) - 1
        if index < 0 or index >= len(facts):
            raise ValueError(f"support reference {ref!r} outside facts in {row['id']}")
        evidence.append(facts[index])

    if evidence:
        rationale = "；".join(value.rstrip("。；") for value in evidence)
    else:
        qa, qb = row.get("query_a", ""), row.get("query_b", "")
        if not qa or not qb:
            raise ValueError(f"unknown case lacks query entities: {row['id']}")
        if row["task"] == "size":
            rationale = f"已知信息没有说明{qa}与{qb}的大小关系"
        else:
            rationale = f"已知信息没有说明{qa}是否在{qb}"
    return f"推导：{rationale}；答案：{row['answer']}。"


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing data directory: {OUT}")
    source_raw = SOURCE.read_bytes()
    rows = [json.loads(line) for line in source_raw.decode("utf-8-sig").splitlines() if line.strip()]
    checkpoint = json.loads(INIT.read_text(encoding="utf-8"))
    vocabulary = set(checkpoint["vocabulary"])
    output_rows: list[dict] = []
    rationale_counts = Counter()
    max_chars = 0
    for row in rows:
        original_messages = row["messages"]
        assistant_messages = [message for message in original_messages if message["role"] == "assistant"]
        if len(assistant_messages) != 1:
            raise ValueError(f"expected one assistant turn in {row['id']}")
        unknown = (row.get("answer") == "无法确定")
        target = make_target(row)
        unsupported_chars = sorted(set(target) - vocabulary)
        if unsupported_chars:
            raise ValueError(f"target OOV in {row['id']}: {unsupported_chars}")
        updated = json.loads(json.dumps(row, ensure_ascii=False))
        for message in updated["messages"]:
            if message["role"] == "assistant":
                message["content"] = target
        output_rows.append(updated)
        rationale_counts[(row["task"], "unknown" if unknown else "supported")] += 1
        max_chars = max(max_chars, len(target))

    OUT.mkdir(parents=True)
    train_path = OUT / "combined-train.explicit-support.proof.jsonl"
    with train_path.open("x", encoding="utf-8", newline="\n") as output:
        for row in output_rows:
            output.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    check_rows = [json.loads(line) for line in train_path.read_text(encoding="utf-8").splitlines()]
    for before, after in zip(rows, check_rows, strict=True):
        for key in ("id", "task", "category", "difficulty", "question", "answer", "group", "facts", "rules", "support", "split"):
            if before.get(key) != after.get(key):
                raise ValueError(f"non-target field changed for {before['id']}: {key}")
        before_user = [m["content"] for m in before["messages"] if m["role"] == "user"]
        after_user = [m["content"] for m in after["messages"] if m["role"] == "user"]
        if before_user != after_user:
            raise ValueError(f"user prompt changed for {before['id']}")

    manifest = {
        "schema": "v4-fixed-rows-explicit-support-target-v1",
        "purpose": "single-variable target experiment: preserve every training row, prompt, label, metadata and order; change only assistant rationale target",
        "source": {
            "path": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
            "sha256": digest(source_raw),
            "rows": len(rows),
        },
        "initial_checkpoint": {
            "path": str(INIT.relative_to(ROOT)).replace("\\", "/"),
            "sha256": digest(INIT.read_bytes()),
            "vocabulary_sha256": digest(checkpoint["vocabulary"].encode("utf-8")),
        },
        "output": {
            "path": str(train_path.relative_to(ROOT)).replace("\\", "/"),
            "sha256": digest(train_path.read_bytes()),
            "rows": len(output_rows),
            "max_assistant_target_codepoints": max_chars,
            "rationale_counts": {f"{task}/{kind}": count for (task, kind), count in sorted(rationale_counts.items())},
            "oov_characters": 0,
        },
        "invariants_verified": [
            "same row IDs, ordering, prompts, task labels, answer labels and fact metadata",
            "only assistant target content differs",
            "all treatment target characters exist in the pinned 649-character vocabulary",
        ],
        "limitations": [
            "This tests whether explicit support text helps fact binding; it does not test a new dataset or new task family.",
            "Existing development and opened test splits remain fixed; opened test is regression evidence, not blind evidence.",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
