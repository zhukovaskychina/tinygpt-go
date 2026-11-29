#!/usr/bin/env python3
"""Freeze matched direct/proof views of the original size/info train and dev rows."""
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "reasoning-expansion" / "original-33-replay-v1"
SOURCES = {
    "train": ROOT / "data" / "reasoning" / "decision-train.jsonl",
    "dev": ROOT / "data" / "reasoning" / "dev.jsonl",
}
TASKS = {"size", "information"}
LABELS = {"是", "否", "无法确定"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path: Path):
    with path.open(encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as e:
                    raise ValueError(f"{path}:{n}: {e}") from e


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=False)
    manifest = {
        "purpose": "single-variable output-target comparison from the exact original 33% checkpoint",
        "source_hashes": {split: sha256(path) for split, path in SOURCES.items()},
        "included_tasks": sorted(TASKS),
        "filter": "retain original size/information rows only; position excluded in both arms",
        "direct_target": "答案：{answer}。",
        "proof_target": "preserve original assistant content byte-for-byte after JSON decode",
        "test_read": False,
        "runtime_solver": False,
        "splits": {},
    }
    for split, source in SOURCES.items():
        arms = {"direct": [], "proof": []}
        for row in rows(source):
            if row.get("task") not in TASKS:
                continue
            answer = row.get("answer")
            if answer not in LABELS:
                raise ValueError(f"{row.get('id')}: invalid label {answer!r}")
            messages = row.get("messages")
            if not isinstance(messages, list) or len(messages) != 2:
                raise ValueError(f"{row.get('id')}: unexpected messages")
            proof = json.loads(json.dumps(row, ensure_ascii=False))
            direct = json.loads(json.dumps(row, ensure_ascii=False))
            direct["messages"][1]["content"] = f"答案：{answer}。"
            for key in ("id", "task", "question", "answer", "group", "messages"):
                if key != "messages" and proof.get(key) != direct.get(key):
                    raise AssertionError(f"{row.get('id')}: metadata changed at {key}")
            if proof["messages"][0] != direct["messages"][0]:
                raise AssertionError(f"{row.get('id')}: user prompt changed")
            arms["proof"].append(proof)
            arms["direct"].append(direct)
        counts = Counter((r["task"], r["answer"]) for r in arms["proof"])
        manifest["splits"][split] = {"rows": len(arms["proof"]), "answer_counts": {f"{t}/{a}": n for (t, a), n in sorted(counts.items())}}
        for arm, arm_rows in arms.items():
            path = OUT / f"{split}.{arm}.jsonl"
            with path.open("w", encoding="utf-8", newline="\n") as f:
                for row in arm_rows:
                    f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            manifest["splits"][split][arm] = {"path": str(path.relative_to(ROOT)), "sha256": sha256(path)}
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
