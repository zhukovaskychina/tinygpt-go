#!/usr/bin/env python3
"""恢复并生成排序课程 O1–O2（data/sorting/v1），推导链写出三对比较。

背景：2026-11-30 12:36 本仓库的 `data/sorting/v1/o1-*.sorting.jsonl`、`o2-*.sorting.jsonl`
与 `manifest.json` 被一个并行会话误覆盖，原生成脚本未入库、无法还原。本脚本按计划 4.2b
记录的规格重新生成等价数据：

  O1  三个互不相同的一位数，穷举 C(10,3)=120 组   192 行训练 / 48 行开发
  O2  0–99 三个互不相同的数，至少一个两位数，500 组  800 行训练 / 200 行开发
      推导风格按三元组的实际形态分 place / tens / plain 三档

推导链写出**三对比较**（A-B、A-C、B-C），答案写成 `3、5、9`：`ParseReasonAnswer` 的
答案字段禁止 `,，` 与空格，顿号可用。按无序三元组切分，训练与开发不共享任何组合。

字段与同目录未被覆盖的 o3/o4 保持一致。
"""

import argparse
import hashlib
import itertools
import json
import random
from pathlib import Path

SEP = "、"


def digits(n):
    return divmod(n, 10) if n >= 10 else (None, n)


def rel(a, b):
    return "大于" if a > b else "小于" if a < b else "相等"


def clause(x, y):
    """一条两数比较的推导前提，以 "x<关系>y" 收尾。"""
    r = rel(x, y)
    tx, ux = digits(x)
    ty, uy = digits(y)
    if tx is None and ty is None:
        return f"{x}和{y}比，都是一位数，按数字大小，{x}{r}{y}"
    if (tx is None) != (ty is None):
        big, small = (x, y) if tx is not None else (y, x)
        return f"{big}和{small}比，{big}是两位数，{small}是一位数，位数多的数大，所以{x}{r}{y}"
    if tx != ty:
        return (
            f"{x}和{y}都是两位数，从十位比起：{x}的十位是{tx}，{y}的十位是{ty}，"
            f"{tx}{rel(tx, ty)}{ty}，所以{x}{r}{y}"
        )
    return f"{x}和{y}都是两位数，十位都是{tx}，比个位：{ux}{rel(ux, uy)}{uy}，所以{x}{r}{y}"


def style_of(triple):
    """O2 的三种推导形态；O2 的三元组一律至少含一个两位数。

    place  一位数与两位数混在一起 -> 用"位数多的数大"
    tens   全是两位数且至少两位十位相同 -> 必须比较个位
    plain  全是两位数、十位各不相同 -> 直接比十位
    """
    two = [n for n in triple if n >= 10]
    if len(two) < 3:
        return "place"
    return "tens" if len({n // 10 for n in triple}) < 3 else "plain"


def make_row(level, presented, descending):
    ordered = sorted(presented, reverse=descending)
    a, b, c = ordered
    tail = f"{'从大到小' if descending else '从小到大'}是{SEP.join(map(str, ordered))}"
    chain = (
        f"先比{a}和{b}，{clause(a, b)}；"
        f"再比{a}和{c}，{clause(a, c)}；"
        f"最后比{b}和{c}，{clause(b, c)}；{tail}"
    )
    direction = "从大到小" if descending else "从小到大"
    triple = tuple(sorted(presented))
    answer = SEP.join(map(str, ordered))
    return {
        "id": f"{level}-" + "-".join(map(str, presented)) + ("-desc" if descending else "-asc"),
        "category": f"sorting-{level}",
        "task": f"sorting-{level}",
        "difficulty": level,
        "question": f"请把{SEP.join(map(str, presented))}{direction}排序。",
        "answer": answer,
        "group": f"{level}-" + "-".join(map(str, triple)),
        "scene_group": f"{level}-" + "-".join(map(str, triple)),
        "source": "project-original",
        "source_version": "sorting-v1",
        "license": "project-original; generated for the ordering curriculum",
        "nums": list(presented),
        "sorted": list(ordered),
        "style": "plain" if level == "o1" else style_of(triple),
        "messages": [
            {"role": "user", "content": f"请把{SEP.join(map(str, presented))}{direction}排序。"},
            {"role": "assistant", "content": f"推导：{chain}；答案：{answer}。"},
        ],
    }


def triples_o1():
    return [tuple(c) for c in itertools.combinations(range(10), 3)]


def triples_o2(rng, count):
    """按 place / tens / plain 轮流取，三种推导风格尽量均分。

    plain 是"三个数都是一位数"，全空间只有 C(10,3)=120 组，不足 1/3 时按实际数量封顶，
    余量由 place / tens 补齐。
    """
    buckets = {"place": [], "tens": [], "plain": []}
    for cand in itertools.combinations(range(100), 3):
        if max(cand) < 10:
            continue
        buckets[style_of(cand)].append(cand)
    pools = {}
    for name, pool in buckets.items():
        rng.shuffle(pool)
        pools[name] = pool
    picked, cursor = [], {name: 0 for name in pools}
    while len(picked) < count:
        progressed = False
        for name, pool in pools.items():
            if len(picked) >= count:
                break
            if cursor[name] < len(pool):
                picked.append(pool[cursor[name]])
                cursor[name] += 1
                progressed = True
        if not progressed:
            break
    picked.sort()
    return picked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/sorting/v1")
    ap.add_argument("--train-ratio", type=float, default=0.8)
    ap.add_argument("--o2-count", type=int, default=500)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    vocab = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    manifest.update({"seed": args.seed, "train_ratio": args.train_ratio})
    manifest.setdefault("levels", {})

    builders = {"o1": triples_o1(), "o2": triples_o2(rng, args.o2_count)}
    oov = set()
    for level, triples in builders.items():
        triples = list(triples)
        rng.shuffle(triples)
        cut = int(len(triples) * args.train_ratio)
        for split, subset in (("train", triples[:cut]), ("dev", triples[cut:])):
            rows = []
            for t in subset:
                presented = list(t)
                rng.shuffle(presented)
                rows.append(make_row(level, presented, True))
                rows.append(make_row(level, presented, False))
            path = root / f"{level}-{split}.sorting.jsonl"
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for row in rows:
                    oov |= {ch for ch in row["question"] + row["messages"][1]["content"] if ch not in vocab}
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            styles = {}
            for row in rows:
                styles[row["style"]] = styles.get(row["style"], 0) + 1
            manifest["levels"].setdefault(level, {})[split] = {
                "triples": len(subset),
                "rows": len(rows),
                "styles": styles,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print(f"{path}  triples={len(subset)} rows={len(rows)} {styles}")

    # 目录里还可能有别的档位（o3/o4）由其他脚本生成：一并登记，保证清单完整。
    for path in sorted(root.glob("*-*.sorting.jsonl")):
        level, split = path.name[: -len(".sorting.jsonl")].split("-", 1)
        entry = manifest["levels"].setdefault(level, {}).setdefault(split, {})
        entry["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        entry.setdefault("rows", len(path.read_text(encoding="utf-8").splitlines()))
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("OOV:", "".join(sorted(oov)) if oov else 0)
    if oov:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
