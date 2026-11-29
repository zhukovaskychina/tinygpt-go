"""Stratify fixed-query logit pairs by how many fact statements changed."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = {
    "size": ROOT / "data/reasoning-expansion/v4-all-kinds-v2/size-test.proof.jsonl",
    "information": ROOT / "data/reasoning-expansion/v4-all-kinds-v2/information-test.proof.jsonl",
}
REPORTS = {
    "original-33": ROOT / "out/reasoning-expansion/fact-dependence-logits-v1/report.json",
    "v4-step2000": ROOT / "out/reasoning-expansion/fact-dependence-logits-v1/report.json",
    "paired-sampler-control": ROOT / "out/reasoning-expansion/fact-dependence-logits-v1/pair-ranking-control-v-treatment.json",
    "paired-ranking-treatment": ROOT / "out/reasoning-expansion/fact-dependence-logits-v1/pair-ranking-control-v-treatment.json",
}
OUT = ROOT / "out/reasoning-expansion/fact-dependence-logits-v1/fact-distance-analysis.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_source(path: Path) -> dict[str, dict]:
    rows = {}
    with path.open("r", encoding="utf-8-sig") as source:
        for line_no, line in enumerate(source, 1):
            row = json.loads(line)
            rows[row["id"]] = row
    return rows


def pair_summaries(task: str, model_rows: dict, sources: dict[str, dict]) -> dict:
    by_distance: dict[str, dict[str, int]] = defaultdict(lambda: {"pairs": 0, "both_class_logits_correct": 0})
    query_groups = set()
    total_pairs = 0
    total_correct = 0
    for question_key, result_rows in model_rows.items():
        comparable = [row for row in result_rows if row["id"] in sources]
        if len({row["gold"] for row in comparable}) < 2:
            continue
        query_groups.add(question_key)
        for left, right in combinations(comparable, 2):
            if left["gold"] == right["gold"]:
                continue
            a, b = sources[left["id"]], sources[right["id"]]
            left_facts = {"FACT:" + fact for fact in a.get("facts", [])} | {"RULE:" + rule for rule in a.get("rules", [])}
            right_facts = {"FACT:" + fact for fact in b.get("facts", [])} | {"RULE:" + rule for rule in b.get("rules", [])}
            distance = len(left_facts.symmetric_difference(right_facts))
            key = str(distance)
            both_correct = left["conditional_class_argmax"] == left["gold"] and right["conditional_class_argmax"] == right["gold"]
            by_distance[key]["pairs"] += 1
            total_pairs += 1
            if both_correct:
                by_distance[key]["both_class_logits_correct"] += 1
                total_correct += 1
    return {
        "task": task,
        "answer_changing_query_groups": len(query_groups),
        "different_gold_pairs": total_pairs,
        "both_rows_class_argmax_correct": total_correct,
        "by_fact_rule_symmetric_difference_count": dict(sorted(by_distance.items(), key=lambda item: int(item[0]))),
    }


def main() -> None:
    source_rows = {task: load_source(path) for task, path in DATA.items()}
    loaded_reports = {path: json.loads(path.read_text(encoding="utf-8-sig")) for path in set(REPORTS.values())}
    output = {
        "schema": "v4-logit-counterfactual-fact-distance-v1",
        "data_hashes": {task: sha256(path) for task, path in DATA.items()},
        "report_hashes": {str(path.relative_to(ROOT)).replace("\\", "/"): sha256(path) for path in set(REPORTS.values())},
        "models": {},
        "limitations": [
            "Fact/rule symmetric difference counts statement changes, not logical proof depth.",
            "Rows and pair combinations within a query cluster are correlated, not independent statistical samples.",
            "Metrics use class-conditional initial-token argmax from the existing frozen-model probe.",
            "The v4 test was already opened; this is diagnostic analysis only.",
        ],
    }
    report_key = {
        "original-33": "original-33",
        "v4-step2000": "v4-step2000",
        "paired-sampler-control": "paired-sampler-control",
        "paired-ranking-treatment": "paired-ranking-treatment",
    }
    for model, path in REPORTS.items():
        report = loaded_reports[path]
        output["models"][model] = {}
        report_name = report_key[model]
        for task in DATA:
            output["models"][model][task] = pair_summaries(
                task, report["tasks"][report_name][task]["per_question_key"], source_rows[task]
            )
    OUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
