"""Create a one-character alias view for the existing unknown answer class."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / "data/reasoning-expansion/v4-all-kinds-v2"
OUT = ROOT / "data/reasoning-expansion/v4-single-token-unknown-v1"
FILES = {
    "train": SOURCE_ROOT / "combined-train.proof.jsonl",
    "size-dev": SOURCE_ROOT / "size-dev.proof.jsonl",
    "information-dev": SOURCE_ROOT / "information-dev.proof.jsonl",
}
EXPECTED = {
    "train": "8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd",
    "size-dev": "cf033e27d574c9d004577d2af78103b549e667d4ef5f69c4f75b0eb18480a442",
    "information-dev": "62d86f29c5443406368088527554516da01f528b796af69403fa2a468f0e02d4",
}
UNKNOWN = "无法确定"
ALIAS = "无"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    if OUT.exists() and any(OUT.iterdir()):
        raise SystemExit(f"preserve existing treatment data: {OUT}")
    OUT.mkdir(parents=True, exist_ok=True)
    records = {}
    total_aliases = {}
    for name, source in FILES.items():
        raw = source.read_bytes()
        actual = sha(raw)
        if actual != EXPECTED[name]:
            raise SystemExit(f"source SHA mismatch for {name}: {actual}")
        out_rows = []
        aliases = 0
        seen = set()
        for line_no, line in enumerate(raw.splitlines(), 1):
            row = json.loads(line)
            if row.get("id") in seen:
                raise SystemExit(f"duplicate id at {name}:{line_no}")
            seen.add(row["id"])
            if len(row.get("messages", [])) != 2:
                raise SystemExit(f"invalid message pair at {name}:{line_no}")
            gold = row.get("answer")
            old = f"推导：根据已知信息判断；答案：{gold}。"
            if row["messages"][1].get("content") != old:
                raise SystemExit(f"unexpected source target at {name}:{line_no}")
            if gold == UNKNOWN:
                row["messages"][1]["content"] = f"推导：根据已知信息判断；答案：{ALIAS}。"
                aliases += 1
                if name != "train":
                    # Evaluation metadata carries the canonical class through
                    # this temporary protocol view. The question stays exact.
                    row["answer"] = ALIAS
            out_rows.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode())
        encoded = b"\n".join(out_rows) + b"\n"
        target = OUT / f"{name}.jsonl"
        target.write_bytes(encoded)
        records[name] = {
            "source": str(source.relative_to(ROOT)).replace("\\", "/"),
            "source_sha256": actual,
            "derived": str(target.relative_to(ROOT)).replace("\\", "/"),
            "derived_sha256": sha(encoded),
            "rows": len(out_rows),
            "unknown_targets_aliased": aliases,
            "row_order_and_prompts_unchanged": True,
            "facts_and_questions_unchanged": True,
            "only_unknown_answer_spelling_changed": True,
        }
        total_aliases[name] = aliases
    audit = {
        "schema": "v4-single-token-unknown-data-audit-v1",
        "canonical_class": UNKNOWN,
        "training_target_alias": ALIAS,
        "no_new_examples": True,
        "test_data_used": False,
        "runtime_solver": False,
        "files": records,
        "aliases_by_split": total_aliases,
    }
    (OUT / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
