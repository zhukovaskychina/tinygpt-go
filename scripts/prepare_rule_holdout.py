#!/usr/bin/env python3
"""Rule-holdout corpus: attribute/unit holdout, chain length 2-6 train / 7-9 holdout.

Families
--------
chain-compare : p0 比 p1 多 k 个苹果 ... -> p0 比 pn 多多少?  with 推导 folding
transaction   : a 给 b k 个苹果 ... 现在有 y -> 原来有几个?   with 推导
counterfactual: 2-3 fact size questions, base / renamed / flipped views
extract       : people/value/max/min over unit-bearing facts
number-chain  : unitless difference chains and transitivity questions

Views
-----
Every scene emits a base row; with probability 0.5 each it also emits a
renamed view (bijective entity renaming) and a counterfactual view (one
number or fact changed). Rows of one scene share counterfactual_group.

Prompts carry no task tag; targets carry 推导 chains with fact citations
that `verify_row` re-derives from the facts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-rule-holdout/v1"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
SEED = 20261202
LEAD = "青白黑红绿蓝紫灰金银铜铁花草木石山水云雨雪风星月天地海河湖江林森沙岛岸峰谷洞井泉溪潮春夏秋冬东西南北中"
TAIL = "球盒杯灯书窗门笔纸帽衣鞋桌桥楼塔城村乡州府县镇街巷道路山川海湖泉溪谷峰岭崖洞井田林石沙土"
BLOCK = set("请根据已知信息回答。答案：比大小和吗是否无法确定在，；？。：推导根据已知事实判断由得")
REL_WORD = {">": "大", "<": "小", "=": "一样大"}

# fields: label, more, abs, q_diff, q_value, orig_q, noun, max_word, min_word, attr
UNITS_TRAIN = [
    ("个苹果", "多{}个苹果", "有{}个苹果", "多多少个苹果", "有几个苹果", "原来有几个苹果", "苹果", "多", "少", "apple"),
    ("本书", "多{}本书", "有{}本书", "多多少本书", "有几本书", "原来有几本书", "书", "多", "少", "book"),
    ("颗糖", "多{}颗糖", "有{}颗糖", "多多少颗糖", "有几颗糖", "原来有几颗糖", "糖", "多", "少", "candy"),
    ("个球", "多{}个球", "有{}个球", "多多少个球", "有几个球", "原来有几个球", "球", "多", "少", "ball"),
    ("元", "多{}元", "有{}元", "多多少元", "有多少元", "原来有多少元", "钱", "多", "少", "money"),
    ("厘米", "高{}厘米", "高{}厘米", "高多少厘米", "高多少厘米", "原来高多少厘米", "身高", "高", "矮", "height"),
    ("千米", "远{}千米", "有{}千米", "远多少千米", "有多少千米", "原来有多少千米", "路程", "远", "近", "distance"),
    ("毫升", "多{}毫升", "有{}毫升", "多多少毫升", "有多少毫升", "原来有多少毫升", "容积", "大", "小", "volume"),
]
UNITS_HOLDOUT = [
    ("克", "重{}克", "重{}克", "重多少克", "重多少克", "原来重多少克", "重量", "重", "轻", "weight"),
    ("千克", "重{}千克", "重{}千克", "重多少千克", "重多少千克", "原来重多少千克", "重量", "重", "轻", "mass"),
    ("岁", "大{}岁", "今年{}岁", "大多少岁", "今年几岁", "原来几岁", "年龄", "大", "小", "age"),
    ("分钟", "多{}分钟", "用了{}分钟", "多多少分钟", "用了多少分钟", "原来用了多少分钟", "时间", "长", "短", "time"),
    ("平方米", "多{}平方米", "有{}平方米", "多多少平方米", "有多少平方米", "原来有多少平方米", "面积", "大", "小", "area"),
    ("吨", "多{}吨", "有{}吨", "多多少吨", "有多少吨", "原来有多少吨", "吨位", "大", "小", "tonnage"),
]
TRAIN_LENS = (2, 3, 4, 5, 6)
HOLDOUT_LENS = (7, 8, 9)


def unit_ok(u: tuple[str, ...], vocab: set[str]) -> bool:
    for part in (u[0], u[1], u[2], u[3], u[4], u[5], u[6], u[7], u[8]):
        if not set(part.replace("{}", "")) <= vocab:
            return False
    return True


def build_pools(vocab: set[str]) -> dict[str, list[str]]:
    lead = [c for c in LEAD if c in vocab and c not in BLOCK]
    tail = [c for c in TAIL if c in vocab and c not in BLOCK]
    names = [a + b for a in lead for b in tail]
    names = [n for n in dict.fromkeys(names) if set(n) <= vocab and not (set(n) & BLOCK)]
    random.Random(SEED).shuffle(names)
    return {"train": names[:1200], "dev": names[1200:1700], "holdout": names[1700:2200]}


def render_chain_compare(people: list[str], ks: list[int], unit: tuple[str, ...]) -> dict:
    label, more, _, q_diff = unit[0], unit[1], unit[2], unit[3]
    facts = [f"{people[i]}比{people[i + 1]}{more.format(ks[i])}。" for i in range(len(ks))]
    q = f"{people[0]}比{people[-1]}{q_diff}？"
    steps, running = [], 0
    for i, k in enumerate(ks):
        running += k
        steps.append(f"F{i + 1}得{people[0]}比{people[i + 1]}{more.format(running)}")
    total = sum(ks)
    target = "推导：" + "；".join(steps) + f"；答案：{total}{label}。"
    return {"facts": facts, "question": q, "answer": f"{total}{label}", "target": target}


def render_transaction(a: str, receivers: list[str], xs: list[int], now: int, unit: tuple[str, ...]) -> dict:
    label, orig_q = unit[0], unit[5]
    facts = [f"{a}给{b}{x}{label}。" for b, x in zip(receivers, xs)] + [f"{a}现在有{now}{label}。"]
    q = f"{a}{orig_q}？"
    ans = now + sum(xs)
    target = (f"推导：现在有{now}，先后给出" + "和".join(str(x) for x in xs)
              + f"，原来有{now}加" + "加".join(str(x) for x in xs) + f"等于{ans}；答案：{ans}{label}。")
    return {"facts": facts, "question": q, "answer": f"{ans}{label}", "target": target}


def closure(facts: list[tuple[str, str, str]]) -> dict[str, dict[str, set[str]]]:
    adj: dict[str, set[tuple[str, str]]] = {}
    for a, rel, b in facts:
        sym = "<" if rel == ">" else ">" if rel == "<" else "="
        adj.setdefault(a, set()).add((b, rel))
        adj.setdefault(b, set()).add((a, sym))
    reach = {}
    for src in adj:
        seen = {src: {"="}}
        changed = True
        while changed:
            changed = False
            for cur, rels in list(seen.items()):
                for dst, edge in adj.get(cur, ()):
                    new = set()
                    for r in rels:
                        if r == "=":
                            new.add(edge)
                        elif r == edge:
                            new.add(r)  # > ∘ > and < ∘ < compose; mixed is indeterminate
                    if not new <= seen.get(dst, set()):
                        seen.setdefault(dst, set()).update(new)
                        changed = True
        reach[src] = seen
    return reach


def compare_answer(facts: list[tuple[str, str, str]], x: str, y: str) -> str:
    rels = closure(facts).get(x, {}).get(y, set())
    if ">" in rels and "<" not in rels:
        return "是"
    if "<" in rels and ">" not in rels:
        return "否"
    return "无法确定"


def render_compare(facts: list[tuple[str, str, str]], x: str, y: str) -> dict:
    texts = [f"{a}比{b}{REL_WORD[rel]}。" for a, rel, b in facts]
    ans = compare_answer(facts, x, y)
    return {"facts": texts, "question": f"{x}比{y}大吗？", "answer": ans,
            "target": f"推导：根据已知事实判断；答案：{ans}。"}


def render_extract(people: list[str], values: list[int], unit: tuple[str, ...], kind: str,
                   sub: str | None) -> dict:
    label, absf, q_value, noun, maxw, minw = unit[0], unit[2], unit[4], unit[6], unit[7], unit[8]
    facts = [f"{p}{absf.format(v)}。" for p, v in zip(people, values)]
    if kind == "people":
        return {"facts": facts, "question": "这句话里提到了谁？",
                "answer": "和".join(people), "target": "和".join(people) + "。"}
    if kind == "value":
        v = values[people.index(sub)]
        return {"facts": facts, "question": f"{sub}{q_value}？",
                "answer": f"{v}{label}", "target": f"答案：{v}{label}。"}
    top = max(values) if kind == "max" else min(values)
    who = people[values.index(top)]
    word = maxw if kind == "max" else minw
    return {"facts": facts, "question": f"谁的{noun}最{word}？",
            "answer": who, "target": f"{who}。"}


def render_number(ks: list[int], kind: str) -> dict:
    start = sum(ks) + random.Random(sum(ks)).randint(10, 99)
    nums = [start]
    for k in ks:
        nums.append(nums[-1] - k)
    if kind == "diff":
        facts = [f"{nums[i]}比{nums[i + 1]}多{ks[i]}。" for i in range(len(ks))]
        steps, running = [], 0
        for i, k in enumerate(ks):
            running += k
            steps.append(f"F{i + 1}得{nums[0]}比{nums[i + 1]}多{running}")
        total = sum(ks)
        return {"facts": facts, "question": f"{nums[0]}比{nums[-1]}多多少？", "answer": str(total),
                "target": "推导：" + "；".join(steps) + f"；答案：{total}。"}
    facts = [f"{nums[i]}大于{nums[i + 1]}。" for i in range(len(ks))]
    return {"facts": facts, "question": f"{nums[0]}大于{nums[-1]}吗？", "answer": "是",
            "target": "推导：" + "；".join(f"F{i + 1}得{nums[i]}大于{nums[i + 1]}"
                                       for i in range(len(ks))) + "；答案：是。"}


def rename_map(rng: random.Random, names: list[str], pool: list[str]) -> dict[str, str]:
    fresh = rng.sample([n for n in pool if n not in names], len(names))
    return dict(zip(names, fresh))


def apply_rename(rendered: dict, mapping: dict[str, str]) -> dict:
    def sub(text: str) -> str:
        for old in sorted(mapping, key=len, reverse=True):
            text = text.replace(old, mapping[old])
        return text
    return {"facts": [sub(f) for f in rendered["facts"]], "question": sub(rendered["question"]),
            "answer": sub(rendered["answer"]), "target": sub(rendered["target"])}


CHAIN_FACT = re.compile(r"^(.+?)比(.+?)(多|高|远|重|大)(\d+)(.+)。$")
CHAIN_STEP = re.compile(r"^F(\d+)得(.+?)比(.+?)(多|高|远|重|大)(\d+)(.+)$")


def verify_row(row: dict) -> None:
    facts, task, answer = row["facts"], row["task"], row["answer"]
    if task == "chain-compare":
        parsed = [CHAIN_FACT.fullmatch(f) for f in facts]
        if not all(parsed):
            raise ValueError(f"bad chain fact: {facts}")
        subject = parsed[0].group(1)
        if any(parsed[i].group(2) != parsed[i + 1].group(1) for i in range(len(parsed) - 1)):
            raise ValueError("broken chain")
        total = sum(int(p.group(4)) for p in parsed)
        label = parsed[0].group(5)
        if answer != f"{total}{label}":
            raise ValueError(f"answer {answer} != {total}{label}")
        target = row["messages"][1]["content"]
        if not target.endswith(f"；答案：{answer}。"):
            raise ValueError("target answer mismatch")
        body = target[len("推导："):-len(f"；答案：{answer}。")]
        steps = body.split("；")
        if len(steps) != len(parsed):
            raise ValueError("step count mismatch")
        running = 0
        for i, step in enumerate(steps):
            m = CHAIN_STEP.fullmatch(step)
            if not m or int(m.group(1)) != i + 1 or m.group(2) != subject or m.group(3) != parsed[i].group(2):
                raise ValueError(f"bad step {i}: {step}")
            running += int(parsed[i].group(4))
            if int(m.group(5)) != running or m.group(6) != label:
                raise ValueError(f"step value mismatch {i}: {step}")
    elif task == "transaction-chain":
        xs = [int(m.group(1)) for m in re.finditer(r"给\S+?(\d+)", "".join(facts))]
        now = int(re.search(r"现在有(\d+)", "".join(facts)).group(1))
        label = row["unit"]
        if answer != f"{now + sum(xs)}{label}":
            raise ValueError(f"transaction answer {answer} != {now + sum(xs)}{label}")
        if f"答案：{answer}。" not in row["messages"][1]["content"]:
            raise ValueError("transaction target mismatch")
    elif task == "counterfactual-size":
        pairs = []
        for f in facts:
            m = re.fullmatch(r"(.+?)比(.+?)(大|小|一样大)。", f)
            if not m:
                raise ValueError(f"bad compare fact: {f}")
            pairs.append((m.group(1), ">" if m.group(3) == "大" else "<" if m.group(3) == "小" else "=", m.group(2)))
        m = re.fullmatch(r"(.+?)比(.+?)大吗？", row["question"].split("。")[-1])
        want = compare_answer(pairs, m.group(1), m.group(2))
        if answer != want or f"答案：{want}。" not in row["messages"][1]["content"]:
            raise ValueError(f"compare answer {answer} != {want}")
    elif task == "extract":
        parsed = [re.fullmatch(r"(.+?)(?:有|高|重|今年|用了)(\d+)(.+)。", f) for f in facts]
        if not all(parsed):
            raise ValueError(f"bad extract fact: {facts}")
        people = [p.group(1) for p in parsed]
        values = [int(p.group(2)) for p in parsed]
        label, q_value, noun = row["unit"], "", ""
        kind = row["category"].split("-", 1)[1]
        if kind == "people":
            if answer != "和".join(people):
                raise ValueError("people answer mismatch")
        elif kind == "value":
            sub = row["query_subject"]
            want = f"{values[people.index(sub)]}{label}"
            if answer != want:
                raise ValueError(f"value answer {answer} != {want}")
        else:
            top = max(values) if kind == "max" else min(values)
            if answer != people[values.index(top)]:
                raise ValueError("max/min answer mismatch")
    elif task == "number-chain":
        target = row["messages"][1]["content"]
        if row["category"].endswith("diff"):
            ks = [int(x) for x in re.findall(r"多(\d+)", "".join(facts))]
            if answer != str(sum(ks)):
                raise ValueError("number-chain answer mismatch")
            if not target.endswith(f"；答案：{sum(ks)}。"):
                raise ValueError("number-chain target mismatch")
        elif answer != "是":
            raise ValueError("number-chain rel answer mismatch")


def build_row(index: int, family: str, view: str, rendered: dict, group: str,
              chain_len: int, unit: str, category: str) -> dict:
    user = "".join(rendered["facts"]) + rendered["question"]
    return {
        "id": f"rh-{family}-{index:07d}-{view}",
        "task": family, "category": category, "difficulty": f"len-{chain_len}",
        "template": f"{category}-{chain_len}", "answer": rendered["answer"],
        "question": user, "facts": rendered["facts"], "unit": unit, "chain_len": chain_len,
        "view": view, "group": group, "counterfactual_group": group,
        "messages": [{"role": "user", "content": user},
                     {"role": "assistant", "content": rendered["target"]}],
    }


def emit_views(index, family, base, group, rng, names, pool, unit_label, category,
               chain_len, counterfactual, allow_rename=True) -> list[dict]:
    out = [build_row(index, family, "base", base, group, chain_len, unit_label, category)]
    if allow_rename and rng.random() < 0.5:
        out.append(build_row(index, family, "renamed",
                             apply_rename(base, rename_map(rng, names, pool)),
                             group, chain_len, unit_label, category))
    if counterfactual is not None and rng.random() < 0.5:
        out.append(build_row(index, family, "counterfactual", counterfactual,
                             group, chain_len, unit_label, category))
    return out


def gen_chain_compare(rng, pool, index, units, lens) -> list[dict]:
    unit = rng.choice(units)
    n = rng.choice(lens)
    people = rng.sample(pool, n + 1)
    ks = [rng.randint(2, 99) for _ in range(n)]
    base = render_chain_compare(people, ks, unit)
    ks2 = ks[:]
    ks2[rng.randrange(n)] += rng.randint(1, 20)
    cf = render_chain_compare(people, ks2, unit)
    return emit_views(index, "chain-compare", base, f"rh-cc-{index}", rng, people, pool,
                      unit[0], f"cc-{unit[9]}", n, cf)


def gen_transaction(rng, pool, index, units, lens) -> list[dict]:
    unit = rng.choice(units)
    n = rng.choice(lens)
    people = rng.sample(pool, n + 1)
    xs = [rng.randint(1, 30) for _ in range(n)]
    now = rng.randint(1, 99)
    base = render_transaction(people[0], people[1:], xs, now, unit)
    xs2 = xs[:]
    xs2[rng.randrange(n)] += rng.randint(1, 10)
    cf = render_transaction(people[0], people[1:], xs2, now, unit)
    return emit_views(index, "transaction-chain", base, f"rh-tx-{index}", rng, people, pool,
                      unit[0], "tx-backward", n, cf)


def gen_counterfactual(rng, pool, index, units=None, lens=None) -> list[dict]:
    n = rng.choice((2, 3))
    people = rng.sample(pool, n)
    facts = [(people[i], rng.choice((">", "<")), people[i + 1]) for i in range(n - 1)]
    x, y = people[0], people[-1]
    base = render_compare(facts, x, y)
    cf_facts = facts[:]
    i = rng.randrange(len(cf_facts))
    a, rel, b = cf_facts[i]
    cf_facts[i] = (a, "<" if rel == ">" else ">", b)
    cf = render_compare(cf_facts, x, y)
    return emit_views(index, "counterfactual-size", base, f"rh-cf-{index}", rng, people, pool,
                      "", "cf-size", n, cf)


def gen_extract(rng, pool, index, units, lens=None) -> list[dict]:
    unit = rng.choice(units)
    n = rng.randint(2, 4)
    people = rng.sample(pool, n)
    values = [rng.randint(1, 99) for _ in range(n)]
    kinds = ("people", "value", "max", "min")
    out = []
    for j, kind in enumerate((kinds[index % 4], kinds[(index + 1) % 4])):
        sub = rng.choice(people) if kind == "value" else None
        row = build_row(index, "extract", "base", render_extract(people, values, unit, kind, sub),
                        f"rh-ee-{index}", n, unit[0], f"ee-{kind}")
        row["id"] = f"{row['id']}-{j}"
        if kind == "value":
            row["query_subject"] = sub
        out.append(row)
    return out


def gen_number(rng, pool, index, units, lens) -> list[dict]:
    n = rng.choice(lens)
    kind = "diff" if rng.random() < 0.5 else "rel"
    ks = [rng.randint(2, 40) for _ in range(n)]
    base = render_number(ks, kind)
    ks2 = ks[:]
    ks2[rng.randrange(n)] += rng.randint(1, 10)
    cf = render_number(ks2, kind)
    return emit_views(index, "number-chain", base, f"rh-nc-{index}", rng, ["数字"], pool,
                      "", f"nc-{kind}", n, cf, allow_rename=False)


def generate(pool: list[str], rows: int, index0: int, holdout: bool) -> list[dict]:
    rng = random.Random(SEED + index0)
    units = UNITS_HOLDOUT if holdout else UNITS_TRAIN
    lens = HOLDOUT_LENS if holdout else TRAIN_LENS
    gens = (gen_chain_compare, gen_transaction, gen_number, gen_counterfactual, gen_extract)
    out: list[dict] = []
    i = 0
    while len(out) < rows:
        out.extend(gens[i % 5](rng, pool, index0 + i, units, lens))
        i += 1
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-rows", type=int, default=600_000)
    ap.add_argument("--dev-rows", type=int, default=12_000)
    ap.add_argument("--holdout-rows", type=int, default=12_000)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    vocab = set(VOCAB.read_text(encoding="utf-8"))
    vocab.discard("﻿")
    units_train = [u for u in UNITS_TRAIN if unit_ok(u, vocab)]
    units_hold = [u for u in UNITS_HOLDOUT if unit_ok(u, vocab)]
    dropped = [u[0] for u in UNITS_HOLDOUT if not unit_ok(u, vocab)]
    if not units_hold:
        raise ValueError("no holdout unit fits the vocabulary")
    if {u[0] for u in units_train} & {u[0] for u in units_hold}:
        raise ValueError("unit overlap between train and holdout")
    pools = build_pools(vocab)
    OUT.mkdir(parents=True)
    train = generate(pools["train"], args.train_rows, 0, False)
    dev = generate(pools["dev"], args.dev_rows, 30_000_000, False)
    holdout = generate(pools["holdout"], args.holdout_rows, 40_000_000, True)
    for row in train + dev + holdout:
        verify_row(row)

    def dump(name, rows):
        h = hashlib.sha256()
        with (OUT / name).open("wb") as fh:
            for row in rows:
                raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                fh.write(raw)
                h.update(raw)
        return h.hexdigest()

    files = {"train.jsonl": dump("train.jsonl", train),
             "dev.jsonl": dump("dev.jsonl", dev),
             "holdout.jsonl": dump("holdout.jsonl", holdout)}
    man = {
        "schema": "reasoning-rule-holdout-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "pools": {k: len(v) for k, v in pools.items()},
        "counts": {"train": len(train), "dev": len(dev), "holdout": len(holdout)},
        "units_train": [u[0] for u in units_train],
        "units_holdout": [u[0] for u in units_hold],
        "units_dropped_for_vocab": dropped,
        "train_chain_lengths": list(TRAIN_LENS),
        "holdout_chain_lengths": list(HOLDOUT_LENS),
        "views": "base always; renamed p=0.5 (not for number-chain); counterfactual p=0.5",
        "design": "unit/attribute holdout with zero name or unit overlap + chain-length extrapolation + derivation with fact citations",
        "tasks": dict(Counter(r["task"] for r in train)),
        "train_views": dict(Counter(r["view"] for r in train)),
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: man[k] for k in ("counts", "units_train", "units_holdout",
                                          "units_dropped_for_vocab", "tasks", "train_views")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
