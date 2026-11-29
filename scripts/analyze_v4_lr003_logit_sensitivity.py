"""Separate answer-logit fact sensitivity from correct relation direction."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "out/reasoning-expansion/fact-dependence-logits-v2/lr003-report.json"
DATA = {
    "size": ROOT / "data/reasoning-expansion/v4-all-kinds-v2/size-test.proof.jsonl",
    "information": ROOT / "data/reasoning-expansion/v4-all-kinds-v2/information-test.proof.jsonl",
}
OUT = ROOT / "out/reasoning-expansion/fact-dependence-logits-v2/sensitivity-analysis.json"
LABELS = ("是", "否", "无法确定")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_rows(path: Path) -> dict[str, dict]:
    with path.open("r", encoding="utf-8-sig") as stream:
        return {row["id"]: row for row in map(json.loads, stream)}


def summarize(model_rows: dict, sources: dict[str, dict]) -> dict:
    pair_total = logits_changed = argmax_changed = directional = both_argmax_correct = 0
    centered_l2_sum = directed_margin_sum = 0.0
    argmax_counts = Counter()
    by_distance: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {"pairs": 0, "logits_changed": 0, "argmax_changed": 0, "direction_correct": 0, "both_argmax_correct": 0, "centered_l2_sum": 0.0}
    )
    group_count = complete = 0
    compared_rows = 0
    epsilon = 1e-2
    for rows in model_rows.values():
        available = [row for row in rows if row["id"] in sources]
        if len({row["gold"] for row in available}) < 2:
            continue
        group_count += 1
        complete += int(all(row["conditional_class_argmax"] == row["gold"] for row in available))
        compared_rows += len(available)
        argmax_counts.update(row["conditional_class_argmax"] for row in available)
        for left, right in combinations(available, 2):
            if left["gold"] == right["gold"]:
                continue
            pair_total += 1
            a, b = left["gold"], right["gold"]
            la, lb = left["class_initial_logits"], right["class_initial_logits"]
            mean_a = sum(la[label] for label in LABELS) / len(LABELS)
            mean_b = sum(lb[label] for label in LABELS) / len(LABELS)
            centered_l2 = math.sqrt(sum(((la[label] - mean_a) - (lb[label] - mean_b)) ** 2 for label in LABELS))
            logits_changed += int(centered_l2 > epsilon)
            argmax_diff = left["conditional_class_argmax"] != right["conditional_class_argmax"]
            argmax_changed += int(argmax_diff)
            both = left["conditional_class_argmax"] == a and right["conditional_class_argmax"] == b
            both_argmax_correct += int(both)
            margin_delta = (la[a] - la[b]) - (lb[a] - lb[b])
            directional += int(margin_delta > 1e-6)
            centered_l2_sum += centered_l2
            directed_margin_sum += margin_delta

            lrow, rrow = sources[left["id"]], sources[right["id"]]
            lfacts = {"FACT:" + fact for fact in lrow.get("facts", [])} | {"RULE:" + rule for rule in lrow.get("rules", [])}
            rfacts = {"FACT:" + fact for fact in rrow.get("facts", [])} | {"RULE:" + rule for rule in rrow.get("rules", [])}
            distance = str(len(lfacts.symmetric_difference(rfacts)))
            row = by_distance[distance]
            row["pairs"] += 1
            row["logits_changed"] += int(centered_l2 > epsilon)
            row["argmax_changed"] += int(argmax_diff)
            row["direction_correct"] += int(margin_delta > 1e-6)
            row["both_argmax_correct"] += int(both)
            row["centered_l2_sum"] += centered_l2

    return {
        "answer_changing_query_groups": group_count,
        "rows_in_these_groups": compared_rows,
        "complete_argmax_correct_groups": complete,
        "argmax_by_label": {label: argmax_counts[label] for label in LABELS},
        "different_gold_fact_pairs": pair_total,
        "centered_logit_vector_changed_gt_0_01": logits_changed,
        "argmax_label_changed_between_pair": argmax_changed,
        "both_rows_argmax_correct": both_argmax_correct,
        "gold_vs_alternative_margin_moved_in_correct_direction": directional,
        "mean_centered_logit_l2_between_fact_contexts": centered_l2_sum / pair_total if pair_total else None,
        "mean_pairwise_directional_margin_delta": directed_margin_sum / pair_total if pair_total else None,
        "by_fact_rule_symmetric_difference_count": dict(sorted(by_distance.items(), key=lambda item: int(item[0]))),
        "interpretation_limit": "Nonzero relative-logit changes show sensitivity to the changed context under this fixed answer prefix; they do not prove which token was attended or that a transferable reasoning procedure was learned.",
    }


def main() -> None:
    report = json.loads(REPORT.read_text(encoding="utf-8-sig"))
    inputs = {task: source_rows(path) for task, path in DATA.items()}
    result = {
        "schema": "fixed-answer-prefix-relative-logit-sensitivity-v1",
        "probe_report_sha256": sha256(REPORT),
        "data_sha256": {task: sha256(path) for task, path in DATA.items()},
        "models": {},
        "interpretation": [
            "Exact shared final-query groups hold the question and answer prefix fixed while their supporting facts/rules differ.",
            "Centered logit distance discounts a uniform shift of all class logits.",
            "Correct directional margin means the changed context favors its own gold class over the other row's gold class; it is weaker than both rows having the correct three-class argmax.",
            "The v4 test had already been opened; this analysis is diagnostic and not blind evidence.",
        ],
    }
    for model, task_reports in report["tasks"].items():
        result["models"][model] = {
            task: summarize(task_report["per_question_key"], inputs[task])
            for task, task_report in task_reports.items()
        }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
