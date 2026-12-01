#!/usr/bin/env python3
"""生成数字比较的分支课程，专门修"按比较结果选下一步"这一环。

背景（见 docs/logs/2026-11-30-d3-branch-diagnosis.md）：D3 开发集里十位相同的 194 题，
60% 仍在套用"从十位比起"模板，写出"8大于8"；走对分支的 78 题里个位关系也只对 62.8%。
原课程的目标是 `十位不同 → 比十位 / 十位相同 → 比个位`，但**没有任何一句把"十位相等"
这个判断结果写出来**，分支全靠模型隐式推断。

本课程改的就是这一点：每一步的判断结果先写成独立句子，再据此走分支。

  same-tens  86 vs 87  十位都是8，十位相等；比个位，86的个位是6，87的个位是7，
                       6小于7；所以86小于87
  equal      88 vs 88  十位都是8，十位相等；个位都是8，两个数完全一样；所以88等于88
  diff-tens  38 vs 68  38的十位是3，68的十位是6，十位不同；3小于6，
                       位数相同，十位大的数大；所以38小于68

三类样本都必须在场：只给 same-tens，模型会学会"永远比个位"；只给 diff-tens 则相反。
切分按无序数字对，训练与开发不共享任何一对。
"""

import argparse
import hashlib
import itertools
import json
import random
from pathlib import Path

ANSWER = "推导：{}；答案：{}。"


def rel(a, b):
    return "大于" if a > b else "小于" if a < b else "相等"


def chain(a, b):
    """返回 (链, 分支标签)。每个判断结果都写成独立分句，不留给模型隐式推断。"""
    ta, ua = divmod(a, 10)
    tb, ub = divmod(b, 10)
    r = rel(a, b)
    if ta == tb:
        if ua == ub:
            return (f"{a}和{b}的十位都是{ta}，十位相等；"
                    f"个位都是{ua}，两个数完全一样；所以{a}等于{b}"), "equal"
        return (f"{a}和{b}的十位都是{ta}，十位相等；"
                f"比个位，{a}的个位是{ua}，{b}的个位是{ub}，{ua}{rel(ua, ub)}{ub}；"
                f"所以{a}{r}{b}"), "same-tens"
    return (f"{a}的十位是{ta}，{b}的十位是{tb}，十位不同；"
            f"{ta}{rel(ta, tb)}{tb}，位数相同，十位大的数大；所以{a}{r}{b}"), "diff-tens"


def answer_label(a, b):
    return "相等" if a == b else rel(a, b)


def make_row(a, b):
    body, branch = chain(a, b)
    label = answer_label(a, b)
    question = f"请比较 {a} 和 {b} 的大小。"
    return {
        "id": f"nb-{a}-{b}-{hashlib.sha256((question + label).encode()).hexdigest()[:12]}",
        "category": "numeric-branch",
        "task": "numeric-branch",
        "difficulty": branch,
        "question": question,
        "answer": label,
        "group": f"nb-{min(a, b)}-{max(a, b)}",
        "scene_group": f"nb-{min(a, b)}-{max(a, b)}",
        "source": "project-original",
        "source_version": "numeric-branch-v1",
        "license": "project-original; generated for the numeric branch curriculum",
        "num_a": a,
        "num_b": b,
        "branch": branch,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": ANSWER.format(body, label)},
        ],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/numeric-branch/v1")
    ap.add_argument("--train-ratio", type=float, default=0.8)
    ap.add_argument("--diff-pairs", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    pairs = set()
    # 十位相同、个位不同：9 个十位 × C(10,2)=45 个位对
    for tens in range(1, 10):
        for u1, u2 in itertools.combinations(range(10), 2):
            pairs.add((tens * 10 + u1, tens * 10 + u2))
    # 相等：10–99 全量
    for n in range(10, 100):
        pairs.add((n, n))
    # 十位不同：定量抽样，作为对照分支，防止模型学成"永远比个位"
    diff_all = [(a, b) for a in range(10, 100) for b in range(a + 1, 100) if a // 10 != b // 10]
    rng.shuffle(diff_all)
    for a, b in diff_all[: args.diff_pairs]:
        pairs.add((a, b))

    keys = sorted(pairs)
    rng.shuffle(keys)
    cut = int(len(keys) * args.train_ratio)
    split_of = {k: ("train" if i < cut else "dev") for i, k in enumerate(keys)}

    buckets = {"train": [], "dev": []}
    for a, b in keys:
        # 相等对正反两个问法逐字相同，只出一条，否则等于把同一句喂两遍
        orders = [(a, b)] if a == b else [(a, b), (b, a)]
        for x, y in orders:
            buckets[split_of[(a, b)]].append(make_row(x, y))

    manifest = {"seed": args.seed, "train_ratio": args.train_ratio, "levels": {}}
    for split, rows in buckets.items():
        path = root / f"{split}.jsonl"
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        branches = {}
        labels = {}
        for row in rows:
            branches[row["branch"]] = branches.get(row["branch"], 0) + 1
            labels[row["answer"]] = labels.get(row["answer"], 0) + 1
        manifest["levels"][split] = {
            "pairs": len({(min(r["num_a"], r["num_b"]), max(r["num_a"], r["num_b"])) for r in rows}),
            "rows": len(rows),
            "branches": branches,
            "answers": labels,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        print(f"{path}  rows={len(rows)} branches={branches} answers={labels}")

    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
