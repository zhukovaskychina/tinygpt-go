#!/usr/bin/env python3
"""L0 行政区实体小课程：42 个实体、5 个层级，重点教实体抽取。

层级：国家 / 省份 / 城市 / 县区 / 乡镇。
训练 33 个实体，留出 9 个（每级 1–2 个）；留出实体的上级都在训练集里。

两种题面风格，必须分开训练：

  plain  : 中国是一个国家。
  marked : 【中国】是一个国家。

核心任务：

  t10 单实体抽取   `中国是一个国家。这句话里的实体是什么？` -> `中国`
  t11 带上下文类型 `中国是一个国家。中国是什么级别？`       -> `国家`
  t12 两实体抽取   `江苏属于中国。这句话里有哪两个实体？`   -> `江苏和中国`
  t13 隶属关系     `江苏属于中国。江苏属于哪里？`           -> `中国`
  t14 层级比较     `国家和省份，哪个级别更高？`             -> `国家`
  t15 闭卷类型     `中国是什么级别？`                       -> `国家`

t15 没有事实在题面里，是记忆探针；留出实体预期很低，只报告，不作为 gate。
t10/t12 才是“实体识别”的主指标。
"""

import argparse
import hashlib
import json
import random
from pathlib import Path

VOCAB = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))
LEVELS = ["国家", "省份", "城市", "县区", "乡镇"]
LEVEL_ORDER = {x: i for i, x in enumerate(LEVELS)}

ENTITIES = {
    "国家": ["中国", "美国", "日本", "德国", "法国", "英国", "俄罗斯", "印度", "巴西", "加拿大"],
    "省份": ["江苏", "浙江", "广东", "山东", "河南", "四川", "湖北", "湖南", "辽宁", "安徽"],
    "城市": ["南京", "苏州", "杭州", "宁波", "广州", "中山", "成都", "武汉", "郑州", "济南"],
    "县区": ["昆山", "江宁", "余杭", "萧山", "慈溪", "天河", "白云", "双流"],
    "乡镇": ["周庄镇", "千灯镇", "花桥镇", "陆家镇"],
}
TRAIN_COUNT = {"国家": 8, "省份": 8, "城市": 8, "县区": 6, "乡镇": 3}
DEV_COUNT = {"国家": 2, "省份": 2, "城市": 2, "县区": 2, "乡镇": 1}

TRAIN = [n for lv in LEVELS for n in ENTITIES[lv][:TRAIN_COUNT[lv]]]
DEV = [n for lv in LEVELS for n in ENTITIES[lv][TRAIN_COUNT[lv]:TRAIN_COUNT[lv] + DEV_COUNT[lv]]]
TYPE = {n: lv for lv, ns in ENTITIES.items() for n in ns}
assert len(TRAIN) == 33 and len(DEV) == 9
assert not (set(TRAIN) & set(DEV))

PARENT = {
    "江苏": "中国", "浙江": "中国", "广东": "中国", "山东": "中国", "河南": "中国",
    "四川": "中国", "湖北": "中国", "湖南": "中国", "辽宁": "中国", "安徽": "中国",
    "南京": "江苏", "苏州": "江苏", "杭州": "浙江", "宁波": "浙江", "广州": "广东",
    "中山": "广东", "成都": "四川", "武汉": "湖北", "郑州": "河南", "济南": "山东",
    "昆山": "苏州", "江宁": "南京", "余杭": "杭州", "萧山": "杭州", "慈溪": "宁波",
    "天河": "广州", "白云": "广州", "双流": "成都",
    "周庄镇": "昆山", "千灯镇": "昆山", "花桥镇": "昆山", "陆家镇": "昆山",
}

for n in TRAIN + DEV:
    assert 2 <= len(n) <= 4, n
    assert all(c in VOCAB for c in n), (n, [c for c in n if c not in VOCAB])
    assert not any(c in n for c in "是属和于。？：【】"), n
for a in TRAIN + DEV:
    for b in TRAIN + DEV:
        if a != b:
            assert a not in b, (a, b)
for n, p in PARENT.items():
    assert p in TRAIN, (n, p)  # 留出实体的上级必须在训练集里


def marked(n, style):
    return f"【{n}】" if style == "marked" else n


def fact(n, style):
    return f"{marked(n, style)}是一个{TYPE[n]}。"


def row(task, style, split, qid, question, answer, group, difficulty, support):
    return {
        "id": qid,
        "category": f"l0-{task}",
        "task": f"l0-{task}",
        "style": style,
        "difficulty": difficulty,
        "question": question,
        "answer": answer,
        "group": group,
        "scene_group": group,
        "source": "project-original",
        "source_version": "l0-admin-entities-v1",
        "license": "project-original; curated administrative facts; no external text copied",
        "support": support,
        "template": 0,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": f"答案：{answer}。"},
        ],
    }


def gen_extract_one(style, split, entities, difficulty):
    rows = []
    for n in entities:
        f = fact(n, style)
        if split == "dev-same":
            q = "请找出句子里的实体：" + f
        else:
            q = f + "这句话里的实体是什么？"
        rows.append(row("t10", style, split, f"l0-t10-{style}-{split}-{n}", q, n,
                        f"l0-t10-{n}", difficulty, [f]))
    return rows


def gen_type_context(style, split, entities, difficulty):
    rows = []
    for n in entities:
        f = fact(n, style)
        q = f + (f"{n}的级别是什么？" if split == "dev-same" else f"{n}是什么级别？")
        rows.append(row("t11", style, split, f"l0-t11-{style}-{split}-{n}", q, TYPE[n],
                        f"l0-t11-{n}", difficulty, [f]))
    return rows


def gen_extract_two(style, split, entities, difficulty):
    rows = []
    for n in entities:
        p = PARENT.get(n)
        if p is None:
            continue
        f = f"{marked(n, style)}属于{marked(p, style)}。"
        if split == "dev-same":
            q = "请找出句子里的两个实体：" + f
        else:
            q = f + "这句话里有哪两个实体？"
        rows.append(row("t12", style, split, f"l0-t12-{style}-{split}-{n}-{p}", q, f"{n}和{p}",
                        f"l0-t12-{n}-{p}", difficulty, [f]))
    return rows


def gen_relation(style, split, entities, difficulty):
    rows = []
    for n in entities:
        p = PARENT.get(n)
        if p is None:
            continue
        f = f"{marked(n, style)}属于{marked(p, style)}。"
        q = f + (f"{n}的上一级是什么？" if split == "dev-same" else f"{n}属于哪里？")
        rows.append(row("t13", style, split, f"l0-t13-{style}-{split}-{n}-{p}", q, p,
                        f"l0-t13-{n}-{p}", difficulty, [f]))
    return rows


def gen_level(style, split):
    pairs = [("国家", "省份"), ("省份", "城市"), ("城市", "县区"), ("县区", "乡镇"),
             ("国家", "城市"), ("省份", "县区"), ("城市", "乡镇"), ("国家", "乡镇")]
    rows = []
    for a, b in pairs:
        hi = a if LEVEL_ORDER[a] < LEVEL_ORDER[b] else b
        if split == "dev-same":
            q = f"请比较：{a}和{b}，哪个级别更高？"
        else:
            q = f"{a}和{b}，哪个级别更高？"
        rows.append(row("t14", style, split, f"l0-t14-{style}-{split}-{a}-{b}", q, hi,
                        f"l0-t14-{a}-{b}", "train", [f"{hi}高于{a if hi == b else b}。"]))
    return rows


def gen_type_closed(style, split, entities, difficulty):
    rows = []
    for n in entities:
        q = marked(n, style) + ("属于哪一级？" if split == "dev-same" else "是什么级别？")
        rows.append(row("t15", style, split, f"l0-t15-{style}-{split}-{n}", q, TYPE[n],
                        f"l0-t15-{n}", difficulty, [fact(n, "plain")]))
    return rows


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/l0-admin-entities/v1")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    files, counts = {}, {}

    for style in ("plain", "marked"):
        d = root / style
        d.mkdir(parents=True, exist_ok=True)
        tasks = {}
        tasks["t10-train"] = gen_extract_one(style, "train", TRAIN, "train")
        tasks["t10-dev-same"] = gen_extract_one(style, "dev-same", TRAIN, "same-entity")
        tasks["t10-dev-new"] = gen_extract_one(style, "dev-new", DEV, "new-entity")
        tasks["t11-train"] = gen_type_context(style, "train", TRAIN, "train")
        tasks["t11-dev-same"] = gen_type_context(style, "dev-same", TRAIN, "same-entity")
        tasks["t11-dev-new"] = gen_type_context(style, "dev-new", DEV, "new-entity")
        tasks["t12-train"] = gen_extract_two(style, "train", TRAIN, "train")
        tasks["t12-dev-same"] = gen_extract_two(style, "dev-same", TRAIN, "same-entity")
        tasks["t12-dev-new"] = gen_extract_two(style, "dev-new", DEV, "new-entity")
        tasks["t13-train"] = gen_relation(style, "train", TRAIN, "train")
        tasks["t13-dev-same"] = gen_relation(style, "dev-same", TRAIN, "same-entity")
        tasks["t13-dev-new"] = gen_relation(style, "dev-new", DEV, "new-entity")
        tasks["t14-train"] = gen_level(style, "train")
        tasks["t14-dev-same"] = gen_level(style, "dev-same")
        tasks["t15-train"] = gen_type_closed(style, "train", TRAIN, "train")
        tasks["t15-dev-same"] = gen_type_closed(style, "dev-same", TRAIN, "same-entity")
        tasks["t15-dev-new"] = gen_type_closed(style, "dev-new", DEV, "new-entity")

        for name, rows in tasks.items():
            write_jsonl(d / f"{name}.jsonl", rows)
            files[f"{style}/{name}.jsonl"] = hashlib.sha256((d / f"{name}.jsonl").read_bytes()).hexdigest()
            counts[f"{style}/{name}.jsonl"] = len(rows)

        train_all = []
        for name in ("t10-train", "t11-train", "t12-train", "t13-train", "t14-train", "t15-train"):
            train_all += [json.loads(line) for line in (d / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()]
        random.Random(args.seed).shuffle(train_all)
        write_jsonl(d / "train-all.jsonl", train_all)
        files[f"{style}/train-all.jsonl"] = hashlib.sha256((d / "train-all.jsonl").read_bytes()).hexdigest()
        counts[f"{style}/train-all.jsonl"] = len(train_all)

        dev_all = []
        for split in ("dev-same", "dev-new"):
            for name in ("t10", "t11", "t12", "t13", "t14", "t15"):
                p = d / f"{name}-{split}.jsonl"
                if p.exists():
                    dev_all += [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]
        random.Random(args.seed + 1).shuffle(dev_all)
        write_jsonl(d / "dev-all.jsonl", dev_all)
        files[f"{style}/dev-all.jsonl"] = hashlib.sha256((d / "dev-all.jsonl").read_bytes()).hexdigest()
        counts[f"{style}/dev-all.jsonl"] = len(dev_all)

    manifest = {
        "seed": args.seed,
        "purpose": "small administrative entity curriculum; entity extraction is the primary gate",
        "levels": LEVELS,
        "entities": {"train": TRAIN, "dev": DEV},
        "types": {n: TYPE[n] for n in TRAIN + DEV},
        "parents": {n: PARENT[n] for n in TRAIN + DEV if n in PARENT},
        "level_order": LEVEL_ORDER,
        "styles": {"plain": "no markers", "marked": "【entity】 spans"},
        "tasks": {
            "t10": "single entity extraction (primary)",
            "t11": "type with context fact",
            "t12": "two-entity extraction",
            "t13": "belongs-to relation",
            "t14": "level comparison",
            "t15": "closed-book type (memorization probe; not a gate)",
        },
        "splits": {
            "train": "33 train entities; dev-same reuses them with alternate templates",
            "dev-same": "same entities, alternate question wording; not held-out entities",
            "dev-new": "9 held-out entities; parents are all in train",
        },
        "files": files,
        "rows": counts,
    }
    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    for k in sorted(counts):
        print(f"{k}  rows={counts[k]}")


if __name__ == "__main__":
    main()
