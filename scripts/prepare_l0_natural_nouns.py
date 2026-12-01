#!/usr/bin/env python3
"""L0 自然名词数据：2–3 字名词、无后缀 vs 加 `球` 对照、类别探针。

动机：上一版所有实体都写成 `X球`，`球` 是固定锚点，模型可以靠它定位实体、靠首字查表。
本数据把同一批自然名词渲染成两种风格：

  bare    : `梅花比麻雀大。`          无后缀
  suffix  : `梅花球比麻雀球大。`      加 `球` 对照（保留旧锚点）

另加一个独立的 category 任务：`梅花属于哪一类？花、鸟、鱼、虫、兽。` -> `花`。
类别任务只做语义探针，不混进 copy/binding 的 train-all。

50 个训练名词（5 类 ×10）+ 20 个留出名词（每类 4）。留出名词按字符是否在训练名词
里出现过分类；自然名词里只有 2/20 是“全已见字符”，其余 18 个至少含一个新字。
"""

import argparse
import hashlib
import itertools
import json
import random
from pathlib import Path

VOCAB = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))

NOUNS = {
    "花": ["梅花", "桃花", "菊花", "兰花", "荷花", "桂花", "玫瑰", "牡丹", "芍药", "茉莉",
           "杜鹃", "水仙", "百合", "康乃馨"],
    "鸟": ["麻雀", "燕子", "喜鹊", "乌鸦", "老鹰", "鸽子", "孔雀", "天鹅", "鹦鹉", "黄鹂",
           "画眉", "白鹤", "翠鸟", "海鸥"],
    "鱼": ["鲤鱼", "鲫鱼", "草鱼", "金鱼", "鲨鱼", "带鱼", "鳗鱼", "鲢鱼", "章鱼", "墨鱼",
           "鲸鱼", "鳄鱼", "甲鱼", "黄花鱼"],
    "虫": ["蚂蚁", "蜜蜂", "蝴蝶", "蜻蜓", "蚊子", "苍蝇", "螳螂", "蟋蟀", "甲虫", "知了",
           "萤火虫", "蜗牛", "蚯蚓", "瓢虫"],
    "兽": ["老虎", "狮子", "犀牛", "狐狸", "野狼", "小鹿", "黑熊", "猎豹", "猴子", "兔子",
           "骏马", "黄牛", "绵羊", "松鼠"],
}
TRAIN_PER_CAT = 10
DEV_PER_CAT = 4

TRAIN_NOUNS = [n for cat in NOUNS for n in NOUNS[cat][:TRAIN_PER_CAT]]
DEV_NOUNS = [n for cat in NOUNS for n in NOUNS[cat][TRAIN_PER_CAT:TRAIN_PER_CAT + DEV_PER_CAT]]
NOUN_CATEGORY = {n: cat for cat, ns in NOUNS.items() for n in ns}

assert len(TRAIN_NOUNS) == 50, len(TRAIN_NOUNS)
assert len(DEV_NOUNS) == 20, len(DEV_NOUNS)
assert not (set(TRAIN_NOUNS) & set(DEV_NOUNS))
assert len(NOUN_CATEGORY) == 70
for n in TRAIN_NOUNS + DEV_NOUNS:
    assert 2 <= len(n) <= 3, n
    assert all(c in VOCAB for c in n), (n, [c for c in n if c not in VOCAB])
    assert "球" not in n and "比" not in n and "大" not in n and "和" not in n, n
for a in TRAIN_NOUNS + DEV_NOUNS:
    for b in TRAIN_NOUNS + DEV_NOUNS:
        if a != b:
            assert a not in b, (a, b)


def entity(noun, style):
    return noun + "球" if style == "suffix" else noun


def row(task, style, split, qid, question, answer, group, difficulty, support, noun_category=""):
    r = {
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
        "source_version": "l0-natural-nouns-v1",
        "license": "project-original; generated for the natural-noun control",
        "support": support,
        "template": 0,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": f"答案：{answer}。"},
        ],
    }
    if noun_category:
        r["noun_category"] = noun_category
    return r


def gen_copy(style, split, strings, difficulty):
    rows = []
    for i, s in enumerate(strings):
        qid = f"l0-t00-{style}-{split}-{i:05d}"
        q = f"请重复：{s}。"
        rows.append(row("t00", style, split, qid, q, s, qid, difficulty, [s]))
    return rows


def gen_entity(style, task, split, pairs, difficulty):
    rows = []
    for a, b in pairs:
        x, y = entity(a, style), entity(b, style)
        gid = f"l0-{task}-{style}-{split}-{a}-{b}"
        for first, second in ((x, y), (y, x)):
            fact = f"{first}比{second}大。"
            if task == "t01":
                q = fact + "这句话里比较的是哪两个？"
                ans = f"{first}和{second}"
            else:
                q = fact + "谁更大？"
                ans = first
            rows.append(row(task, style, split, f"{gid}-{first}-{second}", q, ans, gid, difficulty, [fact]))
    return rows


def gen_category(split, nouns, difficulty):
    rows = []
    for noun in nouns:
        cat = NOUN_CATEGORY[noun]
        q = f"{noun}属于哪一类？花、鸟、鱼、虫、兽。"
        gid = f"l0-t05-{split}-{noun}"
        rows.append(row("t05", "category", split, gid, q, cat, gid, difficulty,
                        [f"{noun}属于{cat}。"], cat))
    return rows


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/l0-natural-nouns/v1")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)

    all_train_pairs = list(itertools.combinations(TRAIN_NOUNS, 2))
    rng.shuffle(all_train_pairs)
    train_pairs = all_train_pairs[:800]
    dev_same_pairs = all_train_pairs[800:1000]
    dev_new_pairs = list(itertools.combinations(DEV_NOUNS, 2))
    rng.shuffle(dev_new_pairs)

    ordered_train = [(a, b) for a, b in train_pairs] + [(b, a) for a, b in train_pairs]
    rng.shuffle(ordered_train)
    ordered_dev_same = [(a, b) for a, b in dev_same_pairs] + [(b, a) for a, b in dev_same_pairs]
    ordered_dev_new = [(a, b) for a, b in dev_new_pairs] + [(b, a) for a, b in dev_new_pairs]

    files = {}
    counts = {}
    for style in ("bare", "suffix"):
        d = root / style
        d.mkdir(parents=True, exist_ok=True)

        single_train = [entity(rng.choice(TRAIN_NOUNS), style) for _ in range(1000)]
        concat_train = [entity(a, style) + entity(b, style) for a, b in ordered_train[:1000]]
        t00_train = gen_copy(style, "train", single_train + concat_train, "train")
        t00_same = gen_copy(style, "dev-same", [entity(a, style) + entity(b, style) for a, b in ordered_dev_same],
                            "same-entity")
        t00_new = gen_copy(
            style, "dev-new",
            [entity(n, style) for n in DEV_NOUNS] +
            [entity(a, style) + entity(b, style) for a, b in ordered_dev_new],
            "new-entity")

        write_jsonl(d / "t00-train.jsonl", t00_train)
        write_jsonl(d / "t00-dev-same.jsonl", t00_same)
        write_jsonl(d / "t00-dev-new.jsonl", t00_new)
        for name, rows in (("t00-train", t00_train), ("t00-dev-same", t00_same), ("t00-dev-new", t00_new)):
            files[f"{style}/{name}.jsonl"] = hashlib.sha256((d / f"{name}.jsonl").read_bytes()).hexdigest()
            counts[f"{style}/{name}.jsonl"] = len(rows)

        for task in ("t01", "t02"):
            train = gen_entity(style, task, "train", train_pairs, "train")
            same = gen_entity(style, task, "dev-same", dev_same_pairs, "same-entity")
            new = gen_entity(style, task, "dev-new", dev_new_pairs, "new-entity")
            write_jsonl(d / f"{task}-train.jsonl", train)
            write_jsonl(d / f"{task}-dev-same.jsonl", same)
            write_jsonl(d / f"{task}-dev-new.jsonl", new)
            for name, rows in ((f"{task}-train", train), (f"{task}-dev-same", same), (f"{task}-dev-new", new)):
                files[f"{style}/{name}.jsonl"] = hashlib.sha256((d / f"{name}.jsonl").read_bytes()).hexdigest()
                counts[f"{style}/{name}.jsonl"] = len(rows)

        train_all = []
        for task in ("t00", "t01", "t02"):
            train_all += [json.loads(line) for line in (d / f"{task}-train.jsonl").read_text(encoding="utf-8").splitlines()]
        rng.shuffle(train_all)
        write_jsonl(d / "train-all.jsonl", train_all)
        files[f"{style}/train-all.jsonl"] = hashlib.sha256((d / "train-all.jsonl").read_bytes()).hexdigest()
        counts[f"{style}/train-all.jsonl"] = len(train_all)

        dev_all = []
        for split in ("dev-same", "dev-new"):
            for task in ("t00", "t01", "t02"):
                dev_all += [json.loads(line) for line in (d / f"{task}-{split}.jsonl").read_text(encoding="utf-8").splitlines()]
        rng.shuffle(dev_all)
        write_jsonl(d / "dev-all.jsonl", dev_all)
        files[f"{style}/dev-all.jsonl"] = hashlib.sha256((d / "dev-all.jsonl").read_bytes()).hexdigest()
        counts[f"{style}/dev-all.jsonl"] = len(dev_all)

    cat_dir = root / "category"
    cat_dir.mkdir(parents=True, exist_ok=True)
    for split, nouns, difficulty in (
        ("train", TRAIN_NOUNS, "train"),
        ("dev-seen", TRAIN_NOUNS, "same-entity"),
        ("dev-new", DEV_NOUNS, "new-entity"),
    ):
        rows = gen_category(split, nouns, difficulty)
        write_jsonl(cat_dir / f"t05-{split}.jsonl", rows)
        files[f"category/t05-{split}.jsonl"] = hashlib.sha256((cat_dir / f"t05-{split}.jsonl").read_bytes()).hexdigest()
        counts[f"category/t05-{split}.jsonl"] = len(rows)

    train_chars = set("".join(TRAIN_NOUNS))
    dev_overlap = {}
    for n in DEV_NOUNS:
        miss = [c for c in n if c not in train_chars]
        dev_overlap[n] = {"all_chars_seen": not miss, "missing": miss}

    manifest = {
        "seed": args.seed,
        "purpose": "natural 2-3 char nouns; bare vs suffix; separate category probe",
        "nouns": {
            "train": TRAIN_NOUNS,
            "dev": DEV_NOUNS,
            "categories": {cat: {"train": NOUNS[cat][:TRAIN_PER_CAT], "dev": NOUNS[cat][TRAIN_PER_CAT:TRAIN_PER_CAT + DEV_PER_CAT]}
                           for cat in NOUNS},
        },
        "dev_char_overlap": dev_overlap,
        "styles": {"bare": "no suffix", "suffix": "noun + 球 (anchor control)"},
        "splits": {
            "train": "800 held-in noun pairs; t00 1000 single + 1000 concat rows",
            "dev-same": "200 held-out pairs of train nouns; t00 concat only",
            "dev-new": "20 new nouns; all 190 pairs ×2 orders; t00 20 singles + 380 concats",
            "category": "t05 separate: train 50, dev-seen 50 (fit check), dev-new 20",
        },
        "files": files,
        "rows": counts,
    }
    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    for k in sorted(counts):
        print(f"{k}  rows={counts[k]}")
    print("dev all_chars_seen:", sum(1 for v in dev_overlap.values() if v["all_chars_seen"]), "/", len(DEV_NOUNS))


if __name__ == "__main__":
    main()
