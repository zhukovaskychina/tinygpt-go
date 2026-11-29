"""Reproduce task accuracy and label-collapse counts by audited proof depth."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUTS = {
    "original-33-opened-test": ROOT / "out/reasoning-expansion/original-33-output-target-pair-v1/original-baseline.proof.raw.json",
    "v4-lr0003-1000-train-in-sample": ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/lr003-step1000-train.raw.json",
    "v4-lr0008-size-opened-test": ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/control-size-opened-test.raw.json",
    "v4-lr0008-information-opened-test": ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/control-information-opened-test.raw.json",
    "v4-lr0003-500-size-opened-test": ROOT / "out/reasoning-expansion/v4-lr003-contrast-v1/lr003-size-opened-test.raw.json",
    "v4-lr0003-500-information-opened-test": ROOT / "out/reasoning-expansion/v4-lr003-contrast-v1/lr003-information-opened-test.raw.json",
    "v4-lr0003-500-size-dev": ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/lr003-step500-size-dev.raw.json",
    "v4-lr0003-500-information-dev": ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/lr003-step500-information-dev.raw.json",
    "v4-lr0003-1000-size-dev": ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/lr003-step1000-size-dev.raw.json",
    "v4-lr0003-1000-information-dev": ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/lr003-step1000-information-dev.raw.json",
}
OUT = ROOT / "out/reasoning-expansion/proof-depth-diagnostic-v1/report.json"
LABELS = ("是", "否", "无法确定", "")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def summarize(rows: list[dict]) -> dict:
    tasks: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        case = row["case"]
        depth = str(case.get("proof_depth", "missing"))
        tasks[case.get("task", "missing")][depth].append(row)
    report = {}
    for task, depths in tasks.items():
        report[task] = {}
        for depth, items in sorted(depths.items(), key=lambda item: (not item[0].isdigit(), int(item[0]) if item[0].isdigit() else 0)):
            gold = Counter(item["case"].get("answer", "") for item in items)
            predicted = Counter(item.get("predicted", "") for item in items)
            confusion = {label: {guess: 0 for guess in LABELS} for label in LABELS}
            for item in items:
                truth = item["case"].get("answer", "")
                guess = item.get("predicted", "")
                confusion.setdefault(truth, {label: 0 for label in LABELS})
                confusion[truth][guess] = confusion[truth].get(guess, 0) + 1
            report[task][depth] = {
                "total": len(items),
                "correct": sum(item.get("predicted") == item["case"].get("answer") for item in items),
                "gold": {label: gold.get(label, 0) for label in LABELS},
                "predicted": {label: predicted.get(label, 0) for label in LABELS},
                "confusion": confusion,
                "normal_stop": sum(item.get("stop_reason") in ("stop", "eos") for item in items),
            }
    return report


def main() -> None:
    output = {
        "schema": "proof-depth-answer-collapse-diagnostic-v1",
        "inputs": {},
        "models": {},
        "limitations": [
            "proof_depth is the audited minimum support depth in the existing synthetic cases; it is not a complete measure of natural-language reasoning difficulty.",
            "The v4 test splits had already been opened and are diagnostic regression only, not blind evidence.",
            "For the original 33% checkpoint, depth 0 identifies the task's no-evidence/unknown slice; the known yes/no slices are balanced by construction.",
        ],
    }
    for name, path in INPUTS.items():
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        output["inputs"][name] = {"path": str(path.relative_to(ROOT)).replace("\\", "/"), "sha256": sha256(path)}
        output["models"][name] = summarize(data["results"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
