#!/usr/bin/env python3
"""Package the reasoning-v4 information-insufficiency split for transfer fine-tuning.

The rows keep their original proof-format assistant targets. Only rows whose
task is "information" are kept. The package is used to fine-tune the
comparison-trained 4,161-vocabulary checkpoint and to measure whether the
learned comparison rule transfers.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V4 = ROOT / "data/reasoning-v4"
OUT = ROOT / "data/reasoning-diagnostics/info-transfer-v1"
INIT = ROOT / "out/reasoning-expansion/real-bigvocab-gpu/warm-realall-5k.json"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    OUT.mkdir(parents=True)
    files: dict[str, str] = {}
    counts: dict[str, dict] = {}
    for split in ("train", "dev", "test"):
        rows = [row for row in read_jsonl(V4 / f"{split}.jsonl") if row.get("task") == "information"]
        bad = sorted({ch for row in rows for msg in row["messages"] for ch in msg["content"] if ch not in vocab})
        if bad:
            raise ValueError(f"{split}: characters outside the 4,161 vocabulary: {bad}")
        name = f"{split}.information.proof.jsonl"
        files[name] = write_jsonl(OUT / name, rows)
        counts[split] = {"rows": len(rows),
                         "categories": {cat: sum(1 for r in rows if r.get("category") == cat)
                                        for cat in sorted({r.get("category") for r in rows})}}
    manifest = {
        "schema": "info-transfer-v1",
        "status": "frozen-before-training",
        "purpose": "transfer the comparison-trained 4,161-vocabulary checkpoint to the information-insufficiency task",
        "source": "data/reasoning-v4/{train,dev,test}.jsonl, task=information only",
        "source_sha256": {split: sha((V4 / f"{split}.jsonl").read_bytes()) for split in ("train", "dev", "test")},
        "counts": counts,
        "answer_format": "proof",
        "init_checkpoint": str(INIT.relative_to(ROOT)).replace("\\", "/"),
        "init_sha256": sha(INIT.read_bytes()),
        "file_hashes": files,
        "limitations": [
            "the dev and test splits are the project's existing public splits, not a newly sealed holdout",
            "proof-format targets include the derivation text, so the comparison with direct-format size runs is not one-to-one",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(counts, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
