#!/usr/bin/env python3
"""离线复核 D3 分支诊断：只读逐题生成结果，不训练。

回答的问题：十位相同的 D3 题失分，是"比错了"还是"根本没走到比个位这一步"。
把每条生成按它实际走的分支归类，再分别统计操作数抄录与大小关系是否正确。

用法：
    python -I scripts/analyze_d3_branch.py --raw out/.../d3-dev.raw.json
"""

import argparse
import json
import re
from collections import Counter

TENS_BRANCH = "从十位比起"
UNITS_BRANCH = "比个位"
SELF_COMPARE = re.compile(r"(\d)(大于|小于)\1")
UNITS_REL = re.compile(r"比个位[：:]\s*(\d)(大于|小于)(\d)")
TENS_REL = re.compile(r"(\d)(大于|小于)(\d)")
EQUAL_UNITS = re.compile(r"个位都是(\d)")


def digits(n):
    return divmod(n, 10)


def classify(gen, a, b):
    """返回 (分支名, 生成的左操作数, 生成的关系, 生成的右操作数)。"""
    if UNITS_BRANCH in gen:
        m = UNITS_REL.search(gen)
        branch = "units"
    elif TENS_BRANCH in gen:
        m = TENS_REL.search(gen)
        branch = "tens"
    else:
        m, branch = None, "none"
    if not m:
        return branch, None, None, None
    return branch, int(m.group(1)), m.group(2), int(m.group(3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="out/capability-plan-v1-fork/num/d3-dev.raw.json")
    args = ap.parse_args()

    doc = json.load(open(args.raw, encoding="utf-8"))
    rows = doc["results"]
    out = {"raw": args.raw, "raw_sha256": doc.get("sha256"), "rows": len(rows)}

    same, diff = [], []
    for r in rows:
        a, b = r["case"].get("num_a"), r["case"].get("num_b")
        if a is None or b is None:
            q = re.search(r"比较(\d+)和(\d+)", r["case"]["question"])
            a, b = int(q.group(1)), int(q.group(2))
        ta, ua = digits(a)
        tb, ub = digits(b)
        (same if ta == tb else diff).append((r, a, b, ta, ua, tb, ub))

    def acc(group):
        return sum(1 for r, *_ in group if r["correct"]), len(group)

    c, n = acc([(r,) for r in rows])
    out["all"] = {"correct": c, "total": n}
    for name, group in (("ten_different", diff), ("ten_equal", same)):
        c, n = acc(group)
        out[name] = {"correct": c, "total": n}

    # 十位相同的题按实际走的分支拆开
    branch_stats = {}
    operand_hits = {"units": [0, 0], "tens": [0, 0]}
    relation_hits = {"units": [0, 0], "tens": [0, 0]}
    for r, a, b, ta, ua, tb, ub in same:
        branch, lo, rel, ro = classify(r["generated"], a, b)
        expected_rel = "大于" if a > b else "小于" if a < b else "相等"
        slot = branch_stats.setdefault(branch, {"total": 0, "correct": 0})
        slot["total"] += 1
        slot["correct"] += int(bool(r["correct"]))
        if branch not in ("units", "tens"):
            continue
        want = (ua, ub) if branch == "units" else (ta, tb)
        operand_hits[branch][1] += 1
        relation_hits[branch][1] += 1
        if (lo, ro) == want:
            operand_hits[branch][0] += 1
        if rel == expected_rel and (lo, ro) == want:
            relation_hits[branch][0] += 1
    out["ten_equal_branches"] = branch_stats

    # 十位不同的题走十位分支的对照
    tens_ok = [0, 0]
    tens_rel = [0, 0]
    for r, a, b, ta, ua, tb, ub in diff:
        branch, lo, rel, ro = classify(r["generated"], a, b)
        if branch != "tens":
            continue
        expected_rel = "大于" if a > b else "小于"
        tens_ok[1] += 1
        tens_rel[1] += 1
        if (lo, ro) == (ta, tb):
            tens_ok[0] += 1
            if rel == expected_rel:
                tens_rel[0] += 1
    out["ten_different_operands"] = tens_ok
    out["ten_different_relation"] = tens_rel

    out["ten_equal_operands_units"] = operand_hits["units"]
    out["ten_equal_relation_units"] = relation_hits["units"]
    out["ten_equal_operands_tens"] = operand_hits["tens"]
    out["ten_equal_relation_tens"] = relation_hits["tens"]

    # N大于N / N小于N 型自我比较
    def count_self(group):
        hits = [(m.group(0)) for r, *_ in group for m in SELF_COMPARE.finditer(r["generated"])]
        lines = sum(1 for r, *_ in group if SELF_COMPARE.search(r["generated"]))
        return {"occurrences": len(hits), "rows": lines, "top": Counter(hits).most_common(5)}

    out["self_comparison_ten_equal"] = count_self(same)
    out["self_comparison_all"] = count_self([(r,) for r in rows])

    # 相等分支：十位相同且数值相等（生成器对 a==b 同时产出正反序两行，内容相同）
    eq = [(r, a, b, ta, ua) for r, a, b, ta, ua, tb, ub in same if a == b]
    eq_ok = sum(1 for r, *_ in eq if r["correct"])
    chosen = Counter()
    units_written = Counter()
    for r, a, b, ta, ua in eq:
        gen = r["generated"]
        if "个位都是" in gen or "两个数相等" in gen:
            chosen["相等"] += 1
            m = EQUAL_UNITS.search(gen)
            units_written[m.group(1) if m else "?"] += 1
        elif "比个位" in gen:
            chosen["比个位"] += 1
        elif TENS_BRANCH in gen:
            chosen["从十位比起"] += 1
        else:
            chosen["无分支"] += 1
    out["equality"] = {
        "rows": len(eq),
        "distinct_numbers": len({a for _, a, _, _, _ in eq}),
        "correct": eq_ok,
        "chosen_branch": dict(chosen),
        "units_digit_written": dict(units_written),
    }

    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
