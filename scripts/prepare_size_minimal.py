#!/usr/bin/env python3
"""最小可学性实验：单事实 + 一对问句，答案是/否。

回答的问题：在"一条事实、一个问题、只判断方向"这么小的条件下，模型能不能学会
把实体顺序映射到是/否。如果这个都学不会，证据监督、多跳传递都没有意义。

两个训练组，只差输入写法：
  sentence    事实 `甲球比乙球大。`，问句 `甲球比乙球大吗？`
  structured  事实 `甲球 > 乙球。`，问句 `甲球 > 乙球？`

每个无序实体对生成 4 行（事实方向 × 问句方向）：
  事实 A>B，问 A>B -> 是      事实 A>B，问 B>A -> 否
  事实 B>A，问 A>B -> 否      事实 B>A，问 B>A -> 是
这 4 行同属一个 group、必须同侧切分——只看问句、不看事实的基线最多答对一半。

三份数据：
  train       训练实体两两组合的 80%
  dev-same    同样这些实体、但训练里没出现过的组合（同实体·新场景）
  dev-new     完全没在训练里出现过的实体（新实体·新组合）

目标格式与 size 语料一致（`推导：根据已知信息判断；答案：X。`），
不把规则写进目标，避免用目标泄露答案。
"""

import argparse
import hashlib
import itertools
import json
import random
from pathlib import Path

PREFIX = "请根据已知信息回答。"

TRAIN_ENTITIES = ["甲球", "乙球", "丙球", "丁球", "戊球", "己球", "庚球", "辛球",
                  "红球", "蓝球", "绿球", "黄球", "紫球", "橙球", "灰球", "黑球"]
NEW_ENTITIES = ["青球", "白球", "金球", "银球", "棕球", "粉球", "褐球", "彩球"]


def fact_sentence(a, b, style):
    if style == "sentence":
        return f"{a}比{b}大。"
    return f"{a} > {b}。"


def question(a, b, style):
    if style == "sentence":
        return f"{a}比{b}大吗？"
    return f"{a} > {b}？"


def rows_for_pair(a, b, style, split, level):
    out = []
    for fact_a, fact_b in ((a, b), (b, a)):
        for q_a, q_b in ((a, b), (b, a)):
            answer = "是" if (fact_a, fact_b) == (q_a, q_b) else "否"
            out.append({
                "id": f"{style}-{split}-{a}-{b}-{fact_a}-{q_a}",
                "category": f"size-minimal-{style}",
                "task": "size",
                "difficulty": level,
                "question": PREFIX + fact_sentence(fact_a, fact_b, style) + question(q_a, q_b, style),
                "answer": answer,
                "group": f"{style}-{split}-{min(a,b)}-{max(a,b)}",
                "scene_group": f"{style}-{split}-{min(a,b)}-{max(a,b)}",
                "facts": [fact_sentence(fact_a, fact_b, style)],
                "support": ["f1"],
                "query_a": q_a,
                "query_b": q_b,
                "source": "project-original",
                "source_version": "size-minimal-v1",
                "license": "project-original; generated for the minimal learnability probe",
                "messages": [
                    {"role": "user", "content": PREFIX + fact_sentence(fact_a, fact_b, style) + question(q_a, q_b, style)},
                    {"role": "assistant", "content": f"推导：根据已知信息判断；答案：{answer}。"},
                ],
            })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/size-minimal/v1")
    ap.add_argument("--train-ratio", type=float, default=0.8)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    vocab = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))
    rng = random.Random(args.seed)
    manifest = {"seed": args.seed, "train_ratio": args.train_ratio, "styles": {}}
    oov_all = set()

    same_pairs = list(itertools.combinations(TRAIN_ENTITIES, 2))
    rng.shuffle(same_pairs)
    cut = int(len(same_pairs) * args.train_ratio)
    train_pairs = same_pairs[:cut]
    dev_same_pairs = same_pairs[cut:]
    dev_new_pairs = list(itertools.combinations(NEW_ENTITIES, 2))

    for style in ("sentence", "structured"):
        d = root / style
        d.mkdir(parents=True, exist_ok=True)
        manifest["styles"][style] = {}
        for name, pairs, level in (("train", train_pairs, "train"),
                                   ("dev-same", dev_same_pairs, "same-entity"),
                                   ("dev-new", dev_new_pairs, "new-entity")):
            rows = []
            for a, b in pairs:
                rows.extend(rows_for_pair(a, b, style, name, level))
            path = d / f"{name}.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for row in rows:
                    oov_all |= {ch for ch in row["question"] + row["messages"][1]["content"] if ch not in vocab}
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            manifest["styles"][style][name] = {
                "pairs": len(pairs),
                "rows": len(rows),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print(f"{path}  pairs={len(pairs)} rows={len(rows)}")

    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("OOV:", "".join(sorted(oov_all)) if oov_all else 0)
    if oov_all:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
