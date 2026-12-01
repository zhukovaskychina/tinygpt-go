#!/usr/bin/env python3
"""生成"大于等于 / 小于等于"判定课程 D4，位值推导链路与 D1–D3 一致。

D4 与 D1–D3 的区别只在最后一步：先按位值算出 a 和 b 的基础关系，
再判断"大于等于"或"小于等于"是否成立，答案二分类 是/否。

  a 大于等于 b  <=>  a > b 或 a == b
  a 小于等于 b  <=>  a < b 或 a == b

这样设计而不是五分类（大于/小于/相等/大于等于/小于等于），是因为五分类对同一对数
会同时有多个正确答案，题目本身不成立。

覆盖三档数字对，与 D1–D3 对应：
  一位数 vs 一位数 / 两位数 vs 一位数 / 两位数 vs 两位数（含相等对）

拆分按无序数字对做，正反两个顺序同组，开发集不会出现训练时见过的数字对。

只造数据，不训练；比较器只在离线造 gold 时使用，不进入运行时。
"""

import argparse
import hashlib
import json
import random
from pathlib import Path

OPS = ("大于等于", "小于等于")


def rel(a, b):
    return "大于" if a > b else ("小于" if a < b else "相等")


def two_digits(n):
    return str(n)[0], str(n)[1]


def base_clause(a, b):
    """写出 a 与 b 的基础大小关系，含位值步骤，但不给最终答案。"""
    if a == b:
        if a < 10:
            return f"{a}和{b}都是一位数，两个数相等"
        ta, ua = two_digits(a)
        return f"{a}和{b}都是两位数，十位都是{ta}，个位都是{ua}，两个数相等"
    a_two, b_two = a >= 10, b >= 10
    if not a_two and not b_two:
        return f"{a}和{b}都是一位数，直接比较：{a}{rel(a, b)}{b}"
    if a_two != b_two:
        big, small = (a, b) if a_two else (b, a)
        return f"{big}是两位数，{small}是一位数，位数多的数大，所以{a}{rel(a, b)}{b}"
    ta, ua = two_digits(a)
    tb, ub = two_digits(b)
    if ta != tb:
        return (
            f"{a}和{b}都是两位数，位数相同，从十位比起："
            f"{a}的十位是{ta}，{b}的十位是{tb}，{ta}{rel(int(ta), int(tb))}{tb}，"
            f"所以{a}{rel(a, b)}{b}"
        )
    return (
        f"{a}和{b}都是两位数，十位都是{ta}，比个位：{ua}和{ub}，"
        f"{ua}{rel(int(ua), int(ub))}{ub}，所以{a}{rel(a, b)}{b}"
    )


def holds(a, b, op):
    return a >= b if op == "大于等于" else a <= b


def rationale(a, b, op):
    verdict = "成立" if holds(a, b, op) else "不成立"
    answer = "是" if holds(a, b, op) else "否"
    return f"推导：{base_clause(a, b)}。所以{a}{op}{b}{verdict}；答案：{answer}。", answer


QUESTION = "请判断：{a}{op}{b}吗？"


def make_row(level, a, b, op, group):
    text, answer = rationale(a, b, op)
    question = QUESTION.format(a=a, op=op, b=b)
    return {
        "id": f"{level}-{op}-{a}-{b}",
        "category": f"numeric-{level}",
        "task": f"numeric-{level}",
        "difficulty": "basic",
        "relation": op,
        "num_a": a,
        "num_b": b,
        "question": question,
        "answer": answer,
        "group": group,
        "scene_group": group,
        "source": "project-original",
        "source_version": "numeric-ge-le-v1",
        "license": "project-original; generated offline for the capability plan",
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": text},
        ],
    }


def pairs_for(level):
    """返回无序数字对；相等对单独计入，用来保留"相等"这一档。"""
    if level == "d1":
        vals = range(10)
        return sorted({tuple(sorted((a, b))) for a in vals for b in vals})
    if level == "d2":
        return sorted({tuple(sorted((x, y))) for x in range(10, 100) for y in range(10) if x != y})
    return sorted({tuple(sorted((a, b))) for a in range(10, 100) for b in range(10, 100)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/numeric-ge-le/v1")
    ap.add_argument("--dev-ratio", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    manifest = {"seed": args.seed, "dev_ratio": args.dev_ratio, "splits": {}}

    for level, base_level in (("d4a", "d1"), ("d4b", "d2"), ("d4c", "d3")):
        pairs = pairs_for(base_level)
        rng.shuffle(pairs)
        cut = int(len(pairs) * (1 - args.dev_ratio))
        for split, chosen in (("train", pairs[:cut]), ("dev", pairs[cut:])):
            rows = []
            for a, b in chosen:
                group = f"{level}-{split}-{a}-{b}"
                for op in OPS:
                    rows.append(make_row(level, a, b, op, group))
                    rows.append(make_row(level, b, a, op, group))
            path = root / f"{level}-{split}.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for row in rows:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            counts = {}
            for row in rows:
                counts[row["answer"]] = counts.get(row["answer"], 0) + 1
            manifest["splits"][path.name] = {
                "rows": len(rows),
                "pairs": len(chosen),
                "answers": counts,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print(path, "pairs=%d rows=%d" % (len(chosen), len(rows)), counts)

    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
