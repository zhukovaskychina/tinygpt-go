#!/usr/bin/env python3
"""L0 copy-expand: 用扩大的名字池训练/验收"复制"这一步。

动机（2026-11-30 诊断）：原 L0 的 12 个训练实体名让模型学会了闭集查表；全新实体名
（甚至字符在词表/预训练里见过的名字）输出 0%，任意数字串也抄不下来。本数据把训练名
池扩到 120 个，并留出两套名字：

  dev-seen   : 字符在检查点预训练输入里出现过（token 范数高），但从未做过 L0 实体；
  dev-unseen : 字符在检查点预训练输入里也没出现过（token 范数接近初始化），只保证在词表内。

四个子任务，全部 direct 协议（`答案：X。`）：

  T0.0  纯复制     `请重复：3500。` -> `3500`
  T0.1  实体抽取   `甲球比乙球大。这句话里比较的是哪两个？` -> `甲球和乙球`
  T0.2  关系方向   `甲球比乙球大。谁更大？` -> `甲球`
  T0.4v 字段取值   `甲的数是3500，乙的数是2800。甲的数是多少？` -> `3500`

本版刻意不做比较、多跳和组合，先把"复制/字段绑定"单独过 gate。

生成器不读检查点；名字池是离线按 `out/l0-entities/l0-entities.json.step2000.json` 的
token 范数筛选后硬编码的，保证数据可复现。
"""

import argparse
import hashlib
import itertools
import json
import random
from pathlib import Path

# 120 个训练名：从常见颜色/植物/动物/自然/器物字里选，排除原 L0 的 12 个名、
# 模板字、以及两套留出名字。脚本会 assert 数量。
TRAIN_CANDIDATES = list(dict.fromkeys(
    "甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥"
    "红橙黄绿青蓝紫灰白黑"
    "金银铜铁锡铅锌钢"
    "花草木林森松柏杨柳梅兰竹菊桃李杏梨枣栗禾米豆麦稻"
    "山水河江湖海泉溪石岩峰谷川原野田土沙云雨风雪雷电"
    "日月星辰天地火光冰霜露雾霞虹"
    "龙虎豹狼熊鹿马牛羊鸡犬兔猫鼠鱼鸟鹰燕雀蝶蜂"
    "春夏秋冬东南西北中"
    "书画琴棋诗酒茶香糖蜜果瓜菜"
    "船车门窗桌椅杯碗盘壶"
    "舟桥塔楼台亭笔墨纸砚刀枪弓盾油盐酱醋锅碗瓢盆"
    "狮象狐猴猿鹅鸭鳄钟表镜灯伞扇箱柜洲岛岸滩漠丘陵"
    "苗蕾蕊藤蔓荞粱黍褐棕"
))

VOCAB = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))

OLD_TRAIN = set("甲乙丙丁戊己庚辛红蓝绿黄")
TEMPLATE_CHARS = set("比大这句话里较的是哪两个谁更球答案推导根据已知信息判断。，？：")

# 字符在 warm-4161/L0 检查点的 token 范数：seen 1.65–2.27，unseen 0.45–0.52。
SEEN_NAMES = list("花石水海香粉兔苹蕉橡园房室厨厅书客灰紫乌")
UNSEEN_NAMES = list("晶芝岩鹤星秋峰西剑渡艳恩瑟彼坤阁飞驹图隐")

TRAIN_NAMES = [
    c for c in TRAIN_CANDIDATES
    if c not in OLD_TRAIN and c not in TEMPLATE_CHARS
    and c not in SEEN_NAMES and c not in UNSEEN_NAMES
    and c in VOCAB
][:120]

assert len(TRAIN_NAMES) == 120, len(TRAIN_NAMES)
assert len(SEEN_NAMES) == 20 and len(UNSEEN_NAMES) == 20
assert not (set(TRAIN_NAMES) & set(SEEN_NAMES + UNSEEN_NAMES))


def row(task, split, qid, question, answer, group, difficulty, support):
    return {
        "id": qid,
        "category": f"l0-{task}",
        "task": f"l0-{task}",
        "difficulty": difficulty,
        "question": question,
        "answer": answer,
        "group": group,
        "scene_group": group,
        "source": "project-original",
        "source_version": "l0-copy-expand-v1",
        "license": "project-original; generated for the copy-generalization control",
        "support": support,
        "template": 0,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": f"答案：{answer}。"},
        ],
    }


def ball(name):
    return name + "球"


def rand_digits(rng, length):
    first = rng.randint(1, 9)
    rest = "".join(str(rng.randint(0, 9)) for _ in range(length - 1))
    s = str(first) + rest
    return "-" + s if rng.random() < 0.3 else s


def rand_number(rng):
    digits = rng.randint(1, 9)
    value = rng.randint(max(1, 10 ** (digits - 1)), 10 ** digits - 1)
    return -value if rng.random() < 0.3 else value


def unique_digits(rng, n, used):
    out = []
    while len(out) < n:
        s = rand_digits(rng, rng.randint(1, 12))
        if s not in used:
            used.add(s)
            out.append(s)
    return out


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def gen_copy(rng, split, names, count_digits, count_names, digit_pool, name_builder, difficulty):
    rows = []
    strings = unique_digits(rng, count_digits, digit_pool)
    strings += [name_builder(rng) for _ in range(count_names)]
    for i, s in enumerate(strings):
        q = f"请重复：{s}。"
        rows.append(row("t00", split, f"l0-t00-{split}-{i:05d}", q, s,
                        f"l0-t00-{split}-{i:05d}", difficulty, [s]))
    return rows


def gen_entity(rng, task, split, pairs, difficulty):
    rows = []
    for a, b in pairs:
        x, y = ball(a), ball(b)
        for first, second in ((x, y), (y, x)):
            gid = f"l0-{task}-{split}-{a}-{b}"
            fact = f"{first}比{second}大。"
            if task == "t01":
                q = fact + "这句话里比较的是哪两个？"
                ans = f"{first}和{second}"
            else:
                q = fact + "谁更大？"
                ans = first
            rows.append(row(task, split, f"{gid}-{first}-{second}", q, ans, gid, difficulty, [fact]))
    return rows


def gen_value(rng, split, pairs, difficulty):
    rows = []
    for i, (a, b) in enumerate(pairs):
        x, y = rand_number(rng), rand_number(rng)
        while y == x:
            y = rand_number(rng)
        gid = f"l0-t04v-{split}-{i:05d}-{a}-{b}"
        scene = f"{a}的数是{x}，{b}的数是{y}。"
        for who, val in ((a, x), (b, y)):
            q = scene + f"{who}的数是多少？"
            rows.append(row("t04v", split, f"{gid}-{who}", q, str(val), gid, difficulty,
                            [f"{who}的数是{val}。"]))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/l0-copy-expand/v1")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)

    all_train_pairs = list(itertools.combinations(TRAIN_NAMES, 2))
    rng.shuffle(all_train_pairs)
    train_pairs = all_train_pairs[:2000]
    dev_pairs = all_train_pairs[2000:2500]
    seen_pairs = list(itertools.combinations(SEEN_NAMES, 2))
    unseen_pairs = list(itertools.combinations(UNSEEN_NAMES, 2))
    rng.shuffle(seen_pairs)
    rng.shuffle(unseen_pairs)

    splits = [
        ("train", TRAIN_NAMES, train_pairs, "train"),
        ("dev-same", TRAIN_NAMES, dev_pairs, "same-entity"),
        ("dev-seen", SEEN_NAMES, seen_pairs, "new-entity-seen-char"),
        ("dev-unseen", UNSEEN_NAMES, unseen_pairs, "new-entity-unseen-char"),
    ]

    use = set()
    files = {}
    for split, names, pairs, difficulty in splits:
        t01 = gen_entity(rng, "t01", split, pairs, difficulty)
        t02 = gen_entity(rng, "t02", split, pairs, difficulty)
        write_jsonl(root / f"t01-{split}.jsonl", t01)
        write_jsonl(root / f"t02-{split}.jsonl", t02)
        files[f"t01-{split}.jsonl"] = len(t01)
        files[f"t02-{split}.jsonl"] = len(t02)

        if split == "train":
            vpairs = train_pairs[:1000]
        elif split == "dev-same":
            vpairs = dev_pairs[:500]
        elif split == "dev-seen":
            vpairs = seen_pairs[:100]
        else:
            vpairs = unseen_pairs[:100]
        t04 = gen_value(rng, split, vpairs, difficulty)
        write_jsonl(root / f"t04v-{split}.jsonl", t04)
        files[f"t04v-{split}.jsonl"] = len(t04)

    # 纯复制：训练用数字串 + 单名 + 两名拼接；dev 用新数字串 / 新拼接 / 留出名字。
    digit_pool = set()
    t00_train = gen_copy(
        rng, "train", TRAIN_NAMES, 1500, 1500, digit_pool,
        lambda r: ball(r.choice(TRAIN_NAMES)), "train")
    # 另加 1000 条两名拼接，训练"复制更长的已见 token 序列"；dev-same 的拼接必须与训练不重题。
    train_concat = set()
    concat_train = []
    for i in range(1000):
        while True:
            a, b = rng.sample(TRAIN_NAMES, 2)
            s = ball(a) + ball(b)
            if s not in train_concat:
                train_concat.add(s)
                break
        q = f"请重复：{s}。"
        concat_train.append(row("t00", "train", f"l0-t00-train-c{i:05d}", q, s,
                                f"l0-t00-train-c{i:05d}", "train", [s]))
    t00_train += concat_train

    t00_same = gen_copy(
        rng, "dev-same", TRAIN_NAMES, 500, 0, digit_pool,
        lambda r: ball(r.choice(TRAIN_NAMES)), "same-entity")
    dev_concat = set()
    for i in range(500):
        while True:
            a, b = rng.sample(TRAIN_NAMES, 2)
            s = ball(a) + ball(b)
            if s not in train_concat and s not in dev_concat:
                dev_concat.add(s)
                break
        q = f"请重复：{s}。"
        t00_same.append(row("t00", "dev-same", f"l0-t00-dev-same-c{i:05d}", q, s,
                            f"l0-t00-dev-same-c{i:05d}", "same-entity", [s]))

    def heldout_copy(split, names, difficulty):
        strings = unique_digits(rng, 250, digit_pool)
        strings += [ball(n) for n in names]
        used = set(strings)
        while len(strings) < 500:
            a, b = rng.sample(names, 2)
            s = ball(a) + ball(b)
            if s not in used:
                used.add(s)
                strings.append(s)
        rows = []
        for i, s in enumerate(strings):
            q = f"请重复：{s}。"
            rows.append(row("t00", split, f"l0-t00-{split}-{i:05d}", q, s,
                            f"l0-t00-{split}-{i:05d}", difficulty, [s]))
        return rows

    t00_seen = heldout_copy("dev-seen", SEEN_NAMES, "new-entity-seen-char")
    t00_unseen = heldout_copy("dev-unseen", UNSEEN_NAMES, "new-entity-unseen-char")

    for split, rows in (("train", t00_train), ("dev-same", t00_same),
                        ("dev-seen", t00_seen), ("dev-unseen", t00_unseen)):
        write_jsonl(root / f"t00-{split}.jsonl", rows)
        files[f"t00-{split}.jsonl"] = len(rows)

    # 合并训练/开发视图；只做同一批题的重排，不产生新题。
    train_all = []
    for name in ("t00-train.jsonl", "t01-train.jsonl", "t02-train.jsonl", "t04v-train.jsonl"):
        train_all += [json.loads(line) for line in (root / name).read_text(encoding="utf-8").splitlines()]
    rng.shuffle(train_all)
    write_jsonl(root / "train-all.jsonl", train_all)

    dev_all = []
    for split in ("dev-same", "dev-seen", "dev-unseen"):
        for task in ("t00", "t01", "t02", "t04v"):
            dev_all += [json.loads(line) for line in (root / f"{task}-{split}.jsonl").read_text(encoding="utf-8").splitlines()]
    rng.shuffle(dev_all)
    write_jsonl(root / "dev-all.jsonl", dev_all)

    manifest = {
        "seed": args.seed,
        "purpose": "copy-generalization control: 120 train names + seen-char/unseen-char held-outs",
        "names": {
            "train": TRAIN_NAMES,
            "dev-seen": SEEN_NAMES,
            "dev-unseen": UNSEEN_NAMES,
        },
        "splits": {
            "train": "train pairs sampled from 120 train names; dev-same uses disjoint held-out pairs",
            "dev-same": "held-out pairs of train names",
            "dev-seen": "chars seen in warm-start inputs (token norm 1.65-2.27) but never L0 entities",
            "dev-unseen": "chars unseen in warm-start inputs (token norm 0.45-0.52), in vocabulary only",
        },
        "files": {},
        "rows": {},
    }
    for name, n in sorted(files.items()):
        p = root / name
        manifest["files"][name] = hashlib.sha256(p.read_bytes()).hexdigest()
        manifest["rows"][name] = n
    for name in ("train-all.jsonl", "dev-all.jsonl"):
        p = root / name
        manifest["files"][name] = hashlib.sha256(p.read_bytes()).hexdigest()
        manifest["rows"][name] = sum(1 for _ in p.open(encoding="utf-8"))
    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    for k in sorted(manifest["rows"]):
        print(f"{k}  rows={manifest['rows'][k]}")


if __name__ == "__main__":
    main()
