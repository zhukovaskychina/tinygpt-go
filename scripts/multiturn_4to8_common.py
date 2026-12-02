"""Deterministic generator for paired 4-8 turn Mandarin dialogues.

A segment is one training sample: the whole message list is concatenated by the
trainer, causal attention keeps each assistant reply conditional on earlier
messages, and every assistant turn is supervised exactly once.

Every segment carries `checks` describing the assistant turns whose content is
objectively verifiable.  The evaluator scores those checks under both gold
history and rolling (model-generated) history.  Generation uses two RNG streams:
`struct_rng` fixes templates, names, turn plan and graph topology, while
`value_rng` fixes counts and ranks.  Two segments with the same struct seed and
different value seeds are a controlled pair.
"""

from __future__ import annotations

import hashlib
import json
import random
import re

CATEGORIES = ("state", "anaphora", "ellipsis", "correction", "transitive")

# Name pools are disjoint and substring-free; dev and sealed names never occur
# in training segments.
TRAIN_F = (
    "小芳 小美 小雨 小婷 小雅 小欣 小月 小琳 小雪 小洁 小慧 小燕 小云 小霞 小玉 小梅 "
    "小兰 小菊 小荷 小茹 小薇 小露 小曼 小妮 小婉 小蕊 小蝶 小颖"
).split()
TRAIN_M = (
    "小明 小刚 小强 小杰 小军 小勇 小伟 小涛 小龙 小宇 小峰 小豪 小磊 小鹏 小飞 小辉 "
    "小斌 小健 小凯 小晨 小浩 小楠 小泽 小然 小博 小超 小东 小南 小北 小西"
).split()
DEV_F = "阿珍 阿玲 阿敏 阿娟 阿静 阿丽 阿红 阿梅".split()
DEV_M = "阿龙 阿虎 阿豹 阿彪 阿坤 阿鹏 阿勇 阿海".split()
SEALED_F = "贝贝 芳芳 婷婷 娜娜".split()
SEALED_M = "强强 军军 涛涛 亮亮".split()

POOLS = {
    "train": (tuple(TRAIN_F), tuple(TRAIN_M)),
    "dev": (tuple(DEV_F), tuple(DEV_M)),
    "sealed": (tuple(SEALED_F), tuple(SEALED_M)),
}

# noun, measure word, class
OBJECTS = (
    ("贴纸", "张", "stationery"), ("苹果", "个", "food"), ("铅笔", "支", "stationery"),
    ("书", "本", "stationery"), ("糖果", "颗", "food"), ("玻璃球", "颗", "toy"),
    ("卡片", "张", "stationery"), ("邮票", "枚", "stationery"), ("本子", "本", "stationery"),
    ("橡皮", "块", "stationery"), ("尺子", "把", "stationery"), ("气球", "个", "toy"),
    ("饼干", "块", "food"), ("鸡蛋", "个", "food"), ("桃子", "个", "food"),
    ("橘子", "个", "food"), ("花", "朵", "toy"), ("鱼", "条", "toy"),
    ("兔子", "只", "toy"), ("积木", "块", "toy"), ("拼图", "幅", "toy"),
    ("票", "张", "stationery"), ("贝壳", "个", "toy"), ("石子", "颗", "toy"),
    ("珠子", "颗", "toy"), ("车", "辆", "toy"), ("娃娃", "个", "toy"),
    ("球", "个", "toy"), ("星星", "颗", "toy"), ("面包", "个", "food"),
)
ADD_VERBS = {
    "food": ("买了", "妈妈给了", "爸爸给了", "奶奶给了", "收到", "拿来", "又买了"),
    "stationery": ("买了", "妈妈给了", "收到", "拿来", "捡到", "又买了", "爸爸给了"),
    "toy": ("买了", "收到", "捡到", "拿来", "赢了", "又买了", "奶奶给了"),
}
REMOVE_VERBS = {
    "food": ("吃掉", "用了", "送给", "拿走", "又吃掉"),
    "stationery": ("送给", "用掉", "借给", "弄丢", "拿走", "又用掉"),
    "toy": ("送给", "弄丢", "借给", "拿走", "用掉", "又送给"),
}
ADJECTIVES = ("高", "大", "长", "重", "快", "多")
FOOD_PAIRS = (("苹果", "橘子"), ("桃子", "橘子"), ("苹果", "桃子"),
              ("鸡蛋", "苹果"), ("面包", "鸡蛋"), ("桃子", "苹果"), ("橘子", "面包"))

STATE_QUERIES = (
    "现在有多少{measure}{obj}？", "现在{obj}有多少{measure}？",
    "现在一共有多少{measure}{obj}？", "数一数，现在有几{measure}？",
    "那现在还剩多少{measure}？", "你现在有多少{measure}？",
    "现在{obj}有几{measure}？", "总共还有多少{measure}？",
)
STATE_QUERY_ACKS = (
    "现在有{count}{measure}{obj}。", "你现在有{count}{measure}。",
    "一共{count}{measure}{obj}。", "还剩{count}{measure}。",
    "现在{obj}有{count}{measure}。", "数下来是{count}{measure}。",
    "总共{count}{measure}{obj}。", "现在一共{count}{measure}。",
)
STATE_UPDATE_ACKS = (
    "好的，现在有{count}{measure}{obj}。", "记下了，你现在有{count}{measure}。",
    "明白，{obj}变成{count}{measure}了。", "好，现在一共{count}{measure}{obj}。",
    "知道了，还剩{count}{measure}。", "收到，{obj}现在{count}{measure}。",
    "嗯，现在有{count}{measure}{obj}了。", "我记住了，你现在有{count}{measure}{obj}。",
)
PAIR_ACKS = (
    "好的，你有{self_count}{measure}{obj}，{other}有{other_count}{measure}。",
    "记下了，你{self_count}{measure}，{other}{other_count}{measure}。",
    "明白，现在你有{self_count}{measure}，{other}有{other_count}{measure}。",
    "好，你{self_count}{measure}，{other}{other_count}{measure}。",
)


def _pick(rng, seq):
    return seq[rng.randrange(len(seq))]


def _seg_hash(messages):
    raw = json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _turn_count(rng, minimum=4):
    weights = {4: 20, 5: 20, 6: 25, 7: 18, 8: 17}
    choices = [t for t in weights if t >= minimum]
    total = sum(weights[t] for t in choices)
    x = rng.randrange(total)
    for t in choices:
        x -= weights[t]
        if x < 0:
            return t
    return choices[-1]


def _assemble(turns, checks, meta):
    messages = []
    for user, assistant in turns:
        messages.append({"role": "user", "content": user})
        messages.append({"role": "assistant", "content": assistant})
    for check in checks:
        check["turn"] = 2 * check.pop("turn_index") + 1
    return {"messages": messages, "checks": checks, "meta": meta}


# ---------------------------------------------------------------------------
# state tracking


def gen_state(srng, vrng, names):
    female, male = names
    obj, measure, kind = _pick(srng, OBJECTS)
    two = srng.random() < 0.28
    n_turns = _turn_count(srng, 6 if two else 4)
    # plan: intro, then updates/queries; last is a query, at least two queries.
    # no two consecutive queries: a query must follow a state change
    plan = []
    for _ in range(n_turns - 1):
        if len(plan) == n_turns - 2:
            plan.append("query")
            break
        if plan and plan[-1] == "query":
            plan.append("update")
        else:
            plan.append(srng.choice(("update", "query")))
    if "query" not in plan[:-1]:
        plan[0] = "query"
        if len(plan) > 1:
            plan[1] = "update"
    if plan[-1] != "query":
        plan[-1] = "query"
    # start with an update so the first query already requires tracking a delta
    plan[0] = "update"
    # choose the update verbs/templates now, so paired variants share structure
    verbs = []
    for action in plan:
        if action == "update":
            add = srng.random() < 0.6
            pool = ADD_VERBS[kind] if add else REMOVE_VERBS[kind]
            verbs.append((add, _pick(srng, pool)))
        else:
            verbs.append((None, None))
    q_templates = [_pick(srng, STATE_QUERIES) for _ in plan]
    ack_templates = [_pick(srng, STATE_UPDATE_ACKS) for _ in plan]
    # A query must not be answerable by copying the previous acknowledgement:
    # the update immediately before a query is acknowledged without restating
    # the running total, so the model has to apply the user's delta itself.
    restate = []
    for idx, action in enumerate(plan):
        if action == "update":
            nxt = plan[idx + 1] if idx + 1 < len(plan) else "query"
            silent = nxt == "query" or srng.random() < 0.2
            restate.append(not silent)
        else:
            restate.append(False)
    other = _pick(srng, female + male) if two else None

    self_count = vrng.randint(3, 40)
    other_count = vrng.randint(1, 20) if two else None
    turns = []
    checks = []
    if two:
        turns.append((f"我在攒{obj}，现在有{self_count}{measure}。{other}也有{other_count}{measure}。",
                      f"好的，你有{self_count}{measure}{obj}，{other}有{other_count}{measure}。"))
        # The user just stated these counts; restating them is not a scored check.
        transferred = False
    else:
        turns.append((f"我在攒{obj}，现在有{self_count}{measure}。",
                      f"好的，我记住了，你现在有{self_count}{measure}{obj}。"))
        transferred = True

    for i, action in enumerate(plan, start=1):
        add, verb = verbs[i - 1]
        show = restate[i - 1]
        if action == "update":
            if two and not transferred and srng.random() < 0.55:
                delta = vrng.randint(1, min(6, max(1, self_count - 1)))
                self_count -= delta
                other_count += delta
                if show:
                    turns.append((f"我给了{other}{delta}{measure}。",
                                  f"好的，你有{self_count}{measure}{obj}，{other}有{other_count}{measure}。"))
                    checks.append({"turn_index": i, "kind": "state_update", "answer_type": "number",
                                   "expected": self_count, "state_key": f"我:{obj}"})
                    checks.append({"turn_index": i, "kind": "state_update", "answer_type": "number",
                                   "expected": other_count, "state_key": f"{other}:{obj}"})
                else:
                    turns.append((f"我给了{other}{delta}{measure}。", "好的，我记下了。"))
                transferred = True
                continue
            target_other = two and srng.random() < 0.35
            if target_other:
                delta = vrng.randint(1, 12)
                other_count += delta
                if show:
                    turns.append((f"{other}又买了{delta}{measure}。",
                                  f"好的，{other}现在有{other_count}{measure}{obj}。"))
                    checks.append({"turn_index": i, "kind": "state_update", "answer_type": "number",
                                   "expected": other_count, "state_key": f"{other}:{obj}"})
                else:
                    turns.append((f"{other}又买了{delta}{measure}。", "好的，我记下了。"))
            elif add:
                delta = vrng.randint(1, 12)
                self_count += delta
                if show:
                    turns.append((f"{verb}{delta}{measure}。",
                                  ack_templates[i - 1].format(count=self_count, measure=measure, obj=obj)))
                    checks.append({"turn_index": i, "kind": "state_update", "answer_type": "number",
                                   "expected": self_count, "state_key": obj})
                else:
                    turns.append((f"{verb}{delta}{measure}。", "好的，我记下了。"))
            else:
                delta = vrng.randint(1, min(8, max(1, self_count - 1)))
                self_count -= delta
                if show:
                    turns.append((f"{verb}{delta}{measure}。",
                                  ack_templates[i - 1].format(count=self_count, measure=measure, obj=obj)))
                    checks.append({"turn_index": i, "kind": "state_update", "answer_type": "number",
                                   "expected": self_count, "state_key": obj})
                else:
                    turns.append((f"{verb}{delta}{measure}。", "好的，我记下了。"))
        else:
            ask_other = two and srng.random() < 0.4
            if ask_other:
                q = _pick(srng, (f"{other}现在有多少{measure}{obj}？", f"{other}有几{measure}？",
                                 f"数一数，{other}现在有多少{measure}？"))
                turns.append((q, _pick(srng, STATE_QUERY_ACKS).format(
                    count=other_count, measure=measure, obj=obj)))
                checks.append({"turn_index": i, "kind": "state_query", "answer_type": "number",
                               "expected": other_count, "state_key": f"{other}:{obj}"})
            else:
                turns.append((q_templates[i - 1].format(measure=measure, obj=obj),
                              _pick(srng, STATE_QUERY_ACKS).format(
                                  count=self_count, measure=measure, obj=obj)))
                checks.append({"turn_index": i, "kind": "state_query", "answer_type": "number",
                               "expected": self_count, "state_key": obj})
    meta = {"category": "state", "object": obj, "measure": measure, "two_trackers": two,
            "turns": n_turns}
    return _assemble(turns, checks, meta)


# ---------------------------------------------------------------------------
# anaphora


def _anaphora_facts(srng, vrng, female, male):
    """Return (subtype, intro, queries, unit) for one anaphora subtype.

    Each query is (text, answer_type, expected, anaphora_entity, candidates).
    """
    subtype = _pick(srng, ("more", "less", "age", "height", "possession", "together"))
    if subtype == "possession":
        obj, measure, unit = "书", "本", "本"
    elif subtype == "height":
        obj, measure, unit = None, None, None
    elif subtype == "age":
        obj, measure, unit = None, None, "岁"
    else:
        obj, measure, _ = _pick(srng, OBJECTS)
        unit = measure
    if subtype in ("more", "less", "age", "possession"):
        a = _pick(srng, male)
        b = _pick(srng, female)
        n = vrng.randint(3, 30)
        d = vrng.randint(1, 9)
        if subtype == "more":
            bval = n + d
            intro = f"{a}有{n}{measure}{obj}，{b}比他多{d}{measure}。"
            queries = [
                (f"她现在有几{measure}{obj}？", "number", bval, b, [n, bval]),
                (f"她一共有多少{measure}{obj}？", "number", bval, b, [n, bval]),
                (f"数一数，她有几{measure}{obj}？", "number", bval, b, [n, bval]),
                (f"她手里现在有几{measure}{obj}？", "number", bval, b, [n, bval]),
                (f"她的{obj}比{a}多几{measure}？", "number", d, b, [n, bval, d]),
                (f"她比{a}多多少{measure}{obj}？", "number", d, b, [n, bval, d]),
                (f"那她一共几{measure}{obj}？", "number", bval, b, [n, bval]),
                (f"她现在有多少{measure}{obj}呢？", "number", bval, b, [n, bval]),
                (f"她比{a}多吗？", "label", "是", b, ["是", "否"]),
                (f"她的{obj}比{a}少吗？", "label", "否", b, ["是", "否"]),
            ]
        elif subtype == "less":
            bval = n - d
            intro = f"{a}有{n}{measure}{obj}，{b}比她少{d}{measure}。"
            queries = [
                (f"他现在有几{measure}{obj}？", "number", bval, b, [n, bval]),
                (f"他一共有多少{measure}{obj}？", "number", bval, b, [n, bval]),
                (f"数一数，他有几{measure}{obj}？", "number", bval, b, [n, bval]),
                (f"他手里现在有几{measure}{obj}？", "number", bval, b, [n, bval]),
                (f"他的{obj}比{a}少几{measure}？", "number", d, b, [n, bval, d]),
                (f"他比{a}少多少{measure}{obj}？", "number", d, b, [n, bval, d]),
                (f"那他一共几{measure}{obj}？", "number", bval, b, [n, bval]),
                (f"他现在有多少{measure}{obj}呢？", "number", bval, b, [n, bval]),
                (f"他比{a}少吗？", "label", "是", b, ["是", "否"]),
                (f"他的{obj}比{a}多吗？", "label", "否", b, ["是", "否"]),
            ]
        elif subtype == "age":
            bval = n + d
            intro = f"{a}今年{n}岁，{b}比他大{d}岁。"
            queries = [
                ("她今年几岁？", "number", bval, b, [n, bval]),
                ("她现在多大？", "number", bval, b, [n, bval]),
                (f"她比{a}大几岁？", "number", d, b, [n, bval, d]),
                ("数一数，她今年多少岁？", "number", bval, b, [n, bval]),
                ("她的年龄是多少？", "number", bval, b, [n, bval]),
                (f"她比{a}大多少？", "number", d, b, [n, bval, d]),
                ("那她几岁呢？", "number", bval, b, [n, bval]),
                ("她今年多少岁？", "number", bval, b, [n, bval]),
                (f"她比{a}大吗？", "label", "是", b, ["是", "否"]),
                (f"她比{a}小吗？", "label", "否", b, ["是", "否"]),
            ]
        else:  # possession
            m = vrng.randint(2, max(2, n - 1))
            k = vrng.randint(1, m)
            intro = f"{b}有{n}本书，{a}有{m}本。{b}把{k}本送给{a}。"
            queries = [
                (f"他现在有几本书？", "number", m + k, a, [n, m, m + k]),
                (f"他现在有多少本书？", "number", m + k, a, [n, m, m + k]),
                (f"他一共有几本书？", "number", m + k, a, [n, m, m + k]),
                (f"数一数，他现在有几本书？", "number", m + k, a, [n, m, m + k]),
                (f"她还剩几本书？", "number", n - k, b, [n, m, n - k]),
                (f"她现在有多少本书？", "number", n - k, b, [n, m, n - k]),
                (f"她送出去几本书？", "number", k, b, [n, m, k]),
                (f"她手里现在有几本书？", "number", n - k, b, [n, m, n - k]),
            ]
    elif subtype == "height":
        # only C is female, so 她 binds to C without competition from B
        a = _pick(srng, male)
        b = _pick(srng, male)
        while b == a:
            b = _pick(srng, male)
        c = _pick(srng, female)
        intro = f"{a}比{b}高，{b}比{c}高。"
        queries = [
            (f"她比{a}矮吗？", "label", "是", c, ["是", "否", "无法确定"]),
            (f"她比{b}高吗？", "label", "否", c, ["是", "否", "无法确定"]),
            (f"她和{a}谁高？", "name", a, c, [a, b, c]),
            (f"她和{b}谁高？", "name", b, c, [a, b, c]),
            (f"数一数，她比{a}矮吗？", "label", "是", c, ["是", "否", "无法确定"]),
            (f"她是不是比{b}高？", "label", "否", c, ["是", "否", "无法确定"]),
            (f"她和{a}相比谁更高？", "name", a, c, [a, b, c]),
            (f"她和{b}相比谁更高？", "name", b, c, [a, b, c]),
        ]
    else:  # together
        a = _pick(srng, female)
        b = _pick(srng, male)
        n = vrng.randint(3, 30)
        d = vrng.randint(1, 9)
        total = 2 * n + d
        intro = f"{a}有{n}{measure}{obj}，{b}比她多{d}{measure}。"
        queries = [
            (f"他们一共有多少个{obj}？", "number", total, "他们", [n, n + d, total]),
            (f"他们两个人一共有多少{obj}？", "number", total, "他们", [n, n + d, total]),
            (f"数一数，他们一共有几个{obj}？", "number", total, "他们", [n, n + d, total]),
            (f"他们加起来一共几个{obj}？", "number", total, "他们", [n, n + d, total]),
            (f"他们俩一共有多少{obj}？", "number", total, "他们", [n, n + d, total]),
            (f"他们合起来有几个{obj}？", "number", total, "他们", [n, n + d, total]),
            (f"他们总共多少个{obj}？", "number", total, "他们", [n, n + d, total]),
            (f"他们一共多少{obj}呢？", "number", total, "他们", [n, n + d, total]),
            (f"{a}有多少{measure}{obj}？", "number", n, None, [n, n + d, total]),
            (f"{b}有多少{measure}{obj}？", "number", n + d, None, [n, n + d, total]),
            (f"{b}比{a}多吗？", "label", "是", None, ["是", "否"]),
            (f"{a}比{b}多吗？", "label", "否", None, ["是", "否"]),
        ]
    return subtype, intro, queries, unit


def gen_anaphora(srng, vrng, names):
    female, male = names
    subtype, intro, queries, unit = _anaphora_facts(srng, vrng, female, male)
    n_turns = _turn_count(srng, 4)
    # Keep one query per distinct expected answer so repeated paraphrases cannot
    # be answered by copying the previous turn.
    ordered = sorted(queries, key=lambda q: srng.random())
    unique = []
    seen = set()
    for q in ordered:
        key = (q[1], q[2])
        if key not in seen:
            seen.add(key)
            unique.append(q)
    n_queries = min(n_turns - 1, len(unique))
    if n_queries < 1:
        n_queries = 1
    n_facts = n_turns - 1 - n_queries
    plan = ["fact"] + ["fact"] * n_facts + ["query"] * n_queries
    # shuffle the middle but keep the intro first and a query last
    middle = plan[1:-1]
    srng.shuffle(middle)
    plan = [plan[0]] + middle + [plan[-1]]
    turns = []
    checks = []
    q_index = 0
    fact_index = 0
    for i, kind in enumerate(plan):
        if kind == "fact" and i == 0:
            turns.append((intro, "好的，我记住了。"))
        elif kind == "fact":
            if subtype == "height":
                texts = ("后来他们又比了一遍，结果和刚才一样。",
                         "这些身高信息我都记下来了。")
            else:
                texts = ("后来他们又数了一遍，数出来的结果和刚才一样。",
                         "我把这些数字又核对了一遍。", "这些信息我都记下来了。")
            turns.append((texts[fact_index % len(texts)], "好的，我记下了。"))
            fact_index += 1
        else:
            text, answer_type, expected, entity, candidates = unique[q_index % len(unique)]
            q_index += 1
            turns.append((text, _anaphora_answer(answer_type, expected, unit)))
            checks.append({"turn_index": i, "kind": "anaphora", "answer_type": answer_type,
                           "expected": expected, "anaphora_entity": entity,
                           "candidates": candidates, "subtype": subtype})
    meta = {"category": "anaphora", "subtype": subtype, "turns": len(turns)}
    return _assemble(turns, checks, meta)


def _anaphora_answer(answer_type, expected, unit):
    if answer_type == "number":
        return f"有{expected}{unit}。"
    if answer_type == "name":
        return f"是{expected}更高。"
    if expected == "是":
        return "是的。"
    if expected == "否":
        return "不是。"
    return "无法确定。"


# ---------------------------------------------------------------------------
# ellipsis


def _ellipsis_recipe(srng, vrng, names):
    recipe = srng.randrange(10)
    female, male = names
    if recipe == 0:
        obj, measure = "糖果", "颗"
        n = vrng.randint(10, 99); a = vrng.randint(2, min(20, n - 2)); b = vrng.randint(1, min(10, n - a - 1))
        base = [("盒子里有{n}颗糖果。", "好的，盒子里有{n}颗糖果。"),
                ("我吃了{a}颗。", "吃了{a}颗糖果，还剩{x1}颗。"),
                ("又吃了{b}颗。", "又吃了{b}颗糖果，现在还剩{x2}颗。")]
        values = {"n": n, "a": a, "b": b, "x1": n - a, "x2": n - a - b}
        queries = [(f"现在还剩几颗？", "number", n - a - b),
                   (f"还剩多少？", "number", n - a - b),
                   (f"数一数还剩几颗糖果？", "number", n - a - b)]
        updates = [0, 1, 2]
    elif recipe == 1:
        obj, measure = "铅笔", "支"
        n = vrng.randint(5, 99); a = vrng.randint(2, 20); b = vrng.randint(1, 15)
        base = [("桌上有{n}支铅笔。", "好的，桌上有{n}支铅笔。"),
                ("又拿来{a}支。", "又拿来{a}支铅笔，现在有{x1}支。"),
                ("又拿来{b}支。", "再拿来{b}支铅笔，现在一共{x2}支。")]
        values = {"n": n, "a": a, "b": b, "x1": n + a, "x2": n + a + b}
        queries = [("现在一共几支？", "number", n + a + b),
                   ("现在有多少支？", "number", n + a + b),
                   ("数一数一共有几支铅笔？", "number", n + a + b)]
        updates = [0, 1, 2]
    elif recipe == 2:
        obj, measure = "页", "页"
        n = vrng.randint(30, 200); a = vrng.randint(5, min(40, n - 10)); b = vrng.randint(3, min(20, n - a - 3))
        base = [("这本书有{n}页，我读了{a}页。", "好的，这本书有{n}页，你读了{a}页。"),
                ("又读了{b}页。", "又读了{b}页，现在读了{x1}页。"),
                ("又读了3页。", "再读3页，现在读了{x2}页。")]
        values = {"n": n, "a": a, "b": b, "x1": a + b, "x2": a + b + 3}
        queries = [("还剩多少页没读？", "number", n - a - b - 3),
                   ("还剩几页？", "number", n - a - b - 3),
                   ("还有多少页没读？", "number", n - a - b - 3)]
        updates = [0, 1, 2]
    elif recipe == 3:
        obj, measure = "苹果", "斤"
        a = vrng.randint(2, 20); b = vrng.randint(1, 15); p = vrng.randint(2, 15)
        base = [("妈妈买了{a}斤苹果，每斤{p}元。", "好的，买了{a}斤，每斤{p}元。"),
                ("又买了{b}斤。", "又买了{b}斤苹果，现在一共{x1}斤。"),
                ("又买了2斤。", "再买2斤，现在一共{x2}斤。")]
        values = {"a": a, "b": b, "p": p, "x1": a + b, "x2": a + b + 2}
        queries = [("一共花了多少钱？", "number", (a + b + 2) * p),
                   ("一共买了多少斤？", "number", a + b + 2),
                   ("总共花了多少元？", "number", (a + b + 2) * p)]
        updates = [0, 1, 2]
    elif recipe == 4:
        obj, measure = "贴纸", "张"
        n = vrng.randint(8, 99); a = vrng.randint(2, min(20, n - 1)); b = vrng.randint(1, min(15, n + a - 1))
        base = [("我有{n}张贴纸。", "好的，你有{n}张贴纸。"),
                ("又买了{a}张。", "又买了{a}张贴纸，现在有{x1}张。"),
                (f"送给{b}张。", "送出去{b}张贴纸，还剩{x2}张。")]
        values = {"n": n, "a": a, "b": b, "x1": n + a, "x2": n + a - b}
        queries = [("还剩几张？", "number", n + a - b),
                   ("现在有多少张？", "number", n + a - b),
                   ("数一数还剩几张？", "number", n + a - b)]
        updates = [0, 1, 2]
    elif recipe == 5:
        obj, measure = "玻璃球", "颗"
        n = vrng.randint(15, 99); a = vrng.randint(2, min(20, n - 2)); b = vrng.randint(1, min(10, n - a - 1))
        base = [("罐子里有{n}颗玻璃球。", "好的，罐子里有{n}颗玻璃球。"),
                ("倒出{a}颗。", "倒出{a}颗玻璃球，还剩{x1}颗。"),
                ("又倒出{b}颗。", "又倒出{b}颗，现在还剩{x2}颗。")]
        values = {"n": n, "a": a, "b": b, "x1": n - a, "x2": n - a - b}
        queries = [("还剩几颗？", "number", n - a - b),
                   ("罐子里现在有多少颗？", "number", n - a - b),
                   ("还剩多少？", "number", n - a - b)]
        updates = [0, 1, 2]
    elif recipe == 6:
        obj, measure = "鸡蛋", "个"
        n = vrng.randint(10, 99); a = vrng.randint(2, min(20, n - 2)); b = vrng.randint(1, min(10, n - a - 1))
        base = [("篮子里有{n}个鸡蛋。", "好的，篮子里有{n}个鸡蛋。"),
                ("用了{a}个。", "用了{a}个鸡蛋，还剩{x1}个。"),
                ("又用了{b}个。", "又用了{b}个，现在还剩{x2}个。")]
        values = {"n": n, "a": a, "b": b, "x1": n - a, "x2": n - a - b}
        queries = [("还剩几个？", "number", n - a - b),
                   ("现在还有多少个？", "number", n - a - b),
                   ("还剩多少？", "number", n - a - b)]
        updates = [0, 1, 2]
    elif recipe == 7:
        obj, measure = "书", "本"
        n = vrng.randint(20, 99); a = vrng.randint(3, 30); b = vrng.randint(1, 20)
        base = [("书架上有{n}本书。", "好的，书架上有{n}本书。"),
                ("借走{a}本。", "借走{a}本书，还剩{x1}本。"),
                ("还回来{b}本。", "还回来{b}本，现在有{x2}本。")]
        values = {"n": n, "a": a, "b": b, "x1": n - a, "x2": n - a + b}
        queries = [("现在有多少本？", "number", n - a + b),
                   ("书架上一共有几本？", "number", n - a + b),
                   ("现在还剩多少本？", "number", n - a + b)]
        updates = [0, 1, 2]
    elif recipe == 8:
        obj, measure = "气球", "个"
        n = vrng.randint(8, 99); a = vrng.randint(2, min(20, n - 1)); b = vrng.randint(1, 15)
        base = [("我买了{n}个气球。", "好的，你买了{n}个气球。"),
                ("送给同学{a}个。", "送给同学{a}个气球，还剩{x1}个。"),
                ("又买了{b}个。", "又买了{b}个，现在有{x2}个。")]
        values = {"n": n, "a": a, "b": b, "x1": n - a, "x2": n - a + b}
        queries = [("现在有几个？", "number", n - a + b),
                   ("现在一共有多少个？", "number", n - a + b),
                   ("数一数有几个？", "number", n - a + b)]
        updates = [0, 1, 2]
    else:
        obj, measure = "鱼", "条"
        n = vrng.randint(10, 99); a = vrng.randint(2, 20); b = vrng.randint(1, min(10, n + a - 1))
        base = [("鱼缸里有{n}条鱼。", "好的，鱼缸里有{n}条鱼。"),
                ("又放进去{a}条。", "又放进去{a}条鱼，现在有{x1}条。"),
                ("捞走{b}条。", "捞走{b}条，现在还剩{x2}条。")]
        values = {"n": n, "a": a, "b": b, "x1": n + a, "x2": n + a - b}
        queries = [("现在还剩几条？", "number", n + a - b),
                   ("鱼缸里现在有几条？", "number", n + a - b),
                   ("还剩多少条？", "number", n + a - b)]
        updates = [0, 1, 2]
    flavors = ("remaining", "total", "pages", "shopping", "remaining",
               "remaining", "remaining", "total", "total", "remaining")
    flavor = flavors[recipe]
    initial = values.get("n", values.get("a"))
    mid = values.get("x1", initial)
    current = values.get("x2", mid)
    if flavor == "pages":
        extras = (
            ("原来有多少页？", initial),
            ("一共读了多少页？", current),
            ("中间那一步之后读了多少页？", mid),
            ("现在还剩多少页？", initial - current),
            ("最开始有多少页？", initial),
        )
    elif flavor == "shopping":
        price = values["p"]
        extras = (
            (f"原来买了多少斤{obj}？", initial),
            ("中间那一步之后多少斤？", mid),
            ("现在一共多少斤？", current),
            ("现在花了多少钱？", current * price),
            ("最开始买了多少斤？", initial),
        )
    elif flavor == "total":
        extras = (
            (f"原来有多少{measure}{obj}？", initial),
            ("第一步涉及多少？", values["a"]),
            ("第二步涉及多少？", values["b"]),
            (f"中间那一步之后有多少{measure}？", mid),
            (f"现在有多少{measure}{obj}？", current),
        )
    else:
        extras = (
            (f"原来有多少{measure}{obj}？", initial),
            ("第一步变化了多少？", values["a"]),
            ("第二步变化了多少？", values["b"]),
            (f"中间那一步之后还剩多少{measure}？", mid),
            (f"现在还剩多少{measure}{obj}？", current),
        )
    updates = [1]
    return obj, measure, base, values, queries, updates, extras


def gen_ellipsis(srng, vrng, names):
    obj, measure, base, values, queries, updates, extras = _ellipsis_recipe(srng, vrng, names)
    n_turns = _turn_count(srng, 4)
    turns = []
    checks = []
    for i, (user_t, ack_t) in enumerate(base):
        u = user_t.format(**values)
        # the update immediately before the final query is not restated, so the
        # final answer cannot be copied from the previous acknowledgement
        a = "好的，我记下了。" if i == 2 else ack_t.format(**values)
        turns.append((u, a))
        if i in updates:
            checks.append({"turn_index": i, "kind": "ellipsis_update", "answer_type": "number",
                           "expected": values["x1"], "ellipsis": True, "object": obj})
    q, answer_type, final_exp = queries[srng.randrange(len(queries))]
    # Extra turns must not reveal the final answer itself.
    usable = [e for e in extras if e[1] != final_exp] or list(extras)
    extra_order = list(range(len(usable)))
    srng.shuffle(extra_order)
    for j in range(n_turns - len(base) - 1):
        q_extra, exp = usable[extra_order[j % len(extra_order)]]
        turns.append((q_extra, f"是{exp}。"))
        checks.append({"turn_index": len(turns) - 1, "kind": "ellipsis_query",
                       "answer_type": "number", "expected": exp,
                       "ellipsis": True, "object": obj})
    answer = (f"还剩{final_exp}{measure}。" if "剩" in q else f"现在有{final_exp}{measure}。")
    turns.append((q, answer))
    checks.append({"turn_index": len(turns) - 1, "kind": "ellipsis_query",
                   "answer_type": "number", "expected": final_exp, "ellipsis": True, "object": obj})
    meta = {"category": "ellipsis", "object": obj, "turns": len(turns)}
    return _assemble(turns, checks, meta)


# ---------------------------------------------------------------------------
# correction


def gen_correction(srng, vrng, names):
    female, male = names
    subtype = _pick(srng, ("count", "attribution", "relation", "operation", "object", "quantity"))
    obj, measure, _ = _pick(srng, OBJECTS)
    if subtype == "count":
        old = vrng.randint(5, 99); new = old + vrng.randint(1, 20)
        d = vrng.randint(1, 20)
        turns = [(f"我原来有{old}{measure}{obj}。", f"好的，你原来有{old}{measure}{obj}。"),
                 (f"不对，我记错了，原来有{new}{measure}。", f"好的，改成{new}{measure}。"),
                 (f"我又买了{d}{measure}。", "好的，我记下了。"),
                 (f"现在有多少{measure}{obj}？", f"现在有{new + d}{measure}{obj}。")]
        checks = [{"turn_index": 1, "kind": "correction_ack", "answer_type": "number",
                   "expected": new, "stale": [old]},
                  {"turn_index": 3, "kind": "correction_query", "answer_type": "number",
                   "expected": new + d, "stale": [old + d]}]
    elif subtype == "attribution":
        a = _pick(srng, female); b = _pick(srng, male)
        n = vrng.randint(3, 60); m = vrng.randint(1, 40)
        turns = [(f"我有{n}个{obj}，{b}有{m}个。", f"好的，你有{n}个{obj}，{b}有{m}个。"),
                 (f"不对，{b}才是{n}个，我有{m}个。", f"好的，是{b}有{n}个，你有{m}个。"),
                 (f"我又买了3个{obj}。", "好的，我记下了。"),
                 (f"{b}现在有多少个{obj}？", f"{b}有{n}个{obj}。"),
                 (f"我现在有多少个{obj}？", f"你现在有{m + 3}个{obj}。")]
        checks = [{"turn_index": 1, "kind": "correction_ack", "answer_type": "name",
                   "expected": b, "stale": [a]},
                  {"turn_index": 3, "kind": "correction_query", "answer_type": "number",
                   "expected": n, "stale": [m]},
                  {"turn_index": 4, "kind": "correction_query", "answer_type": "number",
                   "expected": m + 3, "stale": [n + 3]}]
    elif subtype == "relation":
        a = _pick(srng, male); b = _pick(srng, female)
        adj = _pick(srng, ADJECTIVES)
        turns = [(f"{a}比{b}{adj}。", f"好的，{a}比{b}{adj}。"),
                 (f"说反了，是{b}比{a}{adj}。", f"好的，是{b}比{a}{adj}。"),
                 (f"{a}和{b}谁{adj}？", f"是{b}更{adj}。")]
        checks = [{"turn_index": 1, "kind": "correction_ack", "answer_type": "name",
                   "expected": b, "stale": []},
                  {"turn_index": 2, "kind": "correction_query", "answer_type": "name",
                   "expected": b, "stale": [a]}]
    elif subtype == "operation":
        n = vrng.randint(5, 80); d = vrng.randint(1, min(15, n - 1))
        turns = [(f"我先买了{n}{measure}{obj}，又加了{d}{measure}。",
                  f"好的，你先买了{n}{measure}{obj}，又加了{d}{measure}。"),
                 (f"不对，不是又加{d}{measure}，是又减{d}{measure}。", f"好的，那现在是{n - d}{measure}。"),
                 (f"现在有多少{measure}{obj}？", f"现在有{n - d}{measure}{obj}。")]
        checks = [{"turn_index": 1, "kind": "correction_ack", "answer_type": "number",
                   "expected": n - d, "stale": [n + d]},
                  {"turn_index": 2, "kind": "correction_query", "answer_type": "number",
                   "expected": n - d, "stale": [n + d]}]
    elif subtype == "object":
        first, second = _pick(srng, FOOD_PAIRS)
        n = vrng.randint(2, 40); m = vrng.randint(2, 40)
        turns = [(f"我买了{n}个{first}和{m}个{second}。", f"好的，{n}个{first}，{m}个{second}。"),
                 (f"不对，说反了，是{n}个{second}和{m}个{first}。", f"好的，{n}个{second}，{m}个{first}。"),
                 (f"我又买了2个{second}。", "好的，我记下了。"),
                 (f"{second}现在有多少个？", f"{second}有{n + 2}个。"),
                 (f"{first}有多少个？", f"{first}有{m}个。")]
        checks = [{"turn_index": 3, "kind": "correction_query", "answer_type": "number",
                   "expected": n + 2, "stale": [m + 2]},
                  {"turn_index": 4, "kind": "correction_query", "answer_type": "number",
                   "expected": m, "stale": [n]}]
    else:  # quantity
        old = vrng.randint(3, 60); new = old + vrng.randint(1, 20); k = vrng.randint(1, min(10, new - 1))
        turns = [(f"我买了{old}{measure}{obj}。", f"好的，你买了{old}{measure}{obj}。"),
                 (f"不是{old}{measure}，是{new}{measure}。", f"好的，是{new}{measure}。"),
                 (f"我送给同学{k}{measure}。", "好的，我记下了。"),
                 (f"还剩几{measure}？", f"还剩{new - k}{measure}{obj}。")]
        checks = [{"turn_index": 1, "kind": "correction_ack", "answer_type": "number",
                   "expected": new, "stale": [old]},
                  {"turn_index": 3, "kind": "correction_query", "answer_type": "number",
                   "expected": new - k, "stale": [old - k]}]
    # add one neutral turn if the segment is shorter than four turns
    if len(turns) < 4:
        turns.insert(2, ("我记下来了。", "好的。"))
        for c in checks:
            if c["turn_index"] >= 2:
                c["turn_index"] += 1
    # extend to a 4-8 turn segment with explicit post-correction confirmations
    if subtype == "count":
        conf = [
            ("原来正确的数量是多少？", "是{exp}。", "number", new, [old]),
            ("现在正确的数量是多少？", "是{exp}。", "number", new + d, [old + d]),
            ("旧的数量还算吗？", "不算，现在是{exp}。", "number", new + d, [old + d]),
            ("再说一遍现在的数量。", "{exp}。", "number", new + d, [old + d]),
            ("你最后确认的数量是多少？", "{exp}。", "number", new + d, [old + d]),
        ]
    elif subtype == "operation":
        conf = [
            ("按改正后的说法，现在是多少？", "是{exp}。", "number", n - d, [n + d]),
            ("旧的结果还算吗？", "不算，现在是{exp}。", "number", n - d, [n + d]),
            ("再说一遍现在正确的数量。", "{exp}。", "number", n - d, [n + d]),
            ("你最后确认的数量是多少？", "{exp}。", "number", n - d, [n + d]),
        ]
    elif subtype == "quantity":
        conf = [
            ("原来正确的数量是多少？", "是{exp}。", "number", new, [old]),
            ("现在正确的数量是多少？", "是{exp}。", "number", new - k, [old - k]),
            ("旧的数量还算吗？", "不算，现在是{exp}。", "number", new - k, [old - k]),
            ("再说一遍现在的数量。", "{exp}。", "number", new - k, [old - k]),
            ("你最后确认的数量是多少？", "{exp}。", "number", new - k, [old - k]),
        ]
    elif subtype == "attribution":
        conf = [
            ("正确的分配是什么？", "{b}有{n}个，你有{m}个。", "name", b, [a]),
            ("你现在有多少个？", "是{exp}。", "number", m + 3, [n + 3]),
            (f"{b}现在有多少个？", "是{exp}。", "number", n, [m]),
            ("旧的说法还算吗？", "不算，是{b}有{n}个。", "name", b, [a]),
        ]
    elif subtype == "relation":
        conf = [
            (f"正确的说法是谁更{adj}？", "是{exp}。", "name", b, [a]),
            (f"再说一遍谁更{adj}。", "是{exp}。", "name", b, [a]),
            ("旧的说法还算吗？", f"不算，是{{b}}更{adj}。", "name", b, [a]),
            (f"你最后确认谁更{adj}？", "是{exp}。", "name", b, [a]),
        ]
    else:  # object
        conf = [
            ("原来正确的是哪种？", "是{exp}。", "name", second, [first]),
            (f"{second}现在有多少个？", "是{exp}。", "number", n + 2, [m + 2]),
            (f"{first}有多少个？", "是{exp}。", "number", m, [n]),
            ("旧的说法还算吗？", "不算，是{exp}。", "name", second, [first]),
        ]
    target_turns = max(_turn_count(srng, 4), len(turns))
    conf_order = list(range(len(conf)))
    srng.shuffle(conf_order)
    j = 0
    while len(turns) < target_turns:
        q, tmpl, answer_type, exp, stale = conf[conf_order[j % len(conf_order)]]
        if subtype == "relation":
            answer = tmpl.format(exp=exp, b=b, a=a)
        elif subtype == "attribution":
            answer = tmpl.format(exp=exp, b=b, a=a, n=n, m=m)
        else:
            answer = tmpl.format(exp=exp)
        turns.append((q, answer))
        checks.append({"turn_index": len(turns) - 1, "kind": "correction_confirm",
                       "answer_type": answer_type, "expected": exp, "stale": stale})
        j += 1
    meta = {"category": "correction", "subtype": subtype, "turns": len(turns)}
    return _assemble(turns, checks, meta)


# ---------------------------------------------------------------------------
# cross-turn transitive reasoning


def _reach(edges, start):
    seen = set()
    stack = [start]
    while stack:
        x = stack.pop()
        for y in edges.get(x, ()):
            if y not in seen:
                seen.add(y)
                stack.append(y)
    return seen


def gen_transitive(srng, vrng, names):
    female, male = names
    adj = _pick(srng, ADJECTIVES)
    n_ent = srng.randint(3, 5)
    all_names = female + male
    ents = srng.sample(all_names, n_ent)
    subtype = _pick(srng, ("chain", "reverse", "insufficient", "corrected", "direct"))
    # struct_rng fixes the edge set and query pairs; value_rng fixes ranks.
    pairs = [(ents[i], ents[i + 1]) for i in range(n_ent - 1)]
    extra = []
    for i in range(n_ent):
        for j in range(i + 2, n_ent):
            if srng.random() < 0.25:
                extra.append((ents[i], ents[j]))
    fact_pairs = pairs + extra
    if subtype == "insufficient" and n_ent >= 4:
        fact_pairs = [(ents[0], ents[1]), (ents[2], ents[3])]
    ranks = list(range(n_ent))
    vrng.shuffle(ranks)
    rank = dict(zip(ents, ranks))
    oriented = []
    for x, y in fact_pairs:
        oriented.append((x, y) if rank[x] > rank[y] else (y, x))

    n_turns = _turn_count(srng, 4)
    if subtype == "corrected":
        # wrong fact + correction + (n_facts-1) true facts, then at least two queries
        n_facts = min(len(oriented), max(1, n_turns - 3))
    else:
        n_facts = min(len(oriented), max(2, n_turns - 2))
    fact_list = oriented[:n_facts]
    edges = {}
    for x, y in fact_list:
        edges.setdefault(x, set()).add(y)

    # Choose queries per label so 是/否/无法确定 stay balanced across a segment.
    if subtype == "corrected":
        n_queries = n_turns - n_facts - 1
    else:
        n_queries = n_turns - n_facts
    candidates = []
    by_label = {"是": [], "否": [], "无法确定": []}
    for x in ents:
        for y in ents:
            if x == y:
                continue
            if y in _reach(edges, x):
                item = (x, y, "是", x)
            elif x in _reach(edges, y):
                item = (x, y, "否", y)
            else:
                item = (x, y, "无法确定", None)
            candidates.append(item)
            by_label[item[2]].append(item)
    preferred = {"reverse": ("否", "是", "无法确定"),
                 "insufficient": ("无法确定", "是", "否"),
                 "direct": ("是", "否", "无法确定")}.get(
                     subtype, ("是", "否", "无法确定"))
    selected = []
    for label in preferred:
        if len(selected) < min(n_queries, 3) and by_label[label]:
            selected.append(by_label[label].pop(0))
    while len(selected) < n_queries:
        added = False
        for label in ("是", "否", "无法确定"):
            if len(selected) >= n_queries:
                break
            if by_label[label]:
                selected.append(by_label[label].pop(0))
                added = True
        if not added:
            if candidates:
                selected.append(candidates[len(selected) % len(candidates)])
            else:
                break
    query_items = selected
    turns = []
    checks = []
    if subtype == "corrected":
        # state one fact backwards, correct it, then state the rest; queries come last
        x, y = fact_list[0]
        turns.append((f"{y}比{x}{adj}。", f"好的，{y}比{x}{adj}。"))
        turns.append((f"不对，说反了，是{x}比{y}{adj}。", f"好的，是{x}比{y}{adj}。"))
        for fx, fy in fact_list[1:]:
            turns.append((f"{fx}比{fy}{adj}。", f"好的，{fx}比{fy}{adj}。"))
    else:
        for fx, fy in fact_list:
            turns.append((f"{fx}比{fy}{adj}。", f"好的，{fx}比{fy}{adj}。"))
    # pad with neutral turns if the corrected prefix is shorter than the plan
    while len(turns) < n_turns - n_queries:
        turns.append(("我记住了。", "好的。"))
    q_i = 0
    while len(turns) < n_turns and query_items:
        x, y, label, winner = query_items[q_i % len(query_items)]
        q_i += 1
        ask_name = srng.random() < 0.5 and winner is not None
        if ask_name:
            text = _pick(srng, (f"{x}和{y}谁{adj}？", f"{x}和{y}相比谁更{adj}？",
                                f"数一数，{x}和{y}谁{adj}？", f"你觉得{x}和{y}谁{adj}？"))
            turns.append((text, f"答案：{winner}。"))
            checks.append({"turn_index": len(turns) - 1, "kind": "transitive_query",
                           "answer_type": "name", "expected": winner,
                           "candidates": [x, y], "label": label, "subtype": subtype})
        else:
            text = _pick(srng, (f"{x}比{y}{adj}吗？", f"{x}是不是比{y}{adj}？",
                                f"数一数，{x}比{y}{adj}吗？", f"按前面说的，{x}比{y}{adj}吗？"))
            turns.append((text, f"答案：{label}。"))
            checks.append({"turn_index": len(turns) - 1, "kind": "transitive_query",
                           "answer_type": "label", "expected": label,
                           "candidates": [x, y], "subtype": subtype})
    meta = {"category": "transitive", "subtype": subtype, "adjective": adj,
            "entities": n_ent, "turns": len(turns)}
    return _assemble(turns, checks, meta)


# ---------------------------------------------------------------------------


def generate_segment(category, struct_seed, value_seed, pool):
    """Generate one segment for a category and name pool."""
    female, male = POOLS[pool]
    srng = random.Random(f"{struct_seed}:struct")
    vrng = random.Random(f"{value_seed}:values")
    names = (female, male)
    if category == "state":
        seg = gen_state(srng, vrng, names)
    elif category == "anaphora":
        seg = gen_anaphora(srng, vrng, names)
    elif category == "ellipsis":
        seg = gen_ellipsis(srng, vrng, names)
    elif category == "correction":
        seg = gen_correction(srng, vrng, names)
    elif category == "transitive":
        seg = gen_transitive(srng, vrng, names)
    else:
        raise ValueError(category)
    return seg


def check_pools():
    all_pairs = []
    for pool, (f, m) in POOLS.items():
        names = list(f) + list(m)
        assert len(names) == len(set(names)), f"duplicate name in {pool}"
        for i, a in enumerate(names):
            for b in names:
                if a != b:
                    assert a not in b, f"substring within {pool}: {a} in {b}"
        all_pairs.append((pool, set(names)))
    for i, (p1, s1) in enumerate(all_pairs):
        for p2, s2 in all_pairs[i + 1:]:
            assert not (s1 & s2), f"pool overlap {p1}/{p2}: {s1 & s2}"
            for a in s1:
                for b in s2:
                    assert a not in b and b not in a, f"cross-pool substring {a}/{b}"


def vocab_chars(vocab_path):
    return set(open(vocab_path, encoding="utf-8").read())


def segment_ok(seg, max_chars=512):
    msgs = seg["messages"]
    if not (4 <= len(msgs) // 2 <= 8):
        return False, "turn_count"
    for i, m in enumerate(msgs):
        if m["role"] != ("user" if i % 2 == 0 else "assistant"):
            return False, "alternation"
        if not m["content"]:
            return False, "empty"
    # labels (2 chars per message), newlines (1 per message), persona prefix ~45,
    # BOS/EOS.  The trainer's max-seq is 512, including the prefix.
    total = sum(len(m["content"]) for m in msgs) + 3 * len(msgs) + 47
    if total > max_chars:
        return False, "too_long"
    if not seg["checks"]:
        return False, "no_checks"
    return True, ""


def checks_consistent(seg):
    """Independent sanity check on check expectations (not a re-simulation)."""
    for c in seg["checks"]:
        if c["answer_type"] == "number" and not isinstance(c["expected"], int):
            return False, "number_expected"
        if c["answer_type"] == "label" and c["expected"] not in ("是", "否", "无法确定"):
            return False, "label_expected"
        if c["answer_type"] == "name" and not isinstance(c["expected"], str):
            return False, "name_expected"
        if c["turn"] % 2 != 1 or c["turn"] >= len(seg["messages"]):
            return False, "check_turn"
    return True, ""
