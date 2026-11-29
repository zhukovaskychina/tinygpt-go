#!/usr/bin/env python3
"""Validate and summarize the frozen same-scene sampler A/B outputs."""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/same-scene-sampling-ab-v1"
CASES = ROOT / "out/reasoning-expansion/rename-consistency-ab-v1/eval/cases.direct.jsonl"
EXPECTED_CASE_SHA = "4de6e41430cad8924d1b6bceb66bedf92908e93e39408c009a92d73a496afeaa"
STRICT_ANSWER = re.compile(r"答案：(是|否|无法确定)。\Z")
ARMS = ("control", "treatment")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def summarize_row(row: dict) -> dict:
    case = row["case"]
    text = row.get("generated", "")
    match = STRICT_ANSWER.fullmatch(text)
    predicted = match.group(1) if match else ""
    format_valid = bool(match) and not row.get("error")
    normal_stop = row.get("stop_reason") == "stop"
    return {
        "id": case["id"], "task": case["task"], "difficulty": case["difficulty"],
        "group": case.get("group", ""), "question": case["question"], "gold": case["answer"],
        "generated": text, "predicted": predicted,
        "correct": format_valid and normal_stop and predicted == case["answer"],
        "format_valid": format_valid, "normal_stop": normal_stop,
        "stop_reason": row.get("stop_reason", ""), "tokens": row.get("generated_tokens", 0),
        "unknown_chars": row.get("unknown_chars", 0), "error": row.get("error", ""),
    }


def main() -> None:
    cases_raw = CASES.read_bytes()
    if sha(cases_raw) != EXPECTED_CASE_SHA:
        raise SystemExit("frozen evaluation case file SHA256 changed")
    cases = [json.loads(line) for line in cases_raw.decode("utf-8").splitlines() if line]
    if len(cases) != 42:
        raise SystemExit(f"expected 42 fixed cases, got {len(cases)}")
    result = load(RUN / "training-result.json")
    contract = load(RUN / "contract.json")
    if not result.get("control_sampling_trace_sha256") or not result.get("treatment_sampling_trace_sha256"):
        raise SystemExit("missing sampler sequence hashes")
    if result["control_sampling_trace_sha256"] == result["treatment_sampling_trace_sha256"]:
        raise SystemExit("sampler sequences unexpectedly match; verify the treatment mode ran")
    reports = {arm: load(RUN / f"eval-{arm}.json") for arm in ARMS}
    all_rows: dict[str, list[dict]] = {}
    output = {
        "schema": "same-scene-sampling-ab-v1-audit",
        "case_sha256": sha(cases_raw),
        "interpretation": "The fixed 42-case set is previously exposed diagnostics, not a blind test. This audit scores strict direct free generation, requiring a normal stop.",
        "training_result": result,
        "arms": {}, "per_case": {}, "four_direction_groups": {},
    }
    for arm in ARMS:
        report = reports[arm]
        if report.get("answer_format") != "direct" or report.get("random_baseline"):
            raise SystemExit(f"{arm}: expected direct generation from a trained checkpoint")
        expected_ids = [case["id"] for case in cases]
        raw_rows = report.get("results", [])
        if [row["case"]["id"] for row in raw_rows] != expected_ids:
            raise SystemExit(f"{arm}: evaluation rows differ from frozen cases/order")
        ckpt = RUN / f"{arm}.json"
        ckpt_sha = sha(ckpt.read_bytes())
        if ckpt_sha != result[f"{arm}_checkpoint_sha256"]:
            raise SystemExit(f"{arm}: checkpoint SHA mismatch")
        rows = [summarize_row(row) for row in raw_rows]
        if any(row["unknown_chars"] for row in rows):
            raise SystemExit(f"{arm}: one or more inputs contain unknown characters")
        all_rows[arm] = rows
        indexed = {row["id"]: row for row in rows}
        counts = {}
        for label, predicate in (
            ("public_size", lambda row: row["task"] == "size" and row["difficulty"] == "basic"),
            ("new_entity_directions", lambda row: row["difficulty"] == "new-entity-pair-direction"),
            ("information_regression", lambda row: row["task"] == "information"),
        ):
            subset = [row for row in rows if predicate(row)]
            counts[label] = {
                "correct": sum(row["correct"] for row in subset), "total": len(subset),
                "format_valid": sum(row["format_valid"] for row in subset),
                "normal_stop": sum(row["normal_stop"] for row in subset),
            }
        new_rows = [row for row in rows if row["difficulty"] == "new-entity-pair-direction"]
        counts["new_by_answer"] = {
            label: {"correct": sum(row["correct"] and row["gold"] == label for row in new_rows),
                    "total": sum(row["gold"] == label for row in new_rows)}
            for label in ("是", "否")
        }
        counts["all_cases"] = {
            "format_valid": sum(row["format_valid"] for row in rows), "normal_stop": sum(row["normal_stop"] for row in rows),
            "unknown_chars": sum(row["unknown_chars"] for row in rows),
        }
        output["arms"][arm] = {"checkpoint_sha256": ckpt_sha, "counts": counts,
                               "evaluator_report": f"eval-{arm}.json"}
        output["per_case"][arm] = rows

    by_group: dict[str, list[dict]] = defaultdict(list)
    for case in cases:
        if case.get("difficulty") == "new-entity-pair-direction":
            by_group[case["group"]].append(case)
    if len(by_group) != 8 or any(len(group_cases) != 4 for group_cases in by_group.values()):
        raise SystemExit("expected 8 complete four-direction new-name groups")
    for group, group_cases in sorted(by_group.items()):
        output["four_direction_groups"][group] = {
            "fact_scene": group_cases[0].get("fact_scene", ""),
            "arms": {
                arm: {
                    "correct_directions": sum(next(row for row in all_rows[arm] if row["id"] == case["id"])["correct"] for case in group_cases),
                    "total_directions": 4,
                    "all_four_correct": all(next(row for row in all_rows[arm] if row["id"] == case["id"])["correct"] for case in group_cases),
                }
                for arm in ARMS
            },
        }
    for arm in ARMS:
        output["arms"][arm]["complete_four_direction_groups"] = sum(
            group["arms"][arm]["all_four_correct"] for group in output["four_direction_groups"].values()
        )
        output["arms"][arm]["four_direction_group_total"] = len(by_group)

    (RUN / "comparison.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = [
        "# Same-scene sampler A/B: actual generation results", "",
        f"Frozen case SHA256: `{sha(cases_raw)}`. This is a previously exposed diagnostic set, not blind evaluation.", "",
        "## Aggregate results", "",
        "| Arm | Public 乙/丁 | New-name directions | Complete 4-direction pairs | Information regression | Format / stop |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        c = output["arms"][arm]["counts"]
        p, n, i = c["public_size"], c["new_entity_directions"], c["information_regression"]
        f = c["all_cases"]
        md.append(f"| {arm} | {p['correct']}/{p['total']} | {n['correct']}/{n['total']} | {output['arms'][arm]['complete_four_direction_groups']}/8 | {i['correct']}/{i['total']} | {f['format_valid']}/42; {f['normal_stop']}/42 |")
    md.extend(["", "## New-name full direction-family scores", "", "| Family | Control | Treatment |", "|---|---:|---:|"])
    for group, details in sorted(output["four_direction_groups"].items()):
        pair = json.loads(details["fact_scene"])[1][0]
        md.append(f"| {' / '.join(pair)} | {details['arms']['control']['correct_directions']}/4 | {details['arms']['treatment']['correct_directions']}/4 |")
    md.extend(["", "## Every frozen case and raw generation", "", "| Set / ID | Question | Gold | Control output | Treatment output | Stop C/T |", "|---|---|---|---|---|---|"])
    indexed = {arm: {row["id"]: row for row in all_rows[arm]} for arm in ARMS}
    for case in cases:
        c = indexed["control"][case["id"]]
        t = indexed["treatment"][case["id"]]
        group = "new-name" if case["difficulty"] == "new-entity-pair-direction" else ("information" if case["task"] == "information" else "public-乙/丁")
        clean = lambda value: str(value).replace("|", "\\|").replace("\n", " ")
        md.append("| " + " | ".join(clean(x) for x in (group + "/" + case["id"], case["question"], case["answer"], c["generated"], t["generated"], c["stop_reason"] + " / " + t["stop_reason"])) + " |")
    md.extend(["", "## Reading the result", "", "Accuracy is scored only when output matches `答案：(是|否|无法确定)。` exactly and generation stopped normally. The 8 new-name pairs are scored as complete only when all four directions are correct. Consistent but wrong outputs do not count as reasoning success.", ""])
    (RUN / "comparison.md").write_text("\n".join(md), encoding="utf-8")
    print(f"wrote {RUN / 'comparison.md'}")


if __name__ == "__main__":
    main()
