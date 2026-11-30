#!/usr/bin/env python3
"""在反事实语料上算"同一问句、不同事实世界"的配对指标。

逐题准确率会被单类塌缩掩盖：模型可以靠恒定输出某一类拿到 1/3 的分数。这里额外统计
严格配对指标——同一 group 内、同一问句、金标答案不同的两行，模型是否也给出不同的预测，
以及两行是否都正确。

输入：eval-reasoning 产出的 raw JSON（含 results[].case.question / predicted / correct）。
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True, help="eval-reasoning raw JSON")
    ap.add_argument("--out", help="optional JSON summary")
    args = ap.parse_args()

    data = json.loads(Path(args.report).read_text(encoding="utf-8"))
    results = data["results"]

    # 逐题
    total = len(results)
    correct = sum(1 for r in results if r["correct"])
    fmt = sum(1 for r in results if not r.get("error"))

    # 同一 (group, question) 的配对
    pairs = defaultdict(list)
    for r in results:
        case = r["case"]
        pairs[(case.get("group"), case["question"])].append(r)

    pair_total = pair_both_correct = pair_flipped = 0
    for rows in pairs.values():
        if len(rows) != 2:
            continue
        a, b = rows
        if a["case"]["answer"] == b["case"]["answer"]:
            continue
        pair_total += 1
        if a["correct"] and b["correct"]:
            pair_both_correct += 1
        pa, pb = a.get("predicted"), b.get("predicted")
        if pa and pb and pa != pb:
            pair_flipped += 1

    summary = {
        "rows": total,
        "correct": correct,
        "accuracy": correct / total if total else 0,
        "format_valid": fmt,
        "counterfactual_pairs": pair_total,
        "pairs_both_correct": pair_both_correct,
        "pairs_prediction_flipped": pair_flipped,
        "pair_accuracy": pair_both_correct / pair_total if pair_total else 0,
        "flip_rate": pair_flipped / pair_total if pair_total else 0,
        "confusion": data.get("confusion", {}),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
