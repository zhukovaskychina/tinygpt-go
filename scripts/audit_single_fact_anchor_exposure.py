#!/usr/bin/env python3
"""Audit the frozen single-fact size dataset for the public乙/丁 pair."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/reasoning-single-fact-semantic/v2/size"
SPLITS = ("train", "dev", "dev-shared", "holdout")
FACT_RE = re.compile(r"([^。]+?)比([^。]+?)大。")
QUERY_RE = re.compile(r"([^。？]+?)比([^。？]+?)大吗？")
ANCHOR = tuple(sorted(("乙球", "丁球")))


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_split(name: str) -> tuple[dict, list[dict]]:
    path = DATA / f"{name}.direct.jsonl"
    raw = path.read_bytes()
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    return {"path": path.relative_to(ROOT).as_posix(), "bytes": len(raw), "sha256": sha256(raw)}, rows


def inspect_row(row: dict) -> tuple[str, str, str, str]:
    facts = row.get("facts", [])
    if len(facts) != 1:
        raise ValueError(f"{row.get('id')}: expected exactly one fact")
    fact = FACT_RE.findall(facts[0])
    query = QUERY_RE.findall(row["question"])
    if len(fact) != 1 or not query:
        raise ValueError(f"{row.get('id')}: relation text did not parse")
    a, b = fact[0]
    x, y = query[-1]
    if (a, b) == (x, y):
        relation = "same"
        expected = "是"
    elif (a, b) == (y, x):
        relation = "reverse"
        expected = "否"
    else:
        relation = "other"
        expected = "无法确定"
    if row.get("answer") != expected:
        raise ValueError(
            f"{row.get('id')}: label mismatch; fact={a}>{b}, query={x}>{y}, "
            f"expected={expected}, got={row.get('answer')}"
        )
    return a, b, x, y


def build_report() -> dict:
    split_meta: dict[str, dict] = {}
    pair_sets: dict[str, set[tuple[str, str]]] = {}
    split_rows: dict[str, list[dict]] = {}
    for split in SPLITS:
        metadata, rows = load_split(split)
        split_meta[split], split_rows[split] = metadata, rows
        pair_counts: Counter[tuple[str, str]] = Counter()
        relation_counts: Counter[str] = Counter()
        orientation_counts: Counter[str] = Counter()
        entities: set[str] = set()
        anchor_rows: list[dict] = []
        worlds: set[tuple[str, str]] = set()
        for row in rows:
            a, b, x, y = inspect_row(row)
            pair = tuple(sorted((a, b)))
            pair_counts[pair] += 1
            worlds.add((a, b))
            entities.update((a, b, x, y))
            relation = "same" if (a, b) == (x, y) else "reverse" if (a, b) == (y, x) else "other"
            answer = row["answer"]
            relation_counts[f"{relation}/{answer}"] += 1
            orientation_counts[f"{a}>{b} -> {x}>{y} / {answer}"] += 1
            if pair == ANCHOR:
                anchor_rows.append({"id": row["id"], "question": row["question"], "answer": answer})
        pair_sets[split] = set(pair_counts)
        split_meta[split].update(
            {
                "rows": len(rows),
                "unordered_fact_pairs": len(pair_counts),
                "directed_fact_worlds": len(worlds),
                "entities": sorted(entities),
                "relation_label_counts": dict(sorted(relation_counts.items())),
                "anchor_pair_rows": anchor_rows,
                "anchor_pair_row_count": len(anchor_rows),
            }
        )

    overlaps = {}
    for left, right in (("train", "dev"), ("train", "holdout"), ("dev", "holdout"), ("train", "dev-shared"), ("dev-shared", "holdout")):
        overlaps[f"{left}/{right}"] = sorted("/".join(pair) for pair in pair_sets[left] & pair_sets[right])

    training = split_meta["train"]
    heldout = split_meta["holdout"]
    train_names = set(training["entities"])
    anchor_names_seen = all(name in train_names for name in ANCHOR)
    train_anchor_rows = training["anchor_pair_row_count"]
    holdout_anchor_rows = heldout["anchor_pair_row_count"]
    if train_anchor_rows != 0 or holdout_anchor_rows == 0 or not anchor_names_seen:
        raise ValueError(
            "anchor exposure invariant failed: expected seen component names, "
            "no training pair rows, and heldout rows"
        )
    if overlaps["train/holdout"]:
        raise ValueError(f"train and holdout share fact pairs: {overlaps['train/holdout']}")

    return {
        "schema": "single-fact-size-anchor-exposure-audit-v1",
        "anchor_pair": list(ANCHOR),
        "result": {
            "entity_names_seen_in_train": anchor_names_seen,
            "unordered_anchor_pair_rows_in_train": train_anchor_rows,
            "unordered_anchor_pair_rows_in_holdout": holdout_anchor_rows,
            "train_holdout_fact_pair_overlap": len(overlaps["train/holdout"]),
            "conclusion": "The component names were seen in training but the unordered 乙球/丁球 fact pair was withheld. The exact anchor is an unseen-pair composition generalization test in this frozen data contract, not a missing-character or unseen-name test. This exposure fact identifies the generalization demand; by itself it does not prove a unique internal mechanism for the model error.",
        },
        "splits": split_meta,
        "unordered_fact_pair_overlap": overlaps,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, help="write JSON report; existing paths are preserved")
    args = parser.parse_args()
    try:
        report = build_report()
        raw = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            output = args.out if args.out.is_absolute() else ROOT / args.out
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(raw)
            print(f"wrote {output.relative_to(ROOT) if output.is_relative_to(ROOT) else output}")
        print(raw, end="")
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"audit failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
