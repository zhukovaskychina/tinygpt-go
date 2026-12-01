#!/usr/bin/env python3
"""生成数字大小比较课程（D1–D3），带可核验的位值推导链路。

按小学顺序隔离三种能力，只改"需要几次位值判断"：

  D1  0–9  vs 0–9        一位数直接比
  D2  两位数 vs 一位数    先比位数：位数多的更大
  D3  两位数 vs 两位数    位数相同 → 从十位比起；十位相同再比个位

拆分按**无序数字对**做，正反两个顺序同组，所以开发集里不会出现训练时见过的数字对。

只造数据，不训练；比较器只在离线造 gold 时使用，不进入运行时。
"""

import argparse
import hashlib
import json
import random
from pathlib import Path


def rel(a, b):
    return "大于" if a > b else ("小于" if a < b else "相等")


def digits(n):
    s = str(n)
    return s[0], s[1] if len(s) == 2 else None


def rationale(a, b):
    """返回 (推导文本, 答案)。全部按位值逐步写出。"""
    answer = rel(a, b)
    if a == b:
        if a < 10:
            return f"推导：{a}和{b}都是一位数，两个数相等；答案：相等。", answer
        ta, ua = digits(a)
        return f"推导：{a}和{b}都是两位数，十位都是{ta}，个位都是{ua}。两个数相等；答案：相等。", answer
    if a < 10 and b < 10:
        return f"推导：{a}和{b}都是一位数，直接比较：{a}{rel(a, b)}{b}；答案：{answer}。", answer
    a_two, b_two = a >= 10, b >= 10
    if a_two != b_two:
        big, small = (a, b) if a_two else (b, a)
        return (
            f"推导：{big}是两位数，{small}是一位数。位数多的数大，所以{a}{answer}{b}；答案：{answer}。",
            answer,
        )
    ta, ua = digits(a)
    tb, ub = digits(b)
    if ta != tb:
        return (
            f"推导：{a}和{b}都是两位数。位数相同，从十位比起：{a}的十位是{ta}，{b}的十位是{tb}。"
            f"{ta}{rel(int(ta), int(tb))}{tb}，所以{a}{answer}{b}；答案：{answer}。",
            answer,
        )
    return (
        f"推导：{a}和{b}都是两位数。十位都是{ta}，比个位：{ua}和{ub}。"
        f"{ua}{rel(int(ua), int(ub))}{ub}，所以{a}{answer}{b}；答案：{answer}。",
        answer,
    )


PREFIX = "请比较 {a} 和 {b} 的大小。"


def make_row(level, a, b, group):
    text, answer = rationale(a, b)
    return {
        "id": f"{level}-{a}-{b}",
        "category": level,
        "task": level,
        "difficulty": "basic",
        "question": PREFIX.format(a=a, b=b),
        "answer": answer,
        "group": group,
        "scene_group": group,
        "source": "project-original",
        "source_version": "numeric-compare-v1",
        "license": "project-original; generated offline for the capability plan",
        "split": "train" if "train" in group else "dev",
        "messages": [
            {"role": "user", "content": PREFIX.format(a=a, b=b)},
            {"role": "assistant", "content": text},
        ],
    }


def pairs_for(level):
    if level == "d1":
        vals = range(10)
        return sorted({tuple(sorted((a, b))) for a in vals for b in vals})
    if level == "d2":
        return sorted({tuple(sorted((x, y))) for x in range(10, 100) for y in range(10) if x != y})
    return sorted({tuple(sorted((a, b))) for a in range(10, 100) for b in range(10, 100)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/numeric-compare/v1")
    ap.add_argument("--dev-ratio", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    manifest = {"seed": args.seed, "dev_ratio": args.dev_ratio, "splits": {}}

    for level in ("d1", "d2", "d3"):
        pairs = pairs_for(level)
        rng.shuffle(pairs)
        cut = int(len(pairs) * (1 - args.dev_ratio))
        splits = {"train": pairs[:cut], "dev": pairs[cut:]}
        for split, chosen in splits.items():
            rows = []
            for a, b in chosen:
                group = f"{level}-{split}-{a}-{b}"
                rows.append(make_row(level, a, b, group))
                rows.append(make_row(level, b, a, group))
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
            print(path, len(rows), counts)

    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
