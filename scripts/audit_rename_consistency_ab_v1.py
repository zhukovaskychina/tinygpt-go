#!/usr/bin/env python3
"""Strictly audit and render the frozen rename-consistency A/B outputs."""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/rename-consistency-ab-v1"
EVAL = RUN / "eval"
EXPECTED_CASES_SHA = "4de6e41430cad8924d1b6bceb66bedf92908e93e39408c009a92d73a496afeaa"
ARMS = ("start", "control", "treatment")
ANSWER = re.compile(r"答案：(是|否|无法确定)。\Z")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def score_result(row: dict) -> dict:
    generated = row.get("generated", "")
    match = ANSWER.fullmatch(generated)
    parsed = match.group(1) if match else ""
    case = row["case"]
    valid = row.get("stop_reason") == "stop" and match is not None and not row.get("error")
    return {
        "id": case["id"], "task": case["task"], "difficulty": case["difficulty"],
        "group": case["group"], "question": case["question"], "gold": case["answer"],
        "generated": generated, "predicted": parsed, "correct": valid and parsed == case["answer"],
        "format_valid": match is not None and not row.get("error"), "normal_stop": row.get("stop_reason") == "stop",
        "unknown_chars": row.get("unknown_chars", 0), "stop_reason": row.get("stop_reason"),
        "generated_tokens": row.get("generated_tokens"), "eval_error": row.get("error", ""),
    }


def main() -> None:
    case_path = EVAL / "cases.direct.jsonl"
    case_raw = case_path.read_bytes()
    if sha(case_raw) != EXPECTED_CASES_SHA:
        raise SystemExit("frozen combined evaluation case SHA256 changed")
    cases = [json.loads(line) for line in case_raw.decode("utf-8").splitlines() if line]
    reports = {arm: load_json(EVAL / f"{arm}.json") for arm in ARMS}
    contract = load_json(RUN / "training-result.json")
    if not contract.get("traces_match") or contract["control_sampling_trace_sha256"] != contract["treatment_sampling_trace_sha256"]:
        raise SystemExit("A/B sampling traces do not match")

    all_rows: dict[str, list[dict]] = {}
    comparison: dict = {
        "schema": "rename-consistency-ab-v1-audit",
        "interpretation": "single matched A/B; same seed, pair index and sample sequence; only lambda changed; local history unseen is bounded to the audited reasoning JSONL set",
        "case_sha256": sha(case_raw),
        "training_result": contract,
        "arms": {},
        "per_case": {},
        "pair_groups": {},
        "files": {},
    }
    for arm in ARMS:
        report = reports[arm]
        expected_ids = [case["id"] for case in cases]
        actual_ids = [result["case"]["id"] for result in report["results"]]
        if actual_ids != expected_ids:
            raise SystemExit(f"{arm}: case order/IDs differ from frozen input")
        if report.get("answer_format") != "direct" or report.get("random_baseline"):
            raise SystemExit(f"{arm}: evaluator protocol is not direct checkpoint generation")
        model_sha = sha((ROOT / report["model"]).read_bytes())
        if arm in ("control", "treatment") and model_sha != contract[f"{arm}_checkpoint_sha256"]:
            raise SystemExit(f"{arm}: evaluated checkpoint hash differs from the training result")
        if arm == "start" and model_sha != "c65474ca6d0e8622b267286e6d560a2dcd83bdd49b18738140214e3b74e87198":
            raise SystemExit("start: checkpoint differs from the pre-registered starting weights")
        rows = [score_result(row) for row in report["results"]]
        all_rows[arm] = rows
        by_id = {row["id"]: row for row in rows}
        counts: dict = {}
        for task in ("size", "information"):
            subset = [row for row in rows if row["task"] == task]
            counts[task] = {
                "correct": sum(row["correct"] for row in subset), "total": len(subset),
                "format_valid": sum(row["format_valid"] for row in subset),
                "normal_stop": sum(row["normal_stop"] for row in subset),
                "unknown_characters": sum(row["unknown_chars"] for row in subset),
            }
        new_rows = [row for row in rows if row["difficulty"] == "new-entity-pair-direction"]
        public_rows = [row for row in rows if row["task"] == "size" and row["difficulty"] == "basic"]
        counts["public_directions"] = {
            "correct": sum(row["correct"] for row in public_rows), "total": len(public_rows),
            "format_valid": sum(row["format_valid"] for row in public_rows),
            "normal_stop": sum(row["normal_stop"] for row in public_rows),
        }
        counts["new_name_directions"] = {
            "correct": sum(row["correct"] for row in new_rows), "total": len(new_rows),
            "format_valid": sum(row["format_valid"] for row in new_rows),
            "normal_stop": sum(row["normal_stop"] for row in new_rows),
        }
        counts["new_name_by_label"] = {
            label: {"correct": sum(row["correct"] for row in new_rows if row["gold"] == label),
                    "total": sum(row["gold"] == label for row in new_rows)}
            for label in ("是", "否")
        }
        counts["invalid_format_or_stop"] = sum(not row["format_valid"] or not row["normal_stop"] for row in rows)
        if any(row["unknown_chars"] != 0 for row in rows):
            raise SystemExit(f"{arm}: evaluation input has an unrepresentable tokenizer character")
        comparison["arms"][arm] = {"checkpoint_sha256": model_sha, "scores": counts,
                                   "confusion": report.get("confusion", {}), "source_eval_report": f"eval/{arm}.json"}
        comparison["per_case"][arm] = rows

    groups: dict[str, list[dict]] = defaultdict(list)
    for case in cases:
        if case["difficulty"] == "new-entity-pair-direction":
            groups[case["group"]].append(case)
    for group, group_cases in sorted(groups.items()):
        if len(group_cases) != 4:
            raise SystemExit(f"frozen group {group} has {len(group_cases)} rows, expected four directions")
        comparison["pair_groups"][group] = {
            "pair": [*json.loads(group_cases[0]["fact_scene"])[1][0]],
            "expected_answers": [case["answer"] for case in group_cases],
            "arms": {
                arm: {"correct": sum(next(r for r in all_rows[arm] if r["id"] == case["id"])["correct"] for case in group_cases),
                      "complete_all_four": all(next(r for r in all_rows[arm] if r["id"] == case["id"])["correct"] for case in group_cases)}
                for arm in ARMS
            },
        }
    for arm in ARMS:
        comparison["arms"][arm]["complete_new_name_groups"] = sum(group["arms"][arm]["complete_all_four"] for group in comparison["pair_groups"].values())
        comparison["arms"][arm]["new_name_group_total"] = len(groups)

    for arm in ARMS:
        comparison["files"][f"eval/{arm}.json"] = sha((EVAL / f"{arm}.json").read_bytes())
    comparison["files"]["eval/cases.direct.jsonl"] = sha(case_raw)
    report_raw = json.dumps(comparison, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    (EVAL / "comparison.json").write_bytes(report_raw)

    md = [
        "# Rename-consistency A/B: strict generation results", "",
        f"Frozen 42-case input SHA256: `{sha(case_raw)}`. Every row below is unrestricted greedy checkpoint generation with direct strict parsing and a normal stop required.", "",
        "## Aggregate scores", "",
        "| Checkpoint | Size public 乙/丁 | New-name directions | Complete new-name pairs | Info regression | Valid format / normal stop |", "|---|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        score = comparison["arms"][arm]["scores"]
        public = score["public_directions"]
        new = score["new_name_directions"]
        md.append(f"| {arm} | {public['correct']}/{public['total']} | {new['correct']}/{new['total']} | {comparison['arms'][arm]['complete_new_name_groups']}/8 | {score['information']['correct']}/{score['information']['total']} | {sum(r['format_valid'] for r in all_rows[arm])}/42; {sum(r['normal_stop'] for r in all_rows[arm])}/42 |")
    md.extend(["", "## Per-case generated output", "", "| Set / ID | Question | Gold | Start | Control λ=0 | Treatment λ=0.1 |", "|---|---|---|---|---|---|"])
    start_by_id = {r["id"]: r for r in all_rows["start"]}
    control_by_id = {r["id"]: r for r in all_rows["control"]}
    treatment_by_id = {r["id"]: r for r in all_rows["treatment"]}
    for case in cases:
        start, control, treatment = (mapping[case["id"]] for mapping in (start_by_id, control_by_id, treatment_by_id))
        esc = lambda value: str(value).replace("|", "\\|").replace("\n", " ")
        set_name = "new-name" if case["difficulty"] == "new-entity-pair-direction" else ("information" if case["task"] == "information" else "public-乙/丁")
        md.append("| " + " | ".join(esc(value) for value in (set_name + "/" + case["id"], case["question"], case["answer"], start["generated"], control["generated"], treatment["generated"])) + " |")
    md.extend(["", "## Four-direction family scores", "", "| Entity pair | Start | Control λ=0 | Treatment λ=0.1 |", "|---|---:|---:|---:|"])
    for group, detail in comparison["pair_groups"].items():
        pair = " / ".join(detail["pair"])
        values = [detail["arms"][arm]["correct"] for arm in ARMS]
        md.append(f"| {pair} | {values[0]}/4 | {values[1]}/4 | {values[2]}/4 |")
    md.extend(["", "Each arm's stop reason, token count, exact format result, parsed answer, and correctness are preserved row-by-row in `comparison.json`; original evaluator JSON files are retained unchanged.", ""])
    (EVAL / "comparison.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({arm: comparison["arms"][arm]["scores"] | {"complete_groups": f"{comparison['arms'][arm]['complete_new_name_groups']}/8"} for arm in ARMS}, ensure_ascii=False))


if __name__ == "__main__":
    main()
