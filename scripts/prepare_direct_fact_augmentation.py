"""Build a small balanced direct-fact training addition and pair-disjoint diagnostics."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/reasoning-expansion/v4-all-kinds-v2"
OUT = ROOT / "data/reasoning-expansion/direct-fact-augmentation-v1"
LABELS = ("是", "否", "无法确定")
SIZE_TRAIN_GROUPS = 38
SIZE_HOLDOUT_GROUPS = 24
INFO_TRAIN_GROUPS = 38


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load(path: Path) -> tuple[list[dict], bytes]:
    raw = path.read_bytes()
    rows = [json.loads(line) for line in raw.decode("utf-8-sig").splitlines() if line.strip()]
    return rows, raw


def keyed_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def record(task: str, a: str, b: str, answer: str, fact: str, rule: str = "", variant: str = "") -> dict:
    query = f"请根据已知信息回答。{a}比{b}大吗？" if task == "size" else f"请根据已知信息回答。每个人只能在一个地方。{a}在{b}吗？"
    group = f"direct-{task}/" + keyed_hash(a + (">" if task == "size" else "@") + b)
    sentence = fact + ("。" if not fact.endswith(("。", "？")) else "")
    content = sentence if task == "size" else (rule + "。" + sentence)
    question = f"请根据已知信息回答。{content}{a}比{b}大吗？" if task == "size" else f"请根据已知信息回答。{rule}。{sentence}{a}在{b}吗？"
    if task == "size":
        question = f"请根据已知信息回答。{sentence}{a}比{b}大吗？"
    else:
        question = f"请根据已知信息回答。{rule}。{sentence}{a}在{b}吗？"
    assistant = "推导：根据已知信息判断；答案：" + answer + "。"
    variant_id = variant or answer
    record_id = f"direct-{task}-{keyed_hash(group + '|' + variant_id)[:24]}"
    return {
        "id": record_id,
        "task": task,
        "category": task,
        "difficulty": "direct-fact",
        "question": question,
        "answer": answer,
        "group": group,
        "scene_group": group,
        "facts": [fact],
        "rules": [rule] if rule else [],
        "proof_depth": 0 if answer == "无法确定" else 1,
        "support": [] if answer == "无法确定" else ["f1"],
        "source": "project-derived-direct-fact-v1",
        "split": "train-or-diagnostic",
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": assistant},
        ],
    }


def make_size(rows: list[dict]) -> tuple[list[dict], list[dict], dict]:
    pairs = sorted({(r["query_a"], r["query_b"]) for r in rows if r.get("query_a") and r.get("query_b")})
    unordered = sorted({tuple(sorted((a, b))) for a, b in pairs}, key=lambda pair: keyed_hash("size|" + "|".join(pair)))
    train_pairs = unordered[:SIZE_TRAIN_GROUPS]
    holdout_pairs = unordered[SIZE_TRAIN_GROUPS:SIZE_TRAIN_GROUPS + SIZE_HOLDOUT_GROUPS]
    entities = sorted({name for row in rows for name in (row.get("query_a", ""), row.get("query_b", "")) if name})

    def three_rows(a: str, b: str) -> list[dict]:
        third = next(name for name in entities if name not in (a, b))
        return [
            record("size", a, b, "是", f"{a}比{b}大", variant="yes"),
            record("size", a, b, "否", f"{b}比{a}大", variant="no"),
            record("size", a, b, "无法确定", f"{a}比{third}大", variant="unknown"),
        ]

    train = []
    for index, (x, y) in enumerate(train_pairs):
        a, b = (x, y) if int(keyed_hash("direction|" + x + "|" + y)[:2], 16) % 2 == 0 else (y, x)
        train.extend(three_rows(a, b))
    holdout = []
    for index, (a, b) in enumerate(holdout_pairs):
        holdout.extend(three_rows(a, b))
    return train, holdout, {
        "source_ordered_query_pairs": len(pairs),
        "source_unordered_query_pairs": len(unordered),
        "training_unordered_pairs": len(train_pairs),
        "heldout_unordered_pairs": len(holdout_pairs),
        "train_unordered_pair_sha256": sha256_bytes("\n".join("|".join(p) for p in train_pairs).encode()),
        "heldout_unordered_pair_sha256": sha256_bytes("\n".join("|".join(p) for p in holdout_pairs).encode()),
    }


def make_information(rows: list[dict]) -> tuple[list[dict], list[dict], dict]:
    pairs = sorted({(r["query_a"], r["query_b"]) for r in rows if r.get("query_a") and r.get("query_b")}, key=lambda pair: keyed_hash("info|" + "|".join(pair)))
    if len(pairs) != INFO_TRAIN_GROUPS + 10:
        raise ValueError(f"expected {INFO_TRAIN_GROUPS + 10} info pairs, got {len(pairs)}")
    train_pairs, holdout_pairs = pairs[:INFO_TRAIN_GROUPS], pairs[INFO_TRAIN_GROUPS:]
    people = sorted({r["query_a"] for r in rows if r.get("query_a")})
    places = sorted({r["query_b"] for r in rows if r.get("query_b")})
    rule = "每个人只能在一个地方"

    def three_rows(person: str, place: str) -> list[dict]:
        other_place = next(value for value in places if value != place)
        other_person = next(value for value in people if value != person)
        return [
            record("information", person, place, "是", f"{person}在{place}", rule, "yes"),
            record("information", person, place, "否", f"{person}在{other_place}", rule, "no"),
            record("information", person, place, "无法确定", f"{other_person}在{place}", rule, "unknown"),
        ]

    train = [row for person, place in train_pairs for row in three_rows(person, place)]
    holdout = [row for person, place in holdout_pairs for row in three_rows(person, place)]
    return train, holdout, {
        "source_query_pairs": len(pairs),
        "training_query_pairs": len(train_pairs),
        "heldout_query_pairs": len(holdout_pairs),
        "train_pair_sha256": sha256_bytes("\n".join("|".join(p) for p in train_pairs).encode()),
        "heldout_pair_sha256": sha256_bytes("\n".join("|".join(p) for p in holdout_pairs).encode()),
    }


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing augmentation directory: {OUT}")
    size_rows, size_raw = load(DATA / "size-train.proof.jsonl")
    info_rows, info_raw = load(DATA / "information-train.proof.jsonl")
    size_aug, size_hold, size_stats = make_size(size_rows)
    info_aug, info_hold, info_stats = make_information(info_rows)
    augmentation = size_aug + info_aug
    heldout = size_hold + info_hold
    augmentation_ids = [row["id"] for row in augmentation]
    if len(augmentation_ids) != len(set(augmentation_ids)):
        raise ValueError("duplicate augmentation IDs")
    if {row["group"] for row in augmentation} & {row["group"] for row in heldout}:
        raise ValueError("query-group leakage between augmentation and heldout diagnostics")
    labels = Counter((row["task"], row["answer"]) for row in augmentation)
    for task in ("size", "information"):
        if len({labels[(task, label)] for label in LABELS}) != 1:
            raise ValueError(f"unbalanced augmentation labels for {task}")

    OUT.mkdir(parents=True)
    write_jsonl(OUT / "augmentation.train.jsonl", augmentation)
    write_jsonl(OUT / "direct-holdout.jsonl", heldout)
    base, base_raw = load(DATA / "combined-train.proof.jsonl")
    merged = base + augmentation
    write_jsonl(OUT / "combined-train-augmented.proof.jsonl", merged)
    manifest = {
        "schema": "direct-fact-augmentation-and-group-disjoint-diagnostic-v1",
        "purpose": "one evidence-based data-only treatment: add balanced single-fact examples; no external corpus, no architecture or optimizer change",
        "inputs": {
            "size-train.proof.jsonl": sha256_bytes(size_raw),
            "information-train.proof.jsonl": sha256_bytes(info_raw),
            "combined-train.proof.jsonl": sha256_bytes(base_raw),
        },
        "generation": {
            "size": size_stats,
            "information": info_stats,
            "labels_per_task": {task: {label: labels[(task, label)] for label in LABELS} for task in ("size", "information")},
            "base_train_rows": len(base),
            "augmentation_rows": len(augmentation),
            "merged_train_rows": len(merged),
            "diagnostic_rows": len(heldout),
            "diagnostic_groups": len({row["group"] for row in heldout}),
            "same_query_group_overlap_train_vs_diagnostic": 0,
        },
        "files": {},
        "limitations": [
            "The direct-holdout query pairs are disjoint from the added one-fact augmentation, but the v4 base training set contains their multi-fact prompts; this is not a query-pair-blind test.",
            "The diagnostic prompts are derived from v4 training-split query symbols and are used only to distinguish direct fact retrieval from multi-fact transfer.",
            "The model runtime never calls the offline relation/assignment construction rules.",
        ],
    }
    for name in ("augmentation.train.jsonl", "direct-holdout.jsonl", "combined-train-augmented.proof.jsonl"):
        path = OUT / name
        manifest["files"][name] = {"rows": sum(1 for _ in path.open("r", encoding="utf-8")), "sha256": sha256_bytes(path.read_bytes())}
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
