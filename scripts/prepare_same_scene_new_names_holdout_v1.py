#!/usr/bin/env python3
"""Freeze a fresh 40-pair single-fact size transfer set before model inference."""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"
OUT = ROOT / "data/reasoning-diagnostics/same-scene-sampling-newnames-v1"
SEED = 20261129
PAIR_COUNT = 40
PREFIXES = "青紫红蓝白黑黄春夏秋冬东南西北山水林木风雨云雪河海松竹梅兰桃李星月晴霞露清晨朝溪泉湖森荷梨枫柳杏橙桥石草花金银玉珠纸叶根土鸟猫鹿虎鲸燕鹰鹤鹭梅兰"
SUFFIXES = "球猫兔鸟鱼鹿虎"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite frozen holdout directory: {OUT}")
    checkpoint = json.loads(CHECKPOINT.read_text(encoding="utf-8"))
    vocab = set(checkpoint["vocabulary"])

    # Include all local reasoning JSONL sources, including diagnostic/holdout files.
    # This is deliberately broader than the documented c65474ca training ancestry.
    source_roots = sorted(p for p in (ROOT / "data").glob("reasoning*") if p.is_dir())
    source_files = sorted({f for d in source_roots for f in d.rglob("*.jsonl")})
    source_files = [f for f in source_files if not f.is_relative_to(OUT)]
    blobs: list[bytes] = []
    source_manifest: list[dict[str, str | int]] = []
    for path in source_files:
        raw = path.read_bytes()
        blobs.append(raw)
        source_manifest.append({"path": path.relative_to(ROOT).as_posix(), "sha256": sha256(raw), "bytes": len(raw)})
    history = b"\n".join(blobs)
    seen_chars = set(history.decode("utf-8", errors="ignore"))

    candidates: list[str] = []
    for left in dict.fromkeys(PREFIXES):
        for right in dict.fromkeys(SUFFIXES):
            name = left + right
            if len(name) != 2 or any(ch not in vocab for ch in name):
                continue
            if any(ch not in seen_chars for ch in name):
                continue
            if name.encode("utf-8") in history:
                continue
            candidates.append(name)
    candidates = sorted(set(candidates))
    if len(candidates) < PAIR_COUNT * 2:
        raise SystemExit(f"only {len(candidates)} unseen two-character names remain; need {PAIR_COUNT * 2}")

    rng = random.Random(SEED)
    rng.shuffle(candidates)
    names = candidates[: PAIR_COUNT * 2]
    pairs = [(names[i], names[i + 1]) for i in range(0, len(names), 2)]
    # Avoid directional/name-position bias from the name pool ordering.
    pairs = [(a, b) if rng.randrange(2) == 0 else (b, a) for a, b in pairs]

    rows: list[dict] = []
    for group_index, (a, b) in enumerate(pairs):
        directions = [
            (a, b, a, b, "是"),
            (a, b, b, a, "否"),
            (b, a, a, b, "否"),
            (b, a, b, a, "是"),
        ]
        for direction_index, (fact_a, fact_b, query_a, query_b, answer) in enumerate(directions):
            question = f"请根据已知信息回答。{fact_a}比{fact_b}大。{query_a}比{query_b}大吗？"
            group = f"fresh-name-pair-{group_index:02d}"
            rows.append({
                "id": f"fresh-size-{group_index:02d}-{direction_index}",
                "category": f"size-label-{answer}",
                "task": "size",
                "difficulty": "basic",
                "group": group,
                "scene_group": group,
                "fact_scene": json.dumps(["size", [[fact_a, fact_b]]], ensure_ascii=False, separators=(",", ":")),
                "query_subject": query_a,
                "query_object": query_b,
                "question": question,
                "answer": answer,
                "messages": [{"role": "user", "content": question}, {"role": "assistant", "content": f"答案：{answer}。"}],
                "facts": [f"{fact_a}比{fact_b}大。"],
                "support": [f"{fact_a}比{fact_b}大。"],
                "proof_depth": 1,
                "source": "frozen post-training name holdout; generated locally; not used for training or checkpoint selection",
                "source_version": "same-scene-sampling-newnames-v1",
                "split": "sealed-eval",
                "parent_id": group,
            })

    OUT.mkdir(parents=True)
    cases_path = OUT / "holdout.direct.jsonl"
    cases_bytes = b"".join((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8") for row in rows)
    cases_path.write_bytes(cases_bytes)
    manifest = {
        "schema": "same-scene-sampling-newnames-holdout-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "created_after_training_before_any_model_forward": True,
        "seed": SEED,
        "pair_count": PAIR_COUNT,
        "question_count": len(rows),
        "generator": "scripts/prepare_same_scene_new_names_holdout_v1.py",
        "generator_sha256": sha256(Path(__file__).read_bytes()),
        "starting_checkpoint": CHECKPOINT.relative_to(ROOT).as_posix(),
        "starting_checkpoint_sha256": sha256(CHECKPOINT.read_bytes()),
        "vocabulary_sha256": sha256(checkpoint["vocabulary"].encode("utf-8")),
        "vocabulary_codepoints": len(vocab),
        "scan_scope": "all local JSONL files recursively under data/reasoning*; broader than the documented c65474ca lineage, but not external/unknown pretraining",
        "scanned_source_count": len(source_manifest),
        "scanned_sources": source_manifest,
        "name_characters_are_in_vocab": all(ch in vocab for name in names for ch in name),
        "name_characters_seen_in_scanned_local_jsonl": all(ch in seen_chars for name in names for ch in name),
        "all_complete_names_absent_from_scanned_local_jsonl": all(name.encode("utf-8") not in history for name in names),
        "all_names_two_codepoints_and_two_direct_tokens": all(len(name) == 2 and all(ch in vocab for ch in name) for name in names),
        "names": names,
        "pairs": [{"group": f"fresh-name-pair-{i:02d}", "a": a, "b": b} for i, (a, b) in enumerate(pairs)],
        "cases_sha256": sha256(cases_bytes),
        "case_file": cases_path.relative_to(ROOT).as_posix(),
        "answer_counts": {label: sum(row["answer"] == label for row in rows) for label in ("是", "否")},
        "limitations": [
            "New full name strings are absent from the scanned local reasoning JSONL corpus; each component character is present in the frozen vocabulary and appears in that corpus.",
            "The scan is broader than the known training lineage, but does not establish absence from external pretraining or undocumented historical sources.",
            "This holdout was created after the sampler A/B training, then sealed before any of the three checkpoints were evaluated on it; it is not a pre-training preregistered set and will not be used for selection or further tuning.",
        ],
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (OUT / "manifest.json").write_bytes(manifest_bytes)
    audit = {
        "schema": "same-scene-sampling-newnames-audit-v1",
        "pairs": PAIR_COUNT,
        "rows": len(rows),
        "unique_names": len(set(names)),
        "name_codepoint_lengths": sorted({len(name) for name in names}),
        "per_group_answers": {group: [row["answer"] for row in rows if row["group"] == group] for group in sorted({row["group"] for row in rows})},
        "complete_group_has_expected_two_yes_two_no": all(sum(row["answer"] == "是" for row in rows if row["group"] == group) == 2 and sum(row["answer"] == "否" for row in rows if row["group"] == group) == 2 for group in {row["group"] for row in rows}),
        "name_occurrences_in_scanned_sources": {name: sum(source.count(name.encode("utf-8")) for source in blobs) for name in names},
        "manifest_sha256": sha256(manifest_bytes),
        "cases_sha256": sha256(cases_bytes),
    }
    (OUT / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in manifest.items() if k not in {"scanned_sources", "pairs", "names"}}, ensure_ascii=False, indent=2))
    print(f"unique_names={len(set(names))} name_chars_vocab=PASS name_chars_seen=PASS full_names_absent=PASS")


if __name__ == "__main__":
    main()
