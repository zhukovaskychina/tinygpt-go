"""Summarize answer, scene, and exact proof-target behavior for the trace arm."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/v4-compositional-trace-target-v1"
DATA = ROOT / "data/reasoning-expansion/v4-compositional-trace-target-v1"
SOURCE = ROOT / "data/reasoning-expansion/v4-all-kinds-v2"
CONTROL = ROOT / "out/reasoning-expansion/v4-lr003-1000step-v1/metrics.json"
LABELS = ("是", "否", "无法确定")
spec = importlib.util.spec_from_file_location("traceprep", ROOT / "scripts/prepare_v4_compositional_trace_target.py")
if spec is None or spec.loader is None:
    raise RuntimeError("cannot load pinned proof-target generator")
traceprep = importlib.util.module_from_spec(spec)
spec.loader.exec_module(traceprep)


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def summarize(task: str) -> dict:
    raw_path = RUN / f"{task}-dev.raw.json"
    source_path = SOURCE / f"{task}-dev.proof.jsonl"
    source = {row["id"]: row for row in read_jsonl(source_path)}
    report = json.loads(raw_path.read_text(encoding="utf-8-sig"))
    rows = report["results"]
    groups: dict[str, list[dict]] = defaultdict(list)
    predicted = Counter()
    exact_trace = 0
    trace_total = 0
    for result in rows:
        case = result["case"]
        groups[case.get("group", case["id"])].append(result)
        predicted[result.get("predicted")] += 1
        original = source[case["id"]]
        target = traceprep.make_target(original)
        expected_rationale = target[len("推导：") :].split("；答案：", 1)[0]
        generated = result.get("generated", "")
        if generated.startswith("推导：") and "；答案：" in generated:
            actual_rationale = generated[len("推导：") :].split("；答案：", 1)[0]
            exact_trace += int(actual_rationale == expected_rationale)
            trace_total += 1
    complete = sum(all(r.get("predicted") == r["case"].get("answer") for r in group) for group in groups.values())
    pair_total = pair_correct = 0
    for group in groups.values():
        for left, right in combinations(group, 2):
            if left["case"].get("answer") == right["case"].get("answer"):
                continue
            pair_total += 1
            pair_correct += int(
                left.get("predicted") == left["case"].get("answer")
                and right.get("predicted") == right["case"].get("answer")
            )
    per_gold = {}
    for label in LABELS:
        matching = [row for row in rows if row["case"].get("answer") == label]
        correct = sum(row.get("predicted") == label for row in matching)
        per_gold[label] = {"correct": correct, "total": len(matching), "recall": correct / len(matching) if matching else 0.0}
    return {
        "raw_sha256": sha(raw_path),
        "source_dev_sha256": sha(source_path),
        "correct": sum(bool(row.get("correct")) for row in rows),
        "total": len(rows),
        "format_valid": sum(not row.get("error") for row in rows),
        "normal_stop": sum(row.get("stop_reason") in ("stop", "eos") for row in rows),
        "predicted_answers": {label: predicted.get(label, 0) for label in LABELS},
        "per_gold": per_gold,
        "macro_class_recall": sum(value["recall"] for value in per_gold.values()) / len(LABELS),
        "complete_counterfactual_groups": {"correct": complete, "total": len(groups)},
        "different_answer_pairs_both_correct": {"correct": pair_correct, "total": pair_total},
        "exact_generated_rationale_matches_target": {"correct": exact_trace, "total": trace_total},
    }


def main() -> None:
    control = json.loads(CONTROL.read_text(encoding="utf-8-sig"))
    result = {
        "schema": "v4-compositional-trace-target-metrics-v1",
        "contract_sha256": sha(RUN / "contract.json"),
        "data_manifest_sha256": sha(DATA / "manifest.json"),
        "checkpoint_sha256": sha(RUN / "step001000.json"),
        "proof_control_runs": {
            "size-dev": control["runs"]["lr003-step1000-size-dev"],
            "information-dev": control["runs"]["lr003-step1000-information-dev"],
        },
        "trace_treatment_runs": {task: summarize(task) for task in ("size", "information")},
        "interpretation_limits": [
            "Only assistant rationale targets changed; all prompts, gold labels, metadata, order, tokenizer, initialization and training settings are fixed.",
            "Exact rationale match is a strict trace-reproduction lower bound; paraphrases can be logically valid without an exact match.",
            "Development data are open diagnosis data, not blind evidence.",
            "Scene rows are dependent observations; complete counterfactual groups and paired answers are reported separately.",
        ],
    }
    (RUN / "metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
