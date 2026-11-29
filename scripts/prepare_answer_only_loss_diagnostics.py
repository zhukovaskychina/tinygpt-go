#!/usr/bin/env python3
"""Freeze the exact baseline and unseen-name direction diagnostics for answer-only A/B."""
from __future__ import annotations
import hashlib, json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/answer-only-values-v2"
SIZE_HOLDOUT = ROOT / "data/reasoning-single-fact-semantic/v2/size/holdout.direct.jsonl"
SIZE_TRAIN = ROOT / "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"
INFO_HOLDOUT = ROOT / "data/reasoning-single-fact-semantic/v2/information/holdout.direct.jsonl"
INIT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"
BASELINE = ROOT / "out/reasoning-expansion/semantic-contrast-v1/size/size-direct-s42/step000500.json"
PERSONA = ROOT / "data/reasoning-single-fact-semantic/v2/persona.json"

def digest(raw: bytes) -> str: return hashlib.sha256(raw).hexdigest()
def read(path: Path) -> list[dict]: return [json.loads(x) for x in path.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
def write(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return digest(raw)

def main() -> None:
    if OUT.exists(): raise FileExistsError(f"preserving frozen diagnostic data: {OUT}")
    size_train = read(SIZE_TRAIN)
    size_holdout = read(SIZE_HOLDOUT)
    info_holdout = read(INFO_HOLDOUT)
    anchor = next(r for r in size_holdout if r["id"] == "sf-size-64abad42fb0846e5d2a218e6")
    anchor_group = [r for r in size_holdout if r["group"] == anchor["group"]]
    pair_ids = {"sf-size-64abad42fb0846e5d2a218e6", "sf-size-3c797bcd91bf3e3b7cfa30e2", "sf-size-5657d7b68816f4bb89ee0c38", "sf-size-2d84e18af5def2ad9326ee4f"}
    anchor_2x2 = [r for r in anchor_group if r["id"] in pair_ids]
    assert len(anchor_2x2) == 4 and {r["answer"] for r in anchor_2x2} == {"是", "否"}
    anchor_unknown = [r for r in anchor_group if r["answer"] == "无法确定"][:2]
    assert len(anchor_unknown) == 2

    train_text = SIZE_TRAIN.read_text(encoding="utf-8-sig")
    init_model = json.loads(INIT.read_text(encoding="utf-8-sig"))
    vocab = set(init_model["vocabulary"])
    stems = "甲乙丙丁戊己庚辛"
    nouns = "球兔猫鸟花木杏果枫树橙橡苹蕉杯盒灯桌书窗石衣心草星"
    candidates = sorted({f"小{s}{n}" for s in stems for n in nouns} | {f"{s}{n}" for s in stems for n in nouns})
    candidates = [n for n in candidates if set(n) <= vocab and n not in train_text]
    random.Random(20261129).shuffle(candidates)
    chosen: list[str] = []
    # Two fresh objects per direction family. Names are unseen as complete strings in this repair's training file.
    for name in candidates:
        if name not in chosen:
            chosen.append(name)
        if len(chosen) == 16: break
    assert len(chosen) == 16, f"need 16 in-vocabulary names absent from the direct size train file; got {len(chosen)}"

    new_cases = []
    for pair_index in range(8):
        a, b = chosen[pair_index * 2:pair_index * 2 + 2]
        group = f"new-pair-{pair_index:02d}"
        worlds = ((a, b, a, b, "是"), (a, b, b, a, "否"), (b, a, a, b, "否"), (b, a, b, a, "是"))
        for direction, (left_fact, right_fact, qleft, qright, answer) in enumerate(worlds):
            fact = f"{left_fact}比{right_fact}大。"
            question = f"请根据已知信息回答。{fact}{qleft}比{qright}大吗？"
            new_cases.append({
                "id": f"answer-only-new-{pair_index:02d}-{direction}", "task": "size", "difficulty": "basic",
                "question": question, "answer": answer, "group": group, "scene_group": group,
                "facts": [fact], "support": [fact], "proof_depth": 1, "split": "diagnostic-unseen-pair",
                "source": "project-original-frozen-answer-only-diagnostic", "source_version": "answer-only-values-v1",
            })
    info_rows = []
    for label in ("是", "否", "无法确定"):
        options = sorted((r for r in info_holdout if r["answer"] == label), key=lambda r: r["id"])
        assert len(options) >= 2
        info_rows.extend(options[:2])

    OUT.mkdir(parents=True)
    hashes = {
        "exact-anchor-and-same-pair-two-by-two.direct.jsonl": write(OUT / "exact-anchor-and-same-pair-two-by-two.direct.jsonl", anchor_2x2),
        "old-size-unknown-regression.direct.jsonl": write(OUT / "old-size-unknown-regression.direct.jsonl", anchor_unknown),
        "new-name-direction-families.direct.jsonl": write(OUT / "new-name-direction-families.direct.jsonl", new_cases),
        "information-regression.direct.jsonl": write(OUT / "information-regression.direct.jsonl", info_rows),
    }
    # Save the original case byte-for-byte for the first reproduction run.
    original_line = next(line for line in SIZE_HOLDOUT.read_text(encoding="utf-8-sig").splitlines() if json.loads(line)["id"] == anchor["id"])
    anchor_path = OUT / "exact-original-anchor.direct.jsonl"
    anchor_path.write_text(original_line + "\n", encoding="utf-8", newline="\n")
    hashes[anchor_path.name] = digest(anchor_path.read_bytes())
    manifest = {
        "schema": "answer-only-values-diagnostic-v2", "status": "frozen-before-training", "name_selection_seed": 20261129,
        "original_anchor_id": anchor["id"], "original_anchor_question": anchor["question"], "answer": anchor["answer"],
        "new_names": chosen, "new_names_absent_from_repair_training_file": True,
        "warning": "New entity strings are absent from this fine-tuning file; character components are known and global checkpoint history is not claimed unseen.",
        "all_pair_directions_grouped": True, "direction_families": 8, "new_pair_rows": len(new_cases),
        "training_data": str(SIZE_TRAIN.relative_to(ROOT)).replace("\\", "/"), "training_sha256": digest(SIZE_TRAIN.read_bytes()),
        "size_holdout_sha256": digest(SIZE_HOLDOUT.read_bytes()), "information_holdout_sha256": digest(INFO_HOLDOUT.read_bytes()),
        "init_checkpoint": str(INIT.relative_to(ROOT)).replace("\\", "/"), "init_sha256": digest(INIT.read_bytes()),
        "selected_checkpoint": str(BASELINE.relative_to(ROOT)).replace("\\", "/"), "selected_sha256": digest(BASELINE.read_bytes()),
        "persona": str(PERSONA.relative_to(ROOT)).replace("\\", "/"), "persona_sha256": digest(PERSONA.read_bytes()),
        "binary_sha256": "c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5",
        "vocabulary": "embedded in frozen init checkpoint; exact token-level compatibility required",
        "evaluation": "direct output, deterministic greedy, 16-token cap; full free generation; strict answer parsing and normal stop",
        "files": hashes,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))

if __name__ == "__main__": main()
