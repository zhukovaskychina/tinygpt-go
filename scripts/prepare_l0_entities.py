#!/usr/bin/env python3
"""L0 · 实体与关系：生成 T0.1–T0.4 课程。

动机：v1 的失败点在"模型既不知道问句在比谁，也基本没在读事实"——交换问句实体 62.5%
预测不变、翻转事实方向 81.2% 不变。L0 就是把这个能力单独拿出来教、单独拿出来测。

四个子任务，全部用 direct 协议（`答案：X。`），因为它们是抽取题，不该编造推导链：

  T0.1  实体抽取   `甲球比乙球大。`         问"这句话里比较的是哪两个？" -> `甲球和乙球`
  T0.2  关系方向   `甲球比乙球大。`         问"谁更大？"                 -> `甲球`
  T0.3  两句两关系 `甲球比丙球大。乙球比丙球大。` 问第几句 -> 该句的两个实体
  T0.4  数字实体   `甲的数是3500，乙的数是2800。` 问"谁的数大" / "甲的数是多少"

切分：12 个训练实体、4 个只在 dev-new 出现的实体；训练实体的无序对按 80/20 分成
train / dev-same。同一个无序对的问法必须同侧，否则等于把答案喂给开发集。
"""

import argparse
import hashlib
import itertools
import json
import random
from pathlib import Path

TRAIN_ENTITIES = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "红", "蓝", "绿", "黄"]
NEW_ENTITIES = ["紫", "橙", "灰", "黑"]


def ball(name):
    return name + "球"


def row(task, split, qid, question, answer, group, level):
    return {
        "id": qid,
        "category": f"l0-{task}",
        "task": f"l0-{task}",
        "difficulty": level,
        "question": question,
        "answer": answer,
        "group": group,
        "scene_group": group,
        "source": "project-original",
        "source_version": "l0-entities-v1",
        "license": "project-original; generated for the entity/relation curriculum",
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": f"答案：{answer}。"},
        ],
    }


def task_t01(pairs, split, level):
    out = []
    for a, b in pairs:
        x, y = ball(a), ball(b)
        for first, second in ((x, y), (y, x)):
            q = f"{first}比{second}大。这句话里比较的是哪两个？"
            out.append(row("t01", split, f"l0-t01-{split}-{first}-{second}", q,
                           f"{first}和{second}", f"l0-t01-{split}-{a}-{b}", level))
    return out


def task_t02(pairs, split, level):
    out = []
    for a, b in pairs:
        x, y = ball(a), ball(b)
        for fact_a, fact_b in ((x, y), (y, x)):
            q = f"{fact_a}比{fact_b}大。谁更大？"
            out.append(row("t02", split, f"l0-t02-{split}-{fact_a}-{fact_b}", q,
                           fact_a, f"l0-t02-{split}-{a}-{b}", level))
    return out


def task_t03(pairs, split, level):
    out = []
    for i, (a, b) in enumerate(pairs):
        c = None
        for cand in TRAIN_ENTITIES + NEW_ENTITIES:
            if cand not in (a, b):
                c = cand
                break
        if c is None:
            continue
        x, y, z = ball(a), ball(b), ball(c)
        scene = f"{x}比{z}大。{y}比{z}大。"
        out.append(row("t03", split, f"l0-t03-{split}-{a}-{b}-{c}-1", scene + "第一句说的是哪两个？",
                       f"{x}和{z}", f"l0-t03-{split}-{a}-{b}-{c}", level))
        out.append(row("t03", split, f"l0-t03-{split}-{a}-{b}-{c}-2", scene + "第二句说的是哪两个？",
                       f"{y}和{z}", f"l0-t03-{split}-{a}-{b}-{c}", level))
    return out


def rand_number(rng):
    """1–9 位，约三成负数。"""
    digits = rng.randint(1, 9)
    low = 0 if digits == 1 else 10 ** (digits - 1)
    high = 10 ** digits - 1
    value = rng.randint(max(low, 1), high)
    if rng.random() < 0.3:
        value = -value
    return value


def task_t04(rng, pairs, split, level, per_pair=6):
    out = []
    for k, (a, b) in enumerate(pairs):
        for j in range(per_pair):
            x, y = rand_number(rng), rand_number(rng)
            while y == x:
                y = rand_number(rng)
            scene = f"{a}的数是{x}，{b}的数是{y}。"
            bigger = a if x > y else b
            gid = f"l0-t04-{split}-{a}-{b}-{j}"
            out.append(row("t04", split, gid + "-who", scene + "谁的数大？", bigger, gid, level))
            out.append(row("t04", split, gid + "-val", scene + f"{a}的数是多少？", str(x), gid, level))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/l0-entities/v1")
    ap.add_argument("--train-ratio", type=float, default=0.8)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    vocab = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))

    pairs = list(itertools.combinations(TRAIN_ENTITIES, 2))
    rng.shuffle(pairs)
    cut = int(len(pairs) * args.train_ratio)
    train_pairs, dev_pairs = pairs[:cut], pairs[cut:]
    new_pairs = list(itertools.combinations(NEW_ENTITIES, 2))

    manifest = {"seed": args.seed, "train_ratio": args.train_ratio, "tasks": {}}
    oov = set()
    for task, builder in (
        ("t01", task_t01),
        ("t02", task_t02),
        ("t03", task_t03),
    ):
        for split, subset, level in (("train", train_pairs, "train"),
                                     ("dev-same", dev_pairs, "same-entity"),
                                     ("dev-new", new_pairs, "new-entity")):
            rows = builder(subset, split, level)
            for r in rows:
                oov |= {ch for ch in r["question"] + r["messages"][1]["content"] if ch not in vocab}
            path = root / f"{task}-{split}.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            manifest["tasks"].setdefault(task, {})[split] = {
                "rows": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            print(f"{path}  rows={len(rows)}")

    for split, subset, level in (("train", train_pairs, "train"),
                                 ("dev-same", dev_pairs, "same-entity"),
                                 ("dev-new", new_pairs, "new-entity")):
        rows = task_t04(rng, subset, split, level)
        for r in rows:
            oov |= {ch for ch in r["question"] + r["messages"][1]["content"] if ch not in vocab}
        path = root / f"t04-{split}.jsonl"
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        manifest["tasks"].setdefault("t04", {})[split] = {
            "rows": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        print(f"{path}  rows={len(rows)}")

    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("OOV:", "".join(sorted(oov)) if oov else 0)
    if oov:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
