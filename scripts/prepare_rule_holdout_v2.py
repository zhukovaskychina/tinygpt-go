#!/usr/bin/env python3
"""Rule-holdout corpus v2: distractors + shuffled facts, so summing every number fails.

Compared with v1, each scene inserts unrelated facts (same unit for chains,
a different unit for extraction) and shuffles fact order. The answer requires
following the entity path, not adding every number in the prompt.

Families: chain-compare, transaction-chain, counterfactual-size, extract,
number-chain. Train units 8, holdout units 6 (zero name/unit overlap);
chain length 2-6 train, 7-9 holdout. Views: base always, renamed p=0.5,
counterfactual p=0.5, sharing counterfactual_group.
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
OUT = ROOT / "data/reasoning-rule-holdout-v2/v1"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
SEED = 20261203
LEAD = "青白黑红绿蓝紫灰金银铜铁花草木石山水云雨雪风星月天地海河湖江林森沙岛岸峰谷洞井泉溪潮春夏秋冬东西南北中"
TAIL = "球盒杯灯书窗门笔纸帽衣鞋桌桥楼塔城村乡州府县镇街巷道路山川海湖泉溪谷峰岭崖洞井田林石沙土"
BLOCK = set("请根据已知信息回答。答案：比大小和吗是否无法确定在，；？。：推导根据已知事实判断由得")
REL_WORD = {">": "大", "<": "小", "=": "一样大"}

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
FACT = re.compile(r"^(.+?)比(.+?)(多|高|远|重|大)(\d+)(.+)。$")
STEP = re.compile(r"^F(\d+)得(.+?)比(.+?)(多|高|远|重|大)(\d+)(.+)$")
NUMSTEP = re.compile(r"^F(\d+)得(\d+)比(\d+)多(\d+)$")


def unit_ok(u, vocab):
    for part in u[0:9]:
        if not set(part.replace("{}", "")) <= vocab:
            return False
    return True


def build_pools(vocab):
    lead = [c for c in LEAD if c in vocab and c not in BLOCK]
    tail = [c for c in TAIL if c in vocab and c not in BLOCK]
    names = [a + b for a, b in ((a, b) for a in lead for b in tail)]
    names = [n for n in dict.fromkeys(names) if set(n) <= vocab and not (set(n) & BLOCK)]
    random.Random(SEED).shuffle(names)
    return {"train": names[:1200], "dev": names[1200:1700], "holdout": names[1700:2200]}


def chain_path(edges, src, dst):
    """edges: list of (a, b, k, pos). Undirected BFS; returns ordered path edges or None."""
    adj = {}
    for e in edges:
        adj.setdefault(e[0], []).append(e)
        adj.setdefault(e[1], []).append(e)
    if src not in adj or dst not in adj:
        return None
    prev = {src: None}
    queue = [src]
    while queue:
        cur = queue.pop(0)
        if cur == dst:
            break
        for e in adj.get(cur, []):
            nxt = e[1] if e[0] == cur else e[0]
            if nxt in prev:
                continue
            prev[nxt] = (cur, e)
            queue.append(nxt)
    if dst not in prev:
        return None
    out, cur = [], dst
    while prev[cur] is not None:
        cur, e = prev[cur]
        out.append(e)
    out.reverse()
    return out


def render_chain_compare(people, ks, unit, rng, pool, n_distract, extra_units=()):
    label, more, q_diff = unit[0], unit[1], unit[3]
    items = [{"a": people[i], "b": people[i + 1], "k": ks[i], "chain": True}
             for i in range(len(ks))]
    fresh = [n for n in pool if n not in people]
    others = []
    for _ in range(n_distract):
        a, b = rng.sample(fresh, 2)
        others += [a, b]
        # half of the distractors use a holdout unit: the token appears in the
        # input but never as the answer, so this run can tell "cannot copy the
        # unit" apart from "cannot reason".
        fmt = rng.choice(extra_units)[1] if extra_units and rng.random() < 0.5 else more
        items.append({"a": a, "b": b, "k": rng.randint(2, 99), "fmt": fmt, "chain": False})
    rng.shuffle(items)
    for pos, it in enumerate(items, 1):
        it["pos"] = pos
    facts = [f"{it['a']}比{it['b']}{(it.get('fmt') or more).format(it['k'])}。" for it in items]
    total, running, steps = sum(ks), 0, []
    for it in sorted((x for x in items if x["chain"]), key=lambda x: people.index(x["a"])):
        running += it["k"]
        steps.append(f"F{it['pos']}得{people[0]}比{it['b']}{more.format(running)}")
    q = f"{people[0]}比{people[-1]}{q_diff}？"
    return {"facts": facts, "question": q, "answer": f"{total}{label}", "others": others,
            "target": "推导：" + "；".join(steps) + f"；答案：{total}{label}。"}


def render_transaction(a, receivers, xs, now, unit, rng, pool, n_distract, extra_units=()):
    label, orig_q = unit[0], unit[5]
    items = [f"{a}给{b}{x}{label}。" for b, x in zip(receivers, xs)]
    fresh = [n for n in pool if n != a and n not in receivers]
    others = []
    for _ in range(n_distract):
        who = rng.choice(fresh)
        others.append(who)
        fmt = rng.choice(extra_units)[2] if extra_units and rng.random() < 0.5 else "有{}" + label
        items.append(f"{who}{fmt.format(rng.randint(1, 50))}。")
    items.append(f"{a}现在有{now}{label}。")
    rng.shuffle(items)
    ans = now + sum(xs)
    target = (f"推导：现在有{now}，先后给出" + "和".join(str(x) for x in xs)
              + f"，原来有{now}加" + "加".join(str(x) for x in xs) + f"等于{ans}；答案：{ans}{label}。")
    return {"facts": items, "question": f"{a}{orig_q}？", "others": others,
            "answer": f"{ans}{label}", "target": target}


def closure(facts):
    adj = {}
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
                            new.add(r)
                    if not new <= seen.get(dst, set()):
                        seen.setdefault(dst, set()).update(new)
                        changed = True
        reach[src] = seen
    return reach


def compare_answer(facts, x, y):
    rels = closure(facts).get(x, {}).get(y, set())
    if ">" in rels and "<" not in rels:
        return "是"
    if "<" in rels and ">" not in rels:
        return "否"
    return "无法确定"


def render_compare(facts, x, y, rng, pool, n_distract):
    extra, others = [], []
    used = {n for _, _, n in facts}
    fresh = [n for n in pool if n not in used]
    for _ in range(n_distract):
        a, b = rng.sample(fresh, 2)
        others += [a, b]
        extra.append((a, rng.choice((">", "<")), b))
    allfacts = facts + extra
    rng.shuffle(allfacts)
    texts = [f"{a}比{b}{REL_WORD[rel]}。" for a, rel, b in allfacts]
    ans = compare_answer(facts, x, y)
    return {"facts": texts, "question": f"{x}比{y}大吗？", "answer": ans, "others": others,
            "target": f"推导：根据已知事实判断；答案：{ans}。"}


def render_extract(people, values, unit, kind, sub, rng, units, n_distract, extra_units=()):
    label, absf, q_value, noun, maxw, minw = unit[0], unit[2], unit[4], unit[6], unit[7], unit[8]
    facts = [f"{p}{absf.format(v)}。" for p, v in zip(people, values)]
    if n_distract:
        other = rng.choice([u for u in list(units) + list(extra_units) if u[0] != label])
        facts.append(f"{rng.choice(people)}{other[2].format(rng.randint(1, 50))}。")
    rng.shuffle(facts)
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
    return {"facts": facts, "question": f"谁的{noun}最{word}？", "answer": who, "target": f"{who}。"}


def render_number(ks, kind, rng, n_distract):
    start = sum(ks) + rng.randint(10, 99)
    nums = [start]
    for k in ks:
        nums.append(nums[-1] - k)
    if kind == "diff":
        items = [{"a": nums[i], "b": nums[i + 1], "k": ks[i], "chain": True} for i in range(len(ks))]
        used = set(nums)
        for _ in range(n_distract):
            u, v = rng.sample([n for n in range(10, 200) if n not in used], 2)
            if u < v:
                u, v = v, u
            items.append({"a": u, "b": v, "k": u - v, "chain": False})
        rng.shuffle(items)
        for pos, it in enumerate(items, 1):
            it["pos"] = pos
        facts = [f"{it['a']}比{it['b']}多{it['k']}。" for it in items]
        total, running, steps = sum(ks), 0, []
        for it in sorted((x for x in items if x["chain"]), key=lambda x: nums.index(x["a"])):
            running += it["k"]
            steps.append(f"F{it['pos']}得{nums[0]}比{it['b']}多{running}")
        return {"facts": facts, "question": f"{nums[0]}比{nums[-1]}多多少？", "answer": str(total),
                "target": "推导：" + "；".join(steps) + f"；答案：{total}。"}
    items = [{"a": nums[i], "b": nums[i + 1], "chain": True} for i in range(len(ks))]
    used = set(nums)
    stray = []
    for _ in range(max(1, n_distract)):
        u, v = rng.sample([x for x in range(10, 200) if x not in used], 2)
        hi, lo = max(u, v), min(u, v)
        stray.append((hi, lo))
        items.append({"a": hi, "b": lo, "chain": False})
    rng.shuffle(items)
    for pos, it in enumerate(items, 1):
        it["pos"] = pos
    facts = [f"{it['a']}大于{it['b']}。" for it in items]
    chain_steps = [f"F{it['pos']}得{it['a']}大于{it['b']}"
                   for it in sorted((x for x in items if x["chain"]), key=lambda x: nums.index(x["a"]))]
    pick = rng.random()
    if pick < 1 / 3:
        return {"facts": facts, "question": f"{nums[0]}大于{nums[-1]}吗？", "answer": "是",
                "target": "推导：" + "；".join(chain_steps) + "；答案：是。"}
    if pick < 2 / 3:
        return {"facts": facts, "question": f"{nums[-1]}大于{nums[0]}吗？", "answer": "否",
                "target": "推导：" + "；".join(chain_steps)
                          + f"；所以{nums[0]}大于{nums[-1]}，答案：否。"}
    y = rng.choice([x for pair in stray for x in pair])
    return {"facts": facts, "question": f"{nums[0]}大于{y}吗？", "answer": "无法确定",
            "target": f"推导：已知事实推不出{nums[0]}和{y}的关系；答案：无法确定。"}


def rename_map(rng, names, pool, forbidden):
    fresh = rng.sample([n for n in pool if n not in forbidden], len(names))
    return dict(zip(names, fresh))


def apply_rename(rendered, mapping):
    def sub(text):
        for old in sorted(mapping, key=len, reverse=True):
            text = text.replace(old, mapping[old])
        return text
    return {"facts": [sub(f) for f in rendered["facts"]], "question": sub(rendered["question"]),
            "answer": sub(rendered["answer"]), "target": sub(rendered["target"])}


def verify_row(row):
    facts, task, answer = row["facts"], row["task"], row["answer"]
    if task == "chain-compare":
        parsed, positions = [], []
        for i, f in enumerate(facts):
            m = FACT.fullmatch(f)
            if not m:
                raise ValueError(f"bad fact {f}")
            parsed.append((m.group(1), m.group(2), int(m.group(4)), i + 1, m.group(5)))
        m = re.fullmatch(r"(.+?)比(.+?)(多|高|远|重|大)多少(.+)\？", row["question"].split("。")[-1])
        src, dst = m.group(1), m.group(2)
        path = chain_path([(a, b, k, p, s) for a, b, k, p, s in parsed], src, dst)
        if not path:
            raise ValueError("no path")
        total = sum(e[2] for e in path)
        label = row["unit"]
        if any(e[4] != label for e in path):
            raise ValueError("answer path uses a foreign unit")
        if answer != f"{total}{label}":
            raise ValueError(f"answer {answer} != {total}{label}")
        target = row["messages"][1]["content"]
        body = target[len("推导："):-len(f"；答案：{answer}。")]
        steps = body.split("；")
        if len(steps) != len(path):
            raise ValueError("step count")
        running = 0
        for i, step in enumerate(steps):
            m = STEP.fullmatch(step)
            if not m or int(m.group(1)) != path[i][3]:
                raise ValueError(f"citation mismatch at {i}: {step}")
            running += path[i][2]
            if int(m.group(5)) != running:
                raise ValueError(f"value mismatch at {i}")
    elif task == "transaction-chain":
        xs = [int(m.group(1)) for m in re.finditer(r"给\S+?(\d+)", "".join(facts))]
        now = int(re.search(r"现在有(\d+)", "".join(facts)).group(1))
        if answer != f"{now + sum(xs)}{row['unit']}":
            raise ValueError("transaction answer")
        if f"答案：{answer}。" not in row["messages"][1]["content"]:
            raise ValueError("transaction target")
    elif task == "counterfactual-size":
        pairs = []
        for f in facts:
            m = re.fullmatch(r"(.+?)比(.+?)(大|小|一样大)。", f)
            if not m:
                raise ValueError(f"bad compare fact {f}")
            pairs.append((m.group(1), ">" if m.group(3) == "大" else "<" if m.group(3) == "小" else "=", m.group(2)))
        m = re.fullmatch(r"(.+?)比(.+?)大吗？", row["question"].split("。")[-1])
        want = compare_answer(pairs, m.group(1), m.group(2))
        if answer != want:
            raise ValueError(f"compare {answer} != {want}")
    elif task == "extract":
        parsed = [re.fullmatch(r"(.+?)(?:有|高|重|今年|用了)(\d+)(.+)。", f) for f in facts]
        label = row["unit"]
        kind = row["category"].split("-", 1)[1]
        main = [(p.group(1), int(p.group(2))) for p in parsed
                if p and p.group(3) == label and p.group(1) in row["_scene_people"]]
        if kind == "people":
            want = "和".join(row["_scene_people"])
        elif kind == "value":
            want = f"{dict(main)[row['query_subject']]}{label}"
        else:
            top = max(v for _, v in main) if kind == "max" else min(v for _, v in main)
            want = [p for p, v in main if v == top][0]
        if answer != want:
            raise ValueError(f"extract {answer} != {want}")
    elif task == "number-chain":
        if row["category"].endswith("diff"):
            parsed = [re.fullmatch(r"(\d+)比(\d+)多(\d+)。", f) for f in facts]
            edges = [(m.group(1), m.group(2), int(m.group(3)), i + 1)
                     for i, m in enumerate(parsed) if m]
            m = re.fullmatch(r"(\d+)比(\d+)多多少？", row["question"].split("。")[-1])
            path = chain_path(edges, m.group(1), m.group(2))
            total = sum(e[2] for e in path)
            if answer != str(total):
                raise ValueError("number diff answer")
            target = row["messages"][1]["content"]
            body = target[len("推导："):-len(f"；答案：{total}。")]
            steps = body.split("；")
            running = 0
            for i, step in enumerate(steps):
                mm = NUMSTEP.fullmatch(step)
                if not mm or int(mm.group(1)) != path[i][3]:
                    raise ValueError("number citation")
                running += path[i][2]
                if int(mm.group(4)) != running:
                    raise ValueError("number value")
        else:
            parsed = [re.fullmatch(r"(\d+)大于(\d+)。", f) for f in facts]
            adj = {}
            for i, p in enumerate(parsed):
                if p:
                    adj.setdefault(p.group(1), []).append((p.group(2), i + 1))
            m = re.fullmatch(r"(\d+)大于(\d+)吗？", row["question"].split("。")[-1])
            src, dst = m.group(1), m.group(2)

            def reach(a, b):
                seen, stack = {a}, [a]
                while stack:
                    cur = stack.pop()
                    for nxt, _ in adj.get(cur, []):
                        if nxt == b:
                            return True
                        if nxt not in seen:
                            seen.add(nxt)
                            stack.append(nxt)
                return False

            want = "是" if reach(src, dst) else "否" if reach(dst, src) else "无法确定"
            if answer != want:
                raise ValueError(f"number rel {answer} != {want}")
            target = row["messages"][1]["content"]
            if not target.endswith(f"答案：{want}。"):
                raise ValueError("number rel target")
            if want in ("是", "否"):
                ids = [int(x) for x in re.findall(r"F(\d+)得", target)]
                if not ids:
                    raise ValueError("number rel no citations")
                prev = max(int(src), int(dst))
                for fid in ids:
                    fact = parsed[fid - 1]
                    if int(fact.group(1)) != prev:
                        raise ValueError("number rel citation not continuous")
                    prev = int(fact.group(2))
                if prev != min(int(src), int(dst)):
                    raise ValueError("number rel citation does not reach the query pair")


def build_row(index, family, view, rendered, group, chain_len, unit, category):
    user = "".join(rendered["facts"]) + rendered["question"]
    return {
        "id": f"rh2-{family}-{index:07d}-{view}",
        "task": family, "category": category, "difficulty": f"len-{chain_len}",
        "template": f"{category}-{chain_len}", "answer": rendered["answer"],
        "question": user, "facts": rendered["facts"], "unit": unit, "chain_len": chain_len,
        "view": view, "group": group, "counterfactual_group": group,
        "messages": [{"role": "user", "content": user},
                     {"role": "assistant", "content": rendered["target"]}],
    }


def emit_views(index, family, base, group, rng, names, pool, unit, category, chain_len,
               counterfactual, allow_rename=True):
    out = [build_row(index, family, "base", base, group, chain_len, unit, category)]
    if allow_rename and rng.random() < 0.5:
        forbidden = set(names) | set(base.get("others", []))
        out.append(build_row(index, family, "renamed",
                             apply_rename(base, rename_map(rng, names, pool, forbidden)),
                             group, chain_len, unit, category))
    if counterfactual is not None and rng.random() < 0.5:
        out.append(build_row(index, family, "counterfactual", counterfactual,
                             group, chain_len, unit, category))
    return out


def gen_chain_compare(rng, pool, index, units, lens, extra=()):
    unit = rng.choice(units)
    n = rng.choice(lens)
    people = rng.sample(pool, n + 1)
    ks = [rng.randint(2, 99) for _ in range(n)]
    nd = rng.choice((1, 1, 2))
    base = render_chain_compare(people, ks, unit, rng, pool, nd, extra)
    ks2 = ks[:]
    ks2[rng.randrange(n)] += rng.randint(1, 20)
    cf = render_chain_compare(people, ks2, unit, rng, pool, nd, extra)
    return emit_views(index, "chain-compare", base, f"rh2-cc-{index}", rng, people, pool,
                      unit[0], f"cc-{unit[9]}", n, cf)


def gen_transaction(rng, pool, index, units, lens, extra=()):
    unit = rng.choice(units)
    n = rng.choice(lens)
    people = rng.sample(pool, n + 1)
    xs = [rng.randint(1, 30) for _ in range(n)]
    now = rng.randint(1, 99)
    nd = rng.choice((1, 1, 2))
    base = render_transaction(people[0], people[1:], xs, now, unit, rng, pool, nd, extra)
    xs2 = xs[:]
    xs2[rng.randrange(n)] += rng.randint(1, 10)
    cf = render_transaction(people[0], people[1:], xs2, now, unit, rng, pool, nd, extra)
    return emit_views(index, "transaction-chain", base, f"rh2-tx-{index}", rng, people, pool,
                      unit[0], "tx-backward", n, cf)


def gen_counterfactual(rng, pool, index, units=None, lens=None, extra=()):
    n = rng.choice((2, 3))
    people = rng.sample(pool, n)
    facts = [(people[i], rng.choice((">", "<")), people[i + 1]) for i in range(n - 1)]
    x, y = people[0], people[-1]
    nd = rng.choice((0, 1))
    base = render_compare(facts, x, y, rng, pool, nd)
    cf_facts = facts[:]
    i = rng.randrange(len(cf_facts))
    a, rel, b = cf_facts[i]
    cf_facts[i] = (a, "<" if rel == ">" else ">", b)
    cf = render_compare(cf_facts, x, y, rng, pool, nd)
    return emit_views(index, "counterfactual-size", base, f"rh2-cf-{index}", rng, people, pool,
                      "", "cf-size", n, cf)


def gen_extract(rng, pool, index, units, lens=None, extra=()):
    unit = rng.choice(units)
    n = rng.randint(2, 4)
    people = rng.sample(pool, n)
    values = rng.sample(range(1, 100), n)
    nd = 1 if rng.random() < 0.4 else 0
    kinds = ("people", "value", "max", "min")
    out = []
    for j, kind in enumerate((kinds[index % 4], kinds[(index + 1) % 4])):
        sub = rng.choice(people) if kind == "value" else None
        row = build_row(index, "extract", "base",
                        render_extract(people, values, unit, kind, sub, rng, units, nd, extra),
                        f"rh2-ee-{index}", n, unit[0], f"ee-{kind}")
        row["id"] = f"{row['id']}-{j}"
        row["_scene_people"] = people
        if kind == "value":
            row["query_subject"] = sub
        out.append(row)
    return out


def gen_number(rng, pool, index, units=None, lens=None, extra=()):
    n = rng.choice(lens)
    kind = "diff" if rng.random() < 0.5 else "rel"
    ks = [rng.randint(2, 40) for _ in range(n)]
    nd = rng.choice((1, 1, 2))
    base = render_number(ks, kind, rng, nd)
    ks2 = ks[:]
    ks2[rng.randrange(n)] += rng.randint(1, 10)
    cf = render_number(ks2, kind, rng, nd)
    return emit_views(index, "number-chain", base, f"rh2-nc-{index}", rng, ["数字"], pool,
                      "", f"nc-{kind}", n, cf, allow_rename=False)


def generate(pool, rows, index0, holdout, units_train, units_hold):
    rng = random.Random(SEED + index0)
    units = units_hold if holdout else units_train
    extra = units_train if holdout else units_hold
    lens = HOLDOUT_LENS if holdout else TRAIN_LENS
    gens = (gen_chain_compare, gen_transaction, gen_number, gen_counterfactual, gen_extract)
    out = []
    i = 0
    while len(out) < rows:
        out.extend(gens[i % 5](rng, pool, index0 + i, units, lens, extra))
        i += 1
    return out


def main():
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
    if not units_hold:
        raise ValueError("no holdout unit fits vocab")
    if {u[0] for u in units_train} & {u[0] for u in units_hold}:
        raise ValueError("unit overlap")
    pools = build_pools(vocab)
    OUT.mkdir(parents=True)
    train = generate(pools["train"], args.train_rows, 0, False, units_train, units_hold)
    dev = generate(pools["dev"], args.dev_rows, 30_000_000, False, units_train, units_hold)
    holdout = generate(pools["holdout"], args.holdout_rows, 40_000_000, True, units_train, units_hold)
    for row in train + dev + holdout:
        verify_row(row)
        row.pop("_scene_people", None)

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
        "schema": "reasoning-rule-holdout-v2",
        "status": "frozen-before-training",
        "seed": SEED,
        "pools": {k: len(v) for k, v in pools.items()},
        "counts": {"train": len(train), "dev": len(dev), "holdout": len(holdout)},
        "units_train": [u[0] for u in units_train],
        "units_holdout": [u[0] for u in units_hold],
        "train_chain_lengths": list(TRAIN_LENS),
        "holdout_chain_lengths": list(HOLDOUT_LENS),
        "views": "base always; renamed p=0.5 (not for number-chain); counterfactual p=0.5",
        "design": "unit holdout + chain-length extrapolation + 1-2 distractor facts + shuffled facts; derivation cites fact positions after shuffle",
        "tasks": dict(Counter(r["task"] for r in train)),
        "train_views": dict(Counter(r["view"] for r in train)),
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: man[k] for k in ("counts", "units_train", "units_holdout", "tasks", "train_views")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
