#!/usr/bin/env python3
"""Independent checks for the real-entity big-vocabulary package."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "data/reasoning-diagnostics/real-entity-bigvocab-v1"
V2 = ROOT / "data/reasoning-diagnostics/name-pool-scaling-v2"
CAP = ROOT / "data/reasoning-diagnostics/name-pool-capacity-v1"
INIT = ROOT / "out/reasoning-expansion/real-bigvocab-v1/init-bigvocab.json"
PREFIX = "请根据已知信息回答。"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def split_pair(part: str) -> tuple[str, str]:
    for suffix in ("吗？", "？", "。"):
        if part.endswith(suffix):
            part = part[:-len(suffix)]
            break
    if part.endswith("大"):
        part = part[:-1]
    left, right = part.split("比", 1)
    return left, right


def relation(question: str) -> str:
    body = question[len(PREFIX):]
    fact, query = body.split("。")
    fa, fb = split_pair(fact)
    qa, qb = split_pair(query)
    if (fa, fb) == (qa, qb):
        return "是"
    if (fa, fb) == (qb, qa):
        return "否"
    return "无法确定"


def names_in(question: str) -> set[str]:
    body = question[len(PREFIX):] if question.startswith(PREFIX) else question
    found: set[str] = set()
    for part in body.split("。"):
        found |= set(split_pair(part))
    return found


def main() -> None:
    manifest = json.loads((PKG / "manifest.json").read_text(encoding="utf-8-sig"))
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    assert manifest["status"] == "frozen-before-training"
    assert manifest["rows_per_arm"] == 20_000
    assert manifest["vocabulary_chars"] == 4158  # file has one duplicate; checkpoint adds the legacy replacement char
    assert set(manifest["file_hashes"]) == {path.name for path in PKG.glob("*.jsonl")}
    for name, digest in manifest["file_hashes"].items():
        assert sha(PKG / name) == digest, f"hash drift: {name}"
    assert sha(V2 / "new-name-holdout.direct.jsonl") == manifest["holdouts"]["synthetic_sha256"]
    assert sha(CAP / "real-name-holdout.direct.jsonl") == manifest["holdouts"]["real_sha256"]

    holdout_names: set[str] = set()
    for path in (V2 / "new-name-holdout.direct.jsonl", CAP / "real-name-holdout.direct.jsonl"):
        rows = read_jsonl(path)
        assert len(rows) == 48
        assert Counter(row["answer"] for row in rows) == {"是": 16, "否": 16, "无法确定": 16}
        for row in rows:
            assert relation(row["question"]) == row["answer"]
            holdout_names |= names_in(row["question"])
    assert len(holdout_names) == 48

    arm_names: dict[str, set[str]] = {}
    for arm, info in manifest["arms"].items():
        rows = read_jsonl(PKG / f"train.{arm}.jsonl")
        assert len(rows) == 20_000, arm
        assert len({row["id"] for row in rows}) == 20_000, arm
        assert Counter(row["answer"] for row in rows) == {"是": 6666, "否": 6667, "无法确定": 6667}, arm
        names: set[str] = set()
        for row in rows:
            assert relation(row["question"]) == row["answer"], (arm, row["id"])
            assert row["messages"][0]["content"] == row["question"]
            assert row["messages"][1]["content"] == f"答案：{row['answer']}。"
            names |= names_in(row["question"])
        assert len(names) == info["distinct_names_in_rows"], (arm, len(names))
        assert len(names) <= info["pool_size"], arm
        assert all(set(name) <= vocab for name in names), arm
        assert not (names & holdout_names), arm
        probe = read_jsonl(PKG / f"fit-probe.{arm}.jsonl")
        assert len(probe) == 96 and {row["id"] for row in probe} <= {row["id"] for row in rows}
        assert Counter(row["answer"] for row in probe) == {"是": 32, "否": 32, "无法确定": 32}
        arm_names[arm] = names
        print(f"{arm}: rows=20000 pool={info['pool_size']} distinct_used={len(names)} distinct_questions={info['distinct_questions']}")

    order = sorted(arm_names, key=lambda arm: manifest["arms"][arm]["pool_size"])
    prefix_arms = [arm for arm in order if arm != "realall"]
    for smaller, larger in zip(prefix_arms, prefix_arms[1:]):
        assert arm_names[smaller] <= arm_names[larger], f"pools are not nested: {smaller} vs {larger}"
    print(json.dumps({"status": "ok", "nested": order}, ensure_ascii=False))


if __name__ == "__main__":
    main()
