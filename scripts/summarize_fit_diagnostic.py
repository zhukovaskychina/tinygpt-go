#!/usr/bin/env python3
"""Summarize the staged fit diagnostic.

Combines strict free-generation reports from `eval-reasoning` with the
teacher-forced answer-position probe and prints one row per checkpoint:
free-generation accuracy, answer-position three-class CE, and complete-group
scores for both protocols.
"""
import argparse
import json
from pathlib import Path


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def free_generation(raw):
    scores = raw["scores"]
    total = sum(score["total"] for score in scores.values())
    correct = sum(score["correct"] for score in scores.values())
    fmt = sum(score["format"] for score in scores.values())
    per_task = {}
    for key, score in scores.items():
        task = key.split("/")[0]
        slot = per_task.setdefault(task, {"correct": 0, "total": 0, "format": 0})
        for field in slot:
            slot[field] += score[field]
    groups = {}
    for task, score in raw.get("scene_consistency", {}).items():
        groups[task] = {"correct": score["correct_groups"], "total": score["total_groups"]}
    confusion = raw.get("confusion", {})
    return {
        "correct": correct,
        "total": total,
        "format": fmt,
        "per_task": per_task,
        "groups": groups,
        "confusion": confusion,
    }


def probe(report, name):
    entry = report["checkpoints"][name]
    complete = entry["by_group_complete"]["complete_groups"]
    return {
        "correct": entry["all"]["correct"],
        "total": entry["all"]["total"],
        "ce": entry["all"]["mean_three_class_ce"],
        "per_task": {
            task: {"correct": s["correct"], "total": s["total"], "ce": s["mean_three_class_ce"]}
            for task, s in entry["by_task"].items()
        },
        "groups": {"all": {"correct": complete["correct"], "total": complete["total"]}},
        "by_gold": {
            label: {"correct": s["correct"], "total": s["total"], "ce": s["mean_three_class_ce"]}
            for label, s in entry["by_gold"].items()
        },
        "prediction": entry["prediction_of_gold"],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", required=True, help="fit probe report JSON")
    parser.add_argument(
        "--entry",
        action="append",
        required=True,
        help="label|eval raw json|probe checkpoint name",
    )
    parser.add_argument("--out", help="optional JSON output")
    args = parser.parse_args()

    report = read_json(args.probe)
    rows = []
    for spec in args.entry:
        label, raw_path, probe_name = spec.split("|")
        raw = read_json(raw_path)
        rows.append(
            {
                "label": label,
                "free": free_generation(raw),
                "teacher_forced": probe(report, probe_name),
            }
        )

    print("| 阶段 | 训练题自由生成 | 格式有效 | 完整组(自由生成) | 答案位argmax | 答案位CE | 完整组(教师强制) |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for row in rows:
        free, tf = row["free"], row["teacher_forced"]
        groups = " / ".join(
            f"{task} {g['correct']}/{g['total']}" for task, g in sorted(free["groups"].items())
        )
        tf_groups = " / ".join(
            f"{g['correct']}/{g['total']}" for _, g in sorted(tf["groups"].items())
        )
        print(
            f"| {row['label']} | {free['correct']}/{free['total']} "
            f"({100.0 * free['correct'] / free['total']:.1f}%) "
            f"| {free['format']}/{free['total']} | {groups} "
            f"| {tf['correct']}/{tf['total']} ({100.0 * tf['correct'] / tf['total']:.1f}%) "
            f"| {tf['ce']:.3f} | {tf_groups} |"
        )

    print()
    print("| 阶段 | 任务 | 自由生成 | 答案位 | CE |")
    print("|---|---|---:|---:|---:|")
    for row in rows:
        for task in sorted(row["free"]["per_task"]):
            f = row["free"]["per_task"][task]
            t = row["teacher_forced"]["per_task"][task]
            print(
                f"| {row['label']} | {task} | {f['correct']}/{f['total']} "
                f"| {t['correct']}/{t['total']} | {t['ce']:.3f} |"
            )

    print()
    print("答案位金标类别混淆（teacher-forced argmax）")
    for row in rows:
        pred = row["teacher_forced"]["prediction"]
        print(f"- {row['label']}: " + "; ".join(
            f"gold {gold} -> " + ", ".join(f"{label}:{count}" for label, count in sorted(counts.items()))
            for gold, counts in sorted(pred.items())
        ))

    if args.out:
        Path(args.out).write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"json={args.out}")


if __name__ == "__main__":
    main()
