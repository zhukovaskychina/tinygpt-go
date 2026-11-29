#!/usr/bin/env python3
"""Freeze a post-hoc diagnostic for seen entities in unseen unordered pairs."""
import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data/reasoning-diagnostics/answer-only-seen-pair-v1"
TRAIN = ROOT / "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build() -> tuple[list[dict], dict]:
    rows = [json.loads(line) for line in TRAIN.read_text(encoding="utf-8").splitlines() if line]
    entities: set[str] = set()
    fact_pairs: set[tuple[str, str]] = set()
    query_pairs: set[tuple[str, str]] = set()
    for row in rows:
        a, b = json.loads(row["fact_scene"])[1][0]
        entities.update((a, b))
        fact_pairs.add(tuple(sorted((a, b))))
        query_pairs.add(tuple(sorted((row["query_subject"], row["query_object"]))))

    all_pairs = {
        tuple(sorted((a, b)))
        for i, a in enumerate(sorted(entities))
        for b in sorted(entities)[i + 1 :]
    }
    unseen = sorted(all_pairs - fact_pairs - query_pairs)
    anchor = tuple(sorted(("乙球", "丁球")))
    if len(entities) != 8 or len(unseen) != 8 or anchor not in unseen:
        raise SystemExit("Frozen source data no longer has the expected pair split.")
    selected = [pair for pair in unseen if pair != anchor]
    if len(selected) != 7:
        raise SystemExit("Expected seven unexposed pair groups after excluding the public anchor.")

    cases: list[dict] = []
    for i, (a, b) in enumerate(selected):
        group = f"seen-entity-unseen-pair-{i:02d}"
        directions = ((a, b, a, b, "是"), (a, b, b, a, "否"), (b, a, a, b, "否"), (b, a, b, a, "是"))
        for j, (fa, fb, qs, qo, answer) in enumerate(directions):
            fact = f"{fa}比{fb}大。"
            query = f"{qs}比{qo}大吗？"
            cases.append(
                {
                    "id": f"{group}-{j}",
                    "task": "size",
                    "difficulty": "basic",
                    "question": "请根据已知信息回答。" + fact + query,
                    "answer": answer,
                    "group": group,
                    "scene_group": group,
                    "facts": [fact],
                    "support": [fact],
                    "proof_depth": 1,
                    "split": "answer-only-repair-unseen-pair-composition",
                    "source": "posthoc-diagnostic; all entity strings occur in frozen train data; unordered pair occurs in neither fact nor query pairs",
                }
            )

    case_bytes = "".join(json.dumps(case, ensure_ascii=False, separators=(",", ":")) + "\n" for case in cases).encode("utf-8")
    manifest = {
        "schema": "answer-only-seen-entity-unseen-pair-diagnostic-v1",
        "status": "frozen-before-inference",
        "purpose": "compare familiar entity strings with repair-training-unseen pairs against entirely new entity strings; evaluation only, never training or model selection",
        "source_training_data": TRAIN.relative_to(ROOT).as_posix(),
        "source_training_sha256": sha256(TRAIN.read_bytes()),
        "source_rows": len(rows),
        "entities": sorted(entities),
        "entity_count": len(entities),
        "all_unordered_entity_pairs": len(all_pairs),
        "pairs_seen_as_fact_or_query": len(all_pairs) - len(unseen),
        "withheld_pairs": [["乙球", "丁球"] if pair == anchor else list(pair) for pair in unseen],
        "excluded_public_anchor": ["乙球", "丁球"],
        "selected_unseen_pair_groups": [list(pair) for pair in selected],
        "group_count": len(selected),
        "cases": len(cases),
        "per_pair_directions": 4,
        "labels_per_pair": {"是": 2, "否": 2},
        "all_entities_seen_in_training": True,
        "selected_pairs_absent_from_fact_pairs_and_query_pairs": True,
        "cases_file": "cases.direct.jsonl",
        "cases_sha256": sha256(case_bytes),
        "candidate_checkpoint_eval_only": [
            "out/reasoning-expansion/semantic-contrast-v1/size/size-direct-s42/step000500.json",
            "out/reasoning-expansion/answer-only-values-ab-v2/answer-only-values-step500.json",
        ],
        "limitations": [
            "posthoc diagnostic, not a globally blind benchmark; historical training sets may overlap",
            "7 correlated direction groups are small; no statistical generalization claim",
            "only tests one-fact direct-format size relation, not multi-step reasoning or information sufficiency",
        ],
    }
    return cases, manifest


def write_or_verify(path: Path, data: bytes) -> None:
    if path.exists():
        existing = path.read_bytes()
        if existing == data:
            return
        # PowerShell's UTF-8 writer may use CRLF/BOM; normalize only that
        # presentation difference before deciding whether content changed.
        normalized = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").encode("utf-8")
        if normalized == data:
            path.write_bytes(data)
            return
        else:
            raise SystemExit(f"Refusing to overwrite different artifact: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    cases, manifest = build()
    case_bytes = "".join(json.dumps(case, ensure_ascii=False, separators=(",", ":")) + "\n" for case in cases).encode("utf-8")
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    write_or_verify(args.out_dir / "cases.direct.jsonl", case_bytes)
    write_or_verify(args.out_dir / "manifest.json", manifest_bytes)
    print(f"cases={len(cases)} groups={manifest['group_count']} sha256={manifest['cases_sha256']}")


if __name__ == "__main__":
    main()
