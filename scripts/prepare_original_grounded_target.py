#!/usr/bin/env python3
"""Create a target-only, fact-grounded view of the frozen original reasoning rows."""
import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-expansion/original-33-replay-v1/train.proof.jsonl"
OUT = ROOT / "data/reasoning-expansion/original-33-grounded-target-v1"
HELPER = ROOT / "scripts/prepare_grounded_numeric_babi_v1.py"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite {OUT}")
    spec = importlib.util.spec_from_file_location("grounded_helpers", HELPER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load offline derivation helpers: {HELPER}")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)

    source_rows = [json.loads(line) for line in SOURCE.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(source_rows) != 4000:
        raise ValueError(f"expected 4000 frozen rows, got {len(source_rows)}")
    output_rows = []
    counts = Counter()
    max_target_chars = 0
    for row in source_rows:
        if row.get("task") == "size":
            target = helper.relation_trace(row)
        elif row.get("task") == "information":
            target = helper.information_trace(row)
        else:
            raise ValueError(f"unexpected task in frozen view: {row.get('task')} {row.get('id')}")
        if row["messages"][0]["content"] != row["question"]:
            raise ValueError(f"source question mismatch at {row['id']}")
        if row["messages"][1]["content"] == target:
            raise ValueError(f"grounded target did not change at {row['id']}")
        out = json.loads(json.dumps(row, ensure_ascii=False))
        out["messages"][1]["content"] = target
        if out["messages"][0] != row["messages"][0] or out["question"] != row["question"] or out["answer"] != row["answer"] or out["group"] != row["group"]:
            raise AssertionError(f"input/label/group changed at {row['id']}")
        if target.count("推导：") != 1 or target.count("；答案：") != 1 or not target.endswith("。"):
            raise ValueError(f"unexpected proof protocol at {row['id']}: {target}")
        max_target_chars = max(max_target_chars, len(target))
        counts[(row["task"], row["answer"])] += 1
        output_rows.append(out)

    OUT.mkdir(parents=True, exist_ok=False)
    train_path = OUT / "train.jsonl"
    with train_path.open("w", encoding="utf-8", newline="\n") as f:
        for row in output_rows:
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    manifest = {
        "schema": "original-33-grounded-target-v1",
        "purpose": "one-variable assistant-target intervention from the exact original size/information training rows",
        "source": str(SOURCE.relative_to(ROOT)),
        "source_sha256": sha(SOURCE),
        "output": str(train_path.relative_to(ROOT)),
        "output_sha256": sha(train_path),
        "helper": str(HELPER.relative_to(ROOT)),
        "helper_sha256": sha(HELPER),
        "rows": len(output_rows),
        "task_answer_counts": {f"{task}/{answer}": count for (task, answer), count in sorted(counts.items())},
        "max_target_characters": max_target_chars,
        "questions_labels_groups_and_order_unchanged": True,
        "only_changed_field": "messages[1].content",
        "label_check": "existing offline relation/location derivation helpers independently recompute and reject any mismatch",
        "test_data_read": False,
        "runtime_solver": False,
        "training_performed": False,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
