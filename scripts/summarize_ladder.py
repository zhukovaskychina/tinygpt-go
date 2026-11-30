#!/usr/bin/env python3
"""汇总能力阶梯 L1/L2/L3 的严格评测结果，输出一张对照表。

读的是 eval-reasoning 产出的 raw JSON：scores 按 task/difficulty 统计，
scene_consistency 按 group 统计整组全对。
"""

import argparse
import json
from pathlib import Path


def score(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    scores = data["scores"]
    total = sum(s["total"] for s in scores.values())
    correct = sum(s["correct"] for s in scores.values())
    fmt = sum(s["format"] for s in scores.values())
    groups = {}
    for task, g in data.get("scene_consistency", {}).items():
        groups[task] = (g["correct_groups"], g["total_groups"])
    return {
        "correct": correct,
        "total": total,
        "format": fmt,
        "groups": groups,
        "confusion": data.get("confusion", {}),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--entry",
        action="append",
        required=True,
        help="label|train_raw|dev_raw",
    )
    args = ap.parse_args()

    rows = []
    for spec in args.entry:
        label, train_path, dev_path = spec.split("|")
        rows.append((label, score(train_path), score(dev_path)))

    print("| 级别 | 训练集 | 训练完整组 | 开发集 | 开发完整组 | 格式 |")
    print("|---|---:|---:|---:|---:|---:|")
    for label, tr, dv in rows:
        tr_groups = " / ".join(f"{c}/{t}" for c, t in sorted(tr["groups"].items())) or "-"
        dv_groups = " / ".join(f"{c}/{t}" for c, t in sorted(dv["groups"].items())) or "-"
        print(
            f"| {label} | {tr['correct']}/{tr['total']} "
            f"({100 * tr['correct'] / max(1, tr['total']):.1f}%) | {tr_groups} "
            f"| {dv['correct']}/{dv['total']} "
            f"({100 * dv['correct'] / max(1, dv['total']):.1f}%) | {dv_groups} "
            f"| {dv['format']}/{dv['total']} |"
        )

    for label, _, dv in rows:
        print(f"\n{label} 开发集类别混淆：{json.dumps(dv['confusion'], ensure_ascii=False)}")


if __name__ == "__main__":
    main()
