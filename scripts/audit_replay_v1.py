#!/usr/bin/env python3
"""Audit the six-capability replay JSONL without loading torch."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

CAPS = ("math", "reasoning", "chat", "essay", "tools", "cot")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def row_length(row: dict, prefix: str) -> int:
    total = 1 + len(prefix)  # BOS + persona prefix
    for index, message in enumerate(row["messages"]):
        label = "问：" if index % 2 == 0 else "答："
        total += len(label) + len(message["content"]) + 1  # newline
    return total + 1  # EOS


def audit(path: Path, vocab: set[str], prefix: str, max_seq: int = 0) -> dict:
    raw = path.read_bytes()
    counts = Counter()
    tasks = Counter()
    max_length = 0
    oov = set()
    rows = 0
    for line_no, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        rows += 1
        cap = row.get("capability")
        if cap not in CAPS:
            raise ValueError(f"{path}:{line_no}: invalid capability {cap!r}")
        messages = row.get("messages")
        if not messages or len(messages) % 2:
            raise ValueError(f"{path}:{line_no}: invalid dialogue")
        for index, message in enumerate(messages):
            want = "user" if index % 2 == 0 else "assistant"
            if message.get("role") != want:
                raise ValueError(f"{path}:{line_no}: role {index} is {message.get('role')!r}")
            for char in message.get("content", ""):
                if char not in vocab:
                    oov.add(char)
        length = row_length(row, prefix)
        max_length = max(max_length, length)
        if max_seq and length > max_seq:
            raise ValueError(f"{path}:{line_no}: {length} > max_seq {max_seq}")
        counts[cap] += 1
        tasks[row.get("task", "")] += 1
    return {"path": str(path), "sha256": sha(raw), "rows": rows,
            "per_capability": dict(sorted(counts.items())),
            "per_task": dict(sorted(tasks.items())),
            "max_length": max_length, "oov_chars": "".join(sorted(oov))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", required=True)
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--persona", default="data/persona/rabbit.json")
    ap.add_argument("--max-seq", type=int, default=0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    checkpoint = json.loads(Path(args.checkpoint).read_text(encoding="utf-8"))
    vocab = set(checkpoint["vocabulary"])
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n".format(**persona)
    report = audit(Path(args.replay), vocab, prefix, args.max_seq)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
