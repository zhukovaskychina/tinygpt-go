#!/usr/bin/env python3
"""Strictly summarize the frozen three-checkpoint, 40-pair holdout generation."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/reasoning-diagnostics/same-scene-sampling-newnames-v1"
RUN = ROOT / "out/reasoning-expansion/same-scene-sampling-ab-v1/newnames-holdout-v1"
ARMS = ("start", "control", "treatment")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main() -> None:
    manifest = load(DATA / "manifest.json")
    cases = [json.loads(line) for line in (DATA / "holdout.direct.jsonl").read_text(encoding="utf-8").splitlines() if line]
    if sha(DATA / "holdout.direct.jsonl") != manifest["cases_sha256"]:
        raise SystemExit("sealed case SHA mismatch")
    if len(cases) != 160 or len({c["id"] for c in cases}) != 160:
        raise SystemExit("holdout must contain 160 unique cases")

    reports = {arm: load(RUN / f"{arm}.raw.json") for arm in ARMS}
    expected_ids = [c["id"] for c in cases]
    for arm, report in reports.items():
        if [r["case"]["id"] for r in report["results"]] != expected_ids:
            raise SystemExit(f"{arm}: generated case order/IDs differ from frozen holdout")
        if Path(report["cases"]).as_posix().endswith("holdout.direct.jsonl") is False:
            raise SystemExit(f"{arm}: raw report points at unexpected cases: {report['cases']}")

    stats = {}
    for arm, report in reports.items():
        direction = Counter()
        label = Counter()
        groups = defaultdict(lambda: {"correct": 0, "total": 0})
        valid = normal = unknown = 0
        rows = []
        for result in report["results"]:
            case = result["case"]
            index = int(case["id"].rsplit("-", 1)[1])
            gold = case["answer"]
            pred = result.get("predicted", "")
            ok = bool(result.get("correct")) and pred == gold
            valid += int(pred in {"是", "否", "无法确定"})
            normal += int(result.get("stop_reason") == "stop")
            unknown += int(result.get("unknown_chars", 0))
            direction[str(index)] += int(ok)
            label[gold] += int(ok)
            groups[case["group"]]["correct"] += int(ok)
            groups[case["group"]]["total"] += 1
            rows.append({
                "id": case["id"], "group": case["group"], "direction_index": index,
                "question": case["question"], "gold": gold, "generated": result["generated"],
                "parsed": pred, "correct": ok, "format_valid": pred in {"是", "否", "无法确定"},
                "stop_reason": result.get("stop_reason"), "tokens": result.get("generated_tokens"),
                "unknown_chars": result.get("unknown_chars", 0),
            })
        complete_groups = sum(v["correct"] == 4 and v["total"] == 4 for v in groups.values())
        stats[arm] = {
            "checkpoint_sha256": sha(ROOT / (manifest["starting_checkpoint"] if arm == "start" else f"out/reasoning-expansion/same-scene-sampling-ab-v1/{arm}.json")),
            "cases_sha256": manifest["cases_sha256"],
            "raw_sha256": sha(RUN / f"{arm}.raw.json"),
            "accuracy": {"correct": sum(direction.values()), "total": 160, "rate": sum(direction.values()) / 160},
            "by_direction_index": {str(i): {"correct": direction[str(i)], "total": 40, "rate": direction[str(i)] / 40} for i in range(4)},
            "by_gold_label": {k: {"correct": label[k], "total": 80, "rate": label[k] / 80} for k in ("是", "否")},
            "complete_four_direction_groups": {"correct": complete_groups, "total": 40, "rate": complete_groups / 40},
            "format_valid": valid,
            "normal_stop": normal,
            "unknown_chars": unknown,
            "groups": dict(sorted(groups.items())),
            "rows": rows,
        }

    comparisons = {}
    for left, right in (("start", "control"), ("start", "treatment"), ("control", "treatment")):
        left_rows, right_rows = stats[left]["rows"], stats[right]["rows"]
        comparisons[f"{left}_vs_{right}"] = {
            "both_correct": sum(a["correct"] and b["correct"] for a, b in zip(left_rows, right_rows)),
            "left_only_correct": sum(a["correct"] and not b["correct"] for a, b in zip(left_rows, right_rows)),
            "right_only_correct": sum(not a["correct"] and b["correct"] for a, b in zip(left_rows, right_rows)),
            "both_wrong": sum(not a["correct"] and not b["correct"] for a, b in zip(left_rows, right_rows)),
            "both_complete_groups": sum(stats[left]["groups"][g]["correct"] == 4 and stats[right]["groups"][g]["correct"] == 4 for g in stats[left]["groups"]),
            "left_only_complete_groups": sum(stats[left]["groups"][g]["correct"] == 4 and stats[right]["groups"][g]["correct"] < 4 for g in stats[left]["groups"]),
            "right_only_complete_groups": sum(stats[left]["groups"][g]["correct"] < 4 and stats[right]["groups"][g]["correct"] == 4 for g in stats[left]["groups"]),
            "both_incomplete_groups": sum(stats[left]["groups"][g]["correct"] < 4 and stats[right]["groups"][g]["correct"] < 4 for g in stats[left]["groups"]),
        }

    result = {
        "schema": "same-scene-sampling-newnames-evaluation-v1",
        "holdout_manifest_sha256": sha(DATA / "manifest.json"),
        "cases_sha256": manifest["cases_sha256"],
        "cases_created_after_training_before_any_evaluation": True,
        "selection_or_tuning_on_this_holdout": False,
        "models": stats,
        "paired_comparisons": comparisons,
        "interpretation": "The test is post-training but sealed before the first checkpoint forward pass. It is independent of the 42 already-open diagnostics within the scanned local-reasoning corpus; it is not a pre-training preregistered or global blind set. No score from this test will be used for tuning or checkpoint selection.",
    }
    (RUN / "newnames-holdout-results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Same-scene sampling A/B: sealed 40-pair new-name holdout",
        "",
        f"Holdout SHA256: `{manifest['cases_sha256']}`; manifest SHA256: `{result['holdout_manifest_sha256']}`.",
        "Created after the A/B training and before any checkpoint was run on these cases. It was frozen before scoring and is not used for tuning. All 80 complete names are two direct-vocabulary characters; each character occurs in the 278 scanned local reasoning JSONL files, while every full name is absent. The scan is broader than the known checkpoint lineage but cannot rule out external or undocumented training exposure.",
        "",
        "## Aggregate results",
        "",
        "| Checkpoint | Correct | By direction 0/1/2/3 | Yes | No | Complete 4/4 pairs | Format | Normal stop | Unknown chars |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        s = stats[arm]
        dirs = ", ".join(f"{s['by_direction_index'][str(i)]['correct']}/40" for i in range(4))
        lines.append(f"| {arm} | {s['accuracy']['correct']}/160 ({s['accuracy']['rate']:.1%}) | {dirs} | {s['by_gold_label']['是']['correct']}/80 | {s['by_gold_label']['否']['correct']}/80 | {s['complete_four_direction_groups']['correct']}/40 | {s['format_valid']}/160 | {s['normal_stop']}/160 | {s['unknown_chars']} |")
    lines += ["", "Direction indices: 0 fact A>B/query A>B; 1 fact A>B/query B>A; 2 fact B>A/query A>B; 3 fact B>A/query B>A.", "", "## Paired changes", "", "| Pair | Both right | Left-only right | Right-only right | Both wrong | Both full groups | Left-only full groups | Right-only full groups |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for key, label_text in (("start_vs_control", "start → control"), ("start_vs_treatment", "start → treatment"), ("control_vs_treatment", "control → treatment")):
        c = comparisons[key]
        lines.append(f"| {label_text} | {c['both_correct']} | {c['left_only_correct']} | {c['right_only_correct']} | {c['both_wrong']} | {c['both_complete_groups']} | {c['left_only_complete_groups']} | {c['right_only_complete_groups']} |")
    lines += ["", "## Four-direction group scores", "", "| Group | A | B | Start | Control | Treatment |", "|---|---|---|---:|---:|---:|"]
    for i, pair in enumerate(manifest["pairs"]):
        group = f"fresh-name-pair-{i:02d}"
        vals = [stats[a]["groups"][group]["correct"] for a in ARMS]
        lines.append(f"| {group} | {pair['a']} | {pair['b']} | {vals[0]}/4 | {vals[1]}/4 | {vals[2]}/4 |")
    lines += ["", "## Every generated answer", ""]
    for case_index, case in enumerate(cases):
        lines.append(f"### {case['id']} — {case['group']} — gold {case['answer']}")
        lines.append("")
        lines.append(case["question"])
        lines.append("")
        lines.append("| Checkpoint | Raw generation | Parsed | Correct | Stop | Tokens | Format | Unknown chars |")
        lines.append("|---|---|---|---:|---|---:|---:|---:|")
        for arm in ARMS:
            row = stats[arm]["rows"][case_index]
            lines.append(f"| {arm} | {row['generated']} | {row['parsed'] or '（无效）'} | {'是' if row['correct'] else '否'} | {row['stop_reason']} | {row['tokens']} | {'是' if row['format_valid'] else '否'} | {row['unknown_chars']} |")
        lines.append("")

    out_md = RUN / "newnames-holdout-results.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {RUN / 'newnames-holdout-results.json'} sha256={sha(RUN / 'newnames-holdout-results.json')}")
    print(f"wrote {out_md} sha256={sha(out_md)}")


if __name__ == "__main__":
    main()
