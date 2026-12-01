#!/usr/bin/env python3
"""生成大小排序课程 O1–O2：三个数排出全序，推导链逐步写出两两比较。

O1  三个互不相同的一位数        只用到数字大小
O2  三个互不相同的 0–99 数       位值比较（位数不同 / 十位比较 / 个位比较）

与 D1–D3 的关系：D1–D3 是"两个数比一次"，O1–O2 是"三个数排全序"，
每一步仍是同一套比较原语，新增的是**传递**与**按比较结果决定下一步找谁**。

题目要求"从大到小"或"从小到大"各出一遍；答案写成 `7、5、3` 形式。
推导链格式固定为：
    先找最大的：<比A与B>，<比A与C>，所以A最大；剩下B和C，<比B与C>，所以B第二，C最小。
    从大到小是A、B、C；答案：A、B、C。
按**无序三元组**拆分训练/开发：同一组三个数字的两个问法都在同一侧，
开发集因此是完全未见的数字组合，不是背诵。
"""

import argparse
import hashlib
import json
import random
from pathlib import Path

VOCAB = Path("data/vocab/unified-v1/vocabulary.txt")


def rel(a, b):
    return "大于" if a > b else "小于"


def cmp_chain(a, b):
    """一条两数比较的推导，返回不带句号的字符串。"""
    if a >= 10 and b >= 10:
        ta, ua = divmod(a, 10)
        tb, ub = divmod(b, 10)
        if ta != tb:
            return (
                f"{a}和{b}都是两位数，从十位比起：{a}的十位是{ta}，{b}的十位是{tb}，"
                f"{ta}{rel(ta, tb)}{tb}，所以{a}{rel(a, b)}{b}"
            )
        return f"{a}和{b}都是两位数，十位都是{ta}，比个位：{ua}{rel(ua, ub)}{ub}，所以{a}{rel(a, b)}{b}"
    if a >= 10 or b >= 10:
        big, small = (a, b) if a >= 10 else (b, a)
        return f"{big}和{small}比，{big}是两位数，{small}是一位数，位数多的数大，所以{a}{rel(a, b)}{b}"
    return f"{a}和{b}比，都是一位数，按数字大小，{a}{rel(a, b)}{b}"


def sort_chain(nums, descending):
    # 两种问法必须走不同的推导起点：若都从"找最大"开始，两行只差最后一句，
    # 模型可以直接抄那句而不做任何比较。
    if not descending:
        w1, w2, w3 = sorted(nums)
        return (
            f"先找最小的：{cmp_chain(w1, w2)}，{cmp_chain(w1, w3)}，"
            f"所以{w1}最小；剩下{w2}和{w3}，{cmp_chain(w2, w3)}，"
            f"所以{w2}第二，{w3}最大。从小到大是{w1}、{w2}、{w3}"
        )
    best, mid, worst = sorted(nums, reverse=True)
    chain = (
        f"先找最大的：{cmp_chain(best, mid)}，{cmp_chain(best, worst)}，"
        f"所以{best}最大；剩下{mid}和{worst}，{cmp_chain(mid, worst)}，"
        f"所以{mid}第二，{worst}最小。"
    )
    order = [best, mid, worst] if descending else [worst, mid, best]
    return chain + f"从{'大' if descending else '小'}到{'小' if descending else '大'}是" + "、".join(map(str, order))


def make_row(level, triple, descending):
    nums = sorted(triple, reverse=True)
    order = nums if descending else list(reversed(nums))
    answer = "、".join(map(str, order))
    question = (
        f"请把{'、'.join(map(str, triple))}从{'大' if descending else '小'}到"
        f"{'小' if descending else '大'}排列。"
    )
    return {
        "id": f"{level}-{'-'.join(map(str, nums))}-{'desc' if descending else 'asc'}-"
        f"{hashlib.sha256(question.encode()).hexdigest()[:12]}",
        "category": f"numeric-sort-{level}",
        "task": f"numeric-sort-{level}",
        "difficulty": "basic",
        "question": question,
        "answer": answer,
        "group": f"{level}-{'-'.join(map(str, nums))}",
        "scene_group": f"{level}-{'-'.join(map(str, nums))}",
        "source": "project-original",
        "source_version": "numeric-sort-v1",
        "license": "project-original; generated for the numeric sorting curriculum",
        "nums": list(triple),
        "direction": "desc" if descending else "asc",
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": f"推导：{sort_chain(triple, descending)}；答案：{answer}。"},
        ],
    }


def triples_o1():
    return [(a, b, c) for a in range(10) for b in range(a + 1, 10) for c in range(b + 1, 10)]


def triples_o2(rng, count):
    seen, out = set(), []
    while len(out) < count:
        cand = tuple(rng.sample(range(100), 3))
        if max(cand) < 10:
            continue
        key = tuple(sorted(cand))
        if key in seen:
            continue
        seen.add(key)
        out.append(cand)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/numeric-sort/v1")
    ap.add_argument("--train-ratio", type=float, default=0.8)
    ap.add_argument("--o2-count", type=int, default=500)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    vocab = VOCAB.read_text(encoding="utf-8") if VOCAB.exists() else ""

    builders = {"o1": triples_o1(), "o2": triples_o2(rng, args.o2_count)}
    manifest = {"seed": args.seed, "train_ratio": args.train_ratio, "levels": {}}
    oov = set()

    for level, triples in builders.items():
        triples = list(triples)
        rng.shuffle(triples)
        cut = int(len(triples) * args.train_ratio)
        for split, subset in (("train", triples[:cut]), ("dev", triples[cut:])):
            rows = []
            for t in subset:
                for desc in (True, False):
                    rows.append(make_row(level, t, desc))
            path = root / f"{level}-{split}.proof.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for row in rows:
                    text = row["messages"][1]["content"] + row["question"]
                    oov |= {ch for ch in text if ch not in vocab}
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            digits = {}
            for row in rows:
                digits[row["direction"]] = digits.get(row["direction"], 0) + 1
            manifest["levels"].setdefault(level, {})[split] = {
                "triples": len(subset),
                "rows": len(rows),
                "directions": digits,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print(f"{path}  triples={len(subset)} rows={len(rows)} {digits}")

    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("OOV:", "".join(sorted(oov)) if oov else 0)
    if oov:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
