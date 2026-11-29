#!/usr/bin/env python3
"""Freeze an entity-name/direction holdout before the rename-consistency A/B."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/rename-consistency-ab-v1"
INIT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"
TRAIN = ROOT / "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"
PERSONA = ROOT / "data/reasoning-single-fact-semantic/v2/persona.json"
PUBLIC_DIRECTIONS = ROOT / "data/reasoning-diagnostics/answer-only-values-v2/exact-anchor-and-same-pair-two-by-two.direct.jsonl"
INFO_REGRESSION = ROOT / "data/reasoning-diagnostics/answer-only-values-v2/information-regression.direct.jsonl"
PAIRS = [
	("甲雨", "乙雪"), ("丙风", "丁海"), ("戊河", "己叶"), ("庚根", "辛土"),
	("东金", "西银"), ("春珠", "夏纸"), ("红河", "蓝根"), ("绿土", "紫叶"),
]


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def jsonl_bytes(rows: list[dict]) -> bytes:
    return "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode("utf-8")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = jsonl_bytes(rows)
    path.write_bytes(raw)
    return digest(raw)


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen evaluation package: {OUT}")
    checkpoint_raw = INIT.read_bytes()
    checkpoint = json.loads(checkpoint_raw)
    vocab = set(checkpoint["vocabulary"])
    names = sorted({name for pair in PAIRS for name in pair})
    if len(names) != 16 or len(set(names)) != 16:
        raise ValueError("the eight frozen pairs must contain 16 distinct entity strings")
    missing = sorted({rune for name in names for rune in name if rune not in vocab})
    if missing:
        raise ValueError(f"checkpoint vocabulary cannot directly represent names: {missing}")

    # Scan every reasoning JSONL available in the repository, including earlier
    # train/dev/test and diagnostic files. This is a bounded local-history audit,
    # not a claim about every document or all pretraining sources ever used.
    history_files = sorted(path for folder in (ROOT / "data").glob("reasoning*")
                           for path in folder.rglob("*.jsonl") if path.is_file())
    exposures: dict[str, list[str]] = {name: [] for name in names}
    for path in history_files:
        text = path.read_text(encoding="utf-8-sig")
        for name in names:
            if name in text:
                exposures[name].append(path.relative_to(ROOT).as_posix())
    seen = {name: files for name, files in exposures.items() if files}
    if seen:
        raise ValueError(f"candidate entity strings already occur in reasoning JSONL history: {seen}")

    rows: list[dict] = []
    directions = [
        (0, 1, 0, 1, "是"),
        (0, 1, 1, 0, "否"),
        (1, 0, 0, 1, "否"),
        (1, 0, 1, 0, "是"),
    ]
    for pair_index, (first, second) in enumerate(PAIRS):
        group = f"rename-ab-pair-{pair_index + 1:02d}"
        entities = (first, second)
        for direction_index, (fact_subject, fact_object, query_subject, query_object, answer) in enumerate(directions):
            fact = f"{entities[fact_subject]}比{entities[fact_object]}大。"
            query = f"{entities[query_subject]}比{entities[query_object]}大吗？"
            question = f"请根据已知信息回答。{fact}{query}"
            case_seed = f"rename-consistency-ab-v1\0{group}\0{direction_index}\0{question}\0{answer}".encode()
            case_id = "rc-ab-" + hashlib.sha256(case_seed).hexdigest()[:24]
            rows.append({
                "id": case_id, "task": "size", "difficulty": "new-entity-pair-direction",
                "question": question, "answer": answer, "group": group, "template": direction_index,
                "source": "locally generated diagnostic; not training data",
                "source_version": "rename-consistency-ab-v1", "license": "Locally generated for this project",
                "split": "frozen-evaluation", "fact_scene": json.dumps(["size", [[entities[fact_subject], entities[fact_object]]]], ensure_ascii=False, separators=(",", ":")),
            })
    if len(rows) != 32 or sum(row["answer"] == "是" for row in rows) != 16 or sum(row["answer"] == "否" for row in rows) != 16:
        raise AssertionError("expected 32 balanced direction cases")

    OUT.mkdir(parents=True)
    cases_sha = write_jsonl(OUT / "new-name-directions.direct.jsonl", rows)
    public_rows = read_jsonl(PUBLIC_DIRECTIONS)
    info_rows = read_jsonl(INFO_REGRESSION)
    public_sha = write_jsonl(OUT / "public-乙丁-directions.direct.jsonl", public_rows)
    info_sha = write_jsonl(OUT / "information-regression.direct.jsonl", info_rows)
    train_raw = TRAIN.read_bytes()
    persona_raw = PERSONA.read_bytes()
    script_raw = Path(__file__).read_bytes()
    manifest = {
        "version": "rename-consistency-ab-v1",
        "created_before_training": True,
        "claim_scope": "entity strings are absent from all currently present data/reasoning*/**/*.jsonl files; not a claim about undocumented or external pretraining",
        "checkpoint": "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json",
        "checkpoint_sha256": digest(checkpoint_raw),
        "vocabulary_runes": len(vocab),
        "training_data": "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl",
        "training_data_sha256": digest(train_raw),
        "persona": "data/reasoning-single-fact-semantic/v2/persona.json",
        "persona_sha256": digest(persona_raw),
        "preparation_script": "scripts/prepare_rename_consistency_ab_v1.py",
        "preparation_script_sha256": digest(script_raw),
        "history_audit_file_count": len(history_files),
        "new_entity_pairs": [list(pair) for pair in PAIRS],
        "new_entity_strings": names,
        "direct_tokenizer_character_check": {name: all(rune in vocab for rune in name) for name in names},
        "new_name_case_count": len(rows),
        "new_name_label_counts": {label: sum(row["answer"] == label for row in rows) for label in ("是", "否")},
        "new_name_complete_direction_groups": len(PAIRS),
        "new_name_cases_sha256": cases_sha,
        "public_diagnostic_cases": "public-乙丁-directions.direct.jsonl",
        "public_diagnostic_sha256": public_sha,
        "information_regression_cases": "information-regression.direct.jsonl",
        "information_regression_count": len(info_rows),
        "information_regression_sha256": info_sha,
        "history_exposure_audit": {"files_scanned": len(history_files), "all_candidate_names_absent": True, "checked_exact_full_entity_strings": True},
    }
    raw = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    (OUT / "manifest.json").write_bytes(raw)
    print(json.dumps({"manifest_sha256": digest(raw), "case_sha256": cases_sha, "names": names, "history_jsonl_files": len(history_files), "new_cases": len(rows)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
