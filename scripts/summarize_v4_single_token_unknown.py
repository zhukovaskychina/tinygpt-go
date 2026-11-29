"""Summarize the one-character unknown-label contrast in canonical labels."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-single-token-unknown-v1"
CONTROL = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/metrics.json"
AUDIT = ROOT / "data/reasoning-expansion/v4-single-token-unknown-v1/audit.json"
LABELS = ("是", "否", "无法确定")


def canonical(label: str | None) -> str | None:
    return "无法确定" if label == "无" else label


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def summarize(path: Path) -> dict:
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = report["results"]
    groups: dict[str, list[dict]] = defaultdict(list)
    predicted = Counter()
    for row in rows:
        case = row["case"]
        groups[case.get("group", case["id"])].append(row)
        predicted[canonical(row.get("predicted"))] += 1
    complete = sum(
        all(canonical(row.get("predicted")) == canonical(row["case"].get("answer")) for row in group)
        for group in groups.values()
    )
    pair_total = pair_correct = 0
    for group in groups.values():
        for left, right in combinations(group, 2):
            left_gold = canonical(left["case"].get("answer"))
            right_gold = canonical(right["case"].get("answer"))
            if left_gold == right_gold:
                continue
            pair_total += 1
            pair_correct += int(
                canonical(left.get("predicted")) == left_gold
                and canonical(right.get("predicted")) == right_gold
            )
    per_gold = {}
    for label in LABELS:
        gold_rows = [row for row in rows if canonical(row["case"].get("answer")) == label]
        correct = sum(canonical(row.get("predicted")) == label for row in gold_rows)
        per_gold[label] = {"correct": correct, "total": len(gold_rows), "recall": correct / len(gold_rows) if gold_rows else 0.0}
    return {
        "raw_sha256": sha(path),
        "correct": sum(bool(row.get("correct")) for row in rows),
        "total": len(rows),
        "format_valid": sum(not row.get("error") for row in rows),
        "normal_stop": sum(row.get("stop_reason") in ("stop", "eos") for row in rows),
        "predicted_answers_canonical": {label: predicted.get(label, 0) for label in LABELS},
        "per_gold_canonical": per_gold,
        "macro_class_recall": sum(value["recall"] for value in per_gold.values()) / len(LABELS),
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": pair_correct, "total": pair_total},
    }


def main() -> None:
    control = json.loads(CONTROL.read_text(encoding="utf-8-sig"))
    result = {
        "schema": "v4-single-token-unknown-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "data_audit_sha256": sha(AUDIT),
        "checkpoint_sha256": sha(RUN / "step001000.json"),
        "control_runs": {
            "proof-size-dev": control["runs"]["lr003-step1000-size-dev"],
            "proof-information-dev": control["runs"]["lr003-step1000-information-dev"],
        },
        "treatment_runs": {
            "size-dev": summarize(RUN / "size-dev.raw.json"),
            "information-dev": summarize(RUN / "information-dev.raw.json"),
        },
        "interpretation_limits": [
            "The model emits 无 for the unknown class; scoring canonicalizes that code to 无法确定. No rule solver participates in generation.",
            "All dev prompts and facts are unchanged; only the unknown answer spelling in assistant targets and eval metadata is encoded as 无.",
            "This tests sequence completion for one class, not full explanation quality or deployed UX.",
            "Development sets are open diagnosis data, not blind evidence.",
            "Complete groups and pairs are dependent observations clustered by scene.",
        ],
    }
    (RUN / "metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
