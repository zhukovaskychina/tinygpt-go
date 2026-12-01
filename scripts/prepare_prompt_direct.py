#!/usr/bin/env python3
"""Append a short-answer instruction to the original public test questions.

The model keeps its weights; only the user text changes. Evaluation uses
-answer-format raw so compliance and answer accuracy can be measured separately.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "data/reasoning-expansion/v2"
OUT = ROOT / "data/reasoning-diagnostics/prompt-direct-v1"
INSTRUCTION = " 请只输出一行，不要写推导：答案：是。或答案：否。或答案：无法确定。"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    OUT.mkdir(parents=True)
    files: dict[str, str] = {}
    counts: dict[str, int] = {}
    for split, name in (("size", "size-test.proof.jsonl"), ("information", "information-test.proof.jsonl")):
        rows = read_jsonl(V2 / name)
        prompt_rows = []
        for row in rows:
            new = dict(row)
            new["question"] = row["question"] + INSTRUCTION
            new["messages"] = [dict(msg) for msg in row["messages"]]
            new["messages"][0]["content"] = new["question"]
            prompt_rows.append(new)
        out_name = f"{split}-test.prompt-direct.jsonl"
        files[out_name] = write_jsonl(OUT / out_name, prompt_rows)
        counts[split] = len(prompt_rows)
    manifest = {
        "schema": "prompt-direct-v1",
        "status": "frozen-before-evaluation",
        "purpose": "measure whether a proof-only checkpoint can be prompted into a one-line direct answer",
        "instruction": INSTRUCTION.strip(),
        "source": "data/reasoning-expansion/v2/{size,information}-test.proof.jsonl",
        "counts": counts,
        "file_hashes": files,
        "note": "weights and labels are unchanged; only the user text is extended",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": counts, "instruction": INSTRUCTION.strip()}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
