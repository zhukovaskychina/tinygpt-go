"""Derive a direct-answer target view without changing any question or label."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"
OUTDIR = ROOT / "data/reasoning-expansion/v4-direct-target-contrast-v1"
TARGET = OUTDIR / "combined-train.direct.jsonl"
AUDIT = OUTDIR / "data-audit.json"
EXPECTED_ROWS = 4032


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    if OUTDIR.exists() and any(OUTDIR.iterdir()):
        raise SystemExit(f"preserve existing experiment artifacts: {OUTDIR}")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    source_bytes = SOURCE.read_bytes()
    transformed: list[bytes] = []
    task_counts: dict[str, int] = {}
    seen: set[str] = set()
    for line_no, raw in enumerate(source_bytes.splitlines(), 1):
        row = json.loads(raw)
        messages = row.get("messages")
        if (
            len(messages or []) != 2
            or messages[0].get("role") != "user"
            or messages[1].get("role") != "assistant"
            or row.get("id") in seen
        ):
            raise SystemExit(f"invalid/duplicate training row at line {line_no}")
        seen.add(row["id"])
        answer = row.get("answer")
        expected_proof = f"推导：根据已知信息判断；答案：{answer}。"
        if messages[1].get("content") != expected_proof:
            raise SystemExit(f"unexpected proof target at line {line_no}: {row.get('id')}")
        row["messages"][1]["content"] = f"答案：{answer}。"
        task_counts[row["category"]] = task_counts.get(row["category"], 0) + 1
        transformed.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    if len(transformed) != EXPECTED_ROWS:
        raise SystemExit(f"expected {EXPECTED_ROWS} rows, got {len(transformed)}")
    output_bytes = b"\n".join(transformed) + b"\n"
    TARGET.write_bytes(output_bytes)

    # Independent structural check: every non-assistant-target field and every
    # prompt/answer/ID remains byte-decoded equal to the source record.
    source_rows = [json.loads(line) for line in source_bytes.splitlines()]
    target_rows = [json.loads(line) for line in output_bytes.splitlines()]
    if len(source_rows) != len(target_rows):
        raise SystemExit("row-count mismatch after serialization")
    for index, (src, dst) in enumerate(zip(source_rows, target_rows, strict=True), 1):
        dst_messages = dst.pop("messages")
        src_messages = src.pop("messages")
        expected = f"答案：{src['answer']}。"
        if dst_messages[1] != {"role": "assistant", "content": expected}:
            raise SystemExit(f"unexpected direct target at row {index}")
        if dst_messages[0] != src_messages[0] or dst != src:
            raise SystemExit(f"non-target field changed at row {index}")

    audit = {
        "schema": "v4-direct-target-data-audit-v1",
        "source": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
        "source_sha256": digest(source_bytes),
        "derived": str(TARGET.relative_to(ROOT)).replace("\\", "/"),
        "derived_sha256": digest(output_bytes),
        "rows": len(target_rows),
        "task_counts": task_counts,
        "all_ids_unique": len(seen) == len(target_rows),
        "prompt_answer_metadata_and_row_order_unchanged": True,
        "only_assistant_target_changed": True,
        "source_target": "推导：根据已知信息判断；答案：<gold>。",
        "treatment_target": "答案：<gold>。",
        "new_questions_or_labels": 0,
        "test_data_used": False,
        "runtime_solver": False,
    }
    AUDIT.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
