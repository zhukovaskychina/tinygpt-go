"""Aggregate fixed-row explicit-support-target generations and controls."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-explicit-support-target-v1"
LABELS = ("是", "否", "无法确定")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def cited_evidence(case: dict) -> list[str]:
    evidence: list[str] = []
    support = case.get("support") or []
    if not support:
        return evidence
    if case.get("task") == "information":
        evidence.extend(case.get("rules") or [])
    facts = case.get("facts") or []
    for ref in support:
        if not ref.startswith("f") or not ref[1:].isdigit():
            continue
        index = int(ref[1:]) - 1
        if 0 <= index < len(facts):
            evidence.append(facts[index])
    return evidence


def summarize(path: Path) -> dict:
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = report["results"]
    groups: dict[str, list[dict]] = defaultdict(list)
    predicted = Counter()
    evidence_rows = evidence_hit = unknown_rows = unknown_reason_hit = 0
    rationale_answer_consistent = 0

    for row in rows:
        case = row["case"]
        groups[case.get("group", case.get("scene_group", case["id"]))].append(row)
        predicted[row.get("predicted")] += 1
        generated = row.get("generated", "")
        before_answer = generated.split("答案：", 1)[0]
        required = cited_evidence(case)
        if required:
            evidence_rows += 1
            if all(item.rstrip("。；") in before_answer for item in required):
                evidence_hit += 1
        elif case.get("answer") == "无法确定":
            unknown_rows += 1
            if any(marker in before_answer for marker in ("没有说明", "不能判断", "无法判断")):
                unknown_reason_hit += 1
        final = generated.rsplit("答案：", 1)[-1]
        if row.get("predicted") == case.get("answer") and case.get("answer") in final:
            rationale_answer_consistent += 1

    complete = sum(
        bool(group) and all(row.get("predicted") == row["case"].get("answer") for row in group)
        for group in groups.values()
    )
    different_pairs = both_correct = 0
    for group in groups.values():
        for left, right in combinations(group, 2):
            if left["case"].get("answer") == right["case"].get("answer"):
                continue
            different_pairs += 1
            both_correct += int(
                left.get("predicted") == left["case"].get("answer")
                and right.get("predicted") == right["case"].get("answer")
            )
    confusion = report["confusion"]
    return {
        "raw_file": str(path.relative_to(ROOT)).replace("\\", "/"),
        "raw_sha256": sha256(path),
        "correct": sum(score["correct"] for score in report["scores"].values()),
        "total": len(rows),
        "format_valid": sum(score["format"] for score in report["scores"].values()),
        "normal_stop": sum(row.get("stop_reason") in ("stop", "eos") for row in rows),
        "predicted_answers": {label: predicted.get(label, 0) for label in LABELS},
        "confusion": confusion,
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
        "different_answer_row_pairs_both_correct": {"correct": both_correct, "total": different_pairs},
        "all_required_evidence_exactly_quoted": {"correct": evidence_hit, "total": evidence_rows},
        "unknown_reason_marker": {"correct": unknown_reason_hit, "total": unknown_rows},
        "correct_answer_present_after_answer_marker": {"correct": rationale_answer_consistent, "total": len(rows)},
    }


def main() -> None:
    specs = {
        "control-diagnostic-direct-holdout": ROOT / "out/reasoning-expansion/v4-direct-fact-augmentation-v1/control-diagnostic-direct-holdout.raw.json",
        "treatment-diagnostic-direct-holdout": RUN / "treatment-diagnostic-direct-holdout.raw.json",
        "control-size-dev": ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/control-size-dev.raw.json",
        "treatment-size-dev": RUN / "treatment-size-dev.raw.json",
        "control-information-dev": ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/control-information-dev.raw.json",
        "treatment-information-dev": RUN / "treatment-information-dev.raw.json",
        "control-size-opened-test": ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/control-size-opened-test.raw.json",
        "treatment-size-opened-test": RUN / "treatment-size-opened-test.raw.json",
        "control-information-opened-test": ROOT / "out/reasoning-expansion/v4-answer-span-balance-v1/control-information-opened-test.raw.json",
        "treatment-information-opened-test": RUN / "treatment-information-opened-test.raw.json",
    }
    runs = {name: summarize(path) for name, path in specs.items()}
    result = {
        "schema": "v4-explicit-support-target-metrics-v1",
        "contract_sha256": sha256(RUN / "contract.json"),
        "treatment_checkpoint_sha256": sha256(RUN / "treatment-step000500.json"),
        "runs": runs,
        "interpretation_limits": [
            "Exact support citation is a surface adherence check; it does not prove the model used the fact causally.",
            "The direct diagnostic query symbols and v4 test were already exposed during earlier work; neither is a blind benchmark.",
            "The v4 test is regression evidence only. Counterfactual rows within groups are dependent.",
        ],
    }
    output = RUN / "metrics.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
