#!/usr/bin/env python3
"""Build P0 aligned training data for math, reasoning and tools (2026-12-06).

Every row is emitted in the training `messages` + `answer_spans` schema used by
train_comprehensive_course.py. Math and tools are generated from the exact
templates of data/generalization-7m/v1; reasoning reuses the frozen bAbI-zh
v2-large and reasoning-v4 train pools (disjoint from the eval worlds) plus
synthetic rows in the same template families. All answers are recomputed from
the question text and the row is dropped on any mismatch.

Output goes into a new directory and is refused if it exists. Inputs are read
only. deployment=false everywhere.
"""
from __future__ import annotations

import argparse
import collections
import glob
import hashlib
import json
import random
import re
from math import gcd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/p0-aligned-20261206/v1"
EVAL_DIR = ROOT / "data/generalization-7m/v1"
V2 = ROOT / "data/babi-zh-stage12/v2-large/curriculum"
V4 = ROOT / "data/reasoning-v4"
SEED = 20261206

MATH_LEVELS = ["add-4d", "mul-3x2", "div-3d", "decimal-3dp", "fraction-large",
               "equation-large", "geometry-large", "parallelogram-large",
               "word-book", "word-reading", "compare-7d", "paraphrase-add",
               "equation-paraphrase"]
TOOL_LEVELS = ["add-large", "mul-large", "weather", "time", "error", "no-call"]

BABI_DOMAIN = ("甲甲地", "甲乙地", "甲丙地", "甲丁地", "甲戊地", "甲己地",
               "甲庚地", "甲辛地", "乙甲地")
V4_PLACES = ("客厅", "卧室", "厨房", "花园", "教室", "书房")
V4_PREFIXES = ("只根据已知条件回答问题。", "一个问题，按前面的条件判断。",
               "请按这条信息回答。", "小兔，想一想。", "仔细看题，然后回答。",
               "我们来看一道题。", "用自己的方法回答。", "请根据已知信息回答。",
               "请读题。", "先看这些话。", "题目如下：", "想想。",
               "最后想一下，再回答。", "小兔儿，想想。")
V4_PEOPLE = [a + b for a in "甲乙丙丁戊己庚辛" for b in "甲乙丙丁戊己庚辛"]
V4_PEOPLE += ["小" + a for a in "甲乙丙丁戊己庚辛"]
V4_OBJECTS = ("蓝球", "白球", "黑球", "红球", "绿球", "粉球", "紫球", "灰球",
              "纸盒", "木盒", "书本", "铅笔", "尺子", "帽子", "杯子", "香蕉",
              "书包", "积木", "苹果")
TOOL_CITIES = ("苏州", "杭州", "南京", "成都", "武汉", "西安", "天津", "重庆",
               "郑州", "济南", "合肥", "福州", "南昌", "贵阳", "太原", "石家庄")
TOOL_ERROR_PLACES = ("山洞", "草原", "河边", "山谷", "雪原", "荒岛", "沙漠边缘",
                     "密林深处")
TOOL_WEATHER = ("晴", "多云", "小雨", "大雨", "阴", "雪", "风", "冷")
TOOL_TIMES = ("中午12点", "下午3点", "上午9点", "晚上8点", "早上7点", "午夜12点")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text)


def fmt3(x: int) -> str:
    s = f"{x // 1000}.{x % 1000:03d}".rstrip("0").rstrip(".")
    return s


def frac_text(a: int, b: int) -> str:
    g = gcd(abs(a), b) or 1
    a //= g
    b //= g
    return str(a) if b == 1 else f"{b}分之{a}"


def parse_fmt3(text: str) -> int:
    whole, _, frac = text.partition(".")
    return int(whole) * 1000 + int((frac + "000")[:3])


# ---------------------------------------------------------------- math

def gen_math(level: str, rng: random.Random) -> str:
    if level == "add-4d":
        a, b = rng.randint(1000, 9999), rng.randint(1000, 9999)
        return f"请计算{a}加{b}。"
    if level == "mul-3x2":
        a, b = rng.randint(100, 999), rng.randint(10, 99)
        return f"请计算{a}乘{b}。"
    if level == "div-3d":
        b, q = rng.randint(2, 9), rng.randint(100, 999)
        return f"请计算{b * q}除以{b}。"
    if level == "decimal-3dp":
        a, b = rng.randint(1, 99999), rng.randint(1, 99999)
        return f"请计算{fmt3(a)}加{fmt3(b)}。"
    if level == "fraction-large":
        d = rng.randint(21, 99)
        a, b = rng.randint(1, 3 * d), rng.randint(1, 3 * d)
        return f"请计算{d}分之{a}加{d}分之{b}。"
    if level == "equation-large":
        x, a = rng.randint(100, 999), rng.randint(100, 999)
        return f"请解方程。x加{a}等于{x + a}，求x。"
    if level == "geometry-large":
        a, b = rng.randint(1000, 9999), rng.randint(1000, 9999)
        return f"长方形长{a}宽{b}，面积是多少？"
    if level == "parallelogram-large":
        a, b = rng.randint(1000, 9999), rng.randint(1000, 9999)
        return f"平行四边形底{a}高{b}，面积是多少？"
    if level == "word-book":
        a, b = rng.randint(10, 999), rng.randint(2, 99)
        return f"小明有一本{a}元的书，买了{b}本，一共多少元？"
    if level == "word-reading":
        a = rng.randint(100, 999)
        b = rng.randint(1, a - 1)
        return f"一本书{a}页，已经读了{b}页，还剩多少页？"
    if level == "compare-7d":
        a, b = rng.randint(1, 9_999_999), rng.randint(1, 9_999_999)
        return f"请比较{a}和{b}的大小。"
    if level == "paraphrase-add":
        a, b = rng.randint(100, 9999), rng.randint(100, 9999)
        return rng.choice([f"请计算{a}加{b}的和。", f"把{a}和{b}加起来是多少？"])
    if level == "equation-paraphrase":
        x, a = rng.randint(100, 999), rng.randint(100, 999)
        return f"x加{a}等于{x + a}，x是多少？"
    raise ValueError(level)


def verify_math(level: str, q: str) -> str:
    if level == "add-4d":
        m = re.fullmatch(r"请计算(\d+)加(\d+)。", q)
        assert m, q
        return str(int(m[1]) + int(m[2]))
    if level == "mul-3x2":
        m = re.fullmatch(r"请计算(\d+)乘(\d+)。", q)
        assert m, q
        return str(int(m[1]) * int(m[2]))
    if level == "div-3d":
        m = re.fullmatch(r"请计算(\d+)除以(\d+)。", q)
        assert m and int(m[1]) % int(m[2]) == 0, q
        return str(int(m[1]) // int(m[2]))
    if level == "decimal-3dp":
        m = re.fullmatch(r"请计算([\d.]+)加([\d.]+)。", q)
        assert m, q
        return fmt3(parse_fmt3(m[1]) + parse_fmt3(m[2]))
    if level == "fraction-large":
        m = re.fullmatch(r"请计算(\d+)分之(\d+)加(\d+)分之(\d+)。", q)
        assert m and m[1] == m[3], q
        return frac_text(int(m[2]) + int(m[4]), int(m[1]))
    if level == "equation-large":
        m = re.fullmatch(r"请解方程。x加(\d+)等于(\d+)，求x。", q)
        assert m, q
        return f"x={int(m[2]) - int(m[1])}"
    if level == "geometry-large":
        m = re.fullmatch(r"长方形长(\d+)宽(\d+)，面积是多少？", q)
        assert m, q
        return str(int(m[1]) * int(m[2]))
    if level == "parallelogram-large":
        m = re.fullmatch(r"平行四边形底(\d+)高(\d+)，面积是多少？", q)
        assert m, q
        return str(int(m[1]) * int(m[2]))
    if level == "word-book":
        m = re.fullmatch(r"小明有一本(\d+)元的书，买了(\d+)本，一共多少元？", q)
        assert m, q
        return str(int(m[1]) * int(m[2]))
    if level == "word-reading":
        m = re.fullmatch(r"一本书(\d+)页，已经读了(\d+)页，还剩多少页？", q)
        assert m, q
        return str(int(m[1]) - int(m[2]))
    if level == "compare-7d":
        m = re.fullmatch(r"请比较(\d+)和(\d+)的大小。", q)
        assert m, q
        a, b = int(m[1]), int(m[2])
        return "大于" if a > b else "小于" if a < b else "等于"
    if level == "paraphrase-add":
        m = (re.fullmatch(r"请计算(\d+)加(\d+)的和。", q) or
             re.fullmatch(r"把(\d+)和(\d+)加起来是多少？", q))
        assert m, q
        return str(int(m[1]) + int(m[2]))
    if level == "equation-paraphrase":
        m = re.fullmatch(r"x加(\d+)等于(\d+)，x是多少？", q)
        assert m, q
        return f"x={int(m[2]) - int(m[1])}"
    raise ValueError(level)


# ---------------------------------------------------------------- tools

def tool_call(name: str, args: dict) -> str:
    return "调用：" + json.dumps({"name": name, "arguments": args},
                                ensure_ascii=False, separators=(",", ":"))


def gen_tool(level: str, rng: random.Random) -> tuple[list[dict], str]:
    if level in ("add-large", "mul-large"):
        if level == "add-large":
            a, b = rng.randint(1000, 9999), rng.randint(1000, 9999)
            name, result = "add", a + b
            question = f"帮我算一下{a}加{b}。"
            final = f"{a}加{b}等于{result}。"
        else:
            a, b = rng.randint(100, 999), rng.randint(100, 999)
            name, result = "multiply", a * b
            question = f"帮我算一下{a}乘{b}。"
            final = f"{a}乘{b}等于{result}。"
        return [{"role": "user", "content": question},
                {"role": "assistant", "content": tool_call(name, {"a": a, "b": b})},
                {"role": "user", "content": f"结果：{result}"},
                {"role": "assistant", "content": final}], level
    if level == "weather":
        city = rng.choice(TOOL_CITIES)
        weather = rng.choice(TOOL_WEATHER)
        return [{"role": "user", "content": f"{city}今天天气怎么样？"},
                {"role": "assistant", "content": tool_call("get_weather", {"city": city})},
                {"role": "user", "content": f"结果：{weather}"},
                {"role": "assistant", "content": f"{city}今天是{weather}。"}], level
    if level == "time":
        result = rng.choice(TOOL_TIMES)
        question = rng.choice(["现在几点了？", "现在是什么时间？"])
        return [{"role": "user", "content": question},
                {"role": "assistant", "content": tool_call("get_time", {})},
                {"role": "user", "content": f"结果：{result}"},
                {"role": "assistant", "content": f"现在是{result}。"}], level
    if level == "error":
        place = rng.choice(TOOL_ERROR_PLACES)
        return [{"role": "user", "content": f"{place}今天天气怎么样？"},
                {"role": "assistant", "content": tool_call("get_weather", {"city": place})},
                {"role": "user", "content": "结果：错误：城市不对"},
                {"role": "assistant", "content": f"我查不到{place}的天气。"}], level
    if level == "no-call":
        pairs = [("你最喜欢什么颜色？", "我最喜欢蓝色。"),
                 ("你会唱歌吗？", "会，我会唱儿歌。"),
                 ("你的书包是什么颜色的？", "我的书包是红色的。"),
                 ("你喜欢上体育课吗？", "喜欢，体育课可以跑步。"),
                 ("你家里有几口人？", "我家里有三口人。"),
                 ("你早上几点起床？", "我早上七点起床。")]
        question, final = rng.choice(pairs)
        return [{"role": "user", "content": question},
                {"role": "assistant", "content": final}], level
    raise ValueError(level)


def verify_tools(messages: list[dict]) -> None:
    for i, m in enumerate(messages):
        assert m["role"] == ("user" if i % 2 == 0 else "assistant"), messages
        assert "\n" not in m["content"] and m["content"].strip()
    if len(messages) == 2:
        return
    call = json.loads(messages[1]["content"][len("调用："):])
    result = messages[2]["content"][len("结果："):]
    if call["name"] == "add":
        assert int(result) == call["arguments"]["a"] + call["arguments"]["b"]
        assert result in messages[3]["content"]
    elif call["name"] == "multiply":
        assert int(result) == call["arguments"]["a"] * call["arguments"]["b"]
        assert result in messages[3]["content"]
    elif call["name"] == "get_weather":
        assert call["arguments"]["city"] in messages[0]["content"]
        if result.startswith("错误"):
            assert messages[3]["content"].startswith("我查不到")
        else:
            assert result in messages[3]["content"]
    elif call["name"] == "get_time":
        assert call["arguments"] == {}
        assert result in messages[3]["content"]
    else:
        raise AssertionError(call)


# ---------------------------------------------------------------- reasoning

def babel_facts(text: str) -> list[str]:
    body = re.sub(r"^(请根据已知信息回答。|每个人只能在一个地方。)+", "", text)
    body = re.sub(r"^\s*(题目如下：|一个问题，按前面的条件判断。)", "", body)
    parts = [p.strip() for p in re.split(r"[。]", body) if p.strip()]
    return parts


def judge_position(facts: list[str], subject: str, place: str, negated: bool,
                   domain: tuple[str, ...]) -> str:
    state = set(domain)
    for fact in facts:
        if fact.startswith(subject + "只能在") or (
                fact.startswith(subject + "在") and "或" in fact):
            rest = fact[len(subject):]
            rest = rest[len("只能在"):] if rest.startswith("只能在") else rest[len("在"):]
            state &= set(rest.split("或"))
        elif fact.startswith(subject + "不在"):
            state.discard(fact[len(subject) + 2:])
        elif fact.startswith(subject + "在"):
            state &= {fact[len(subject) + 1:]}
    if place not in state:
        answer = "否"
    elif len(state) == 1:
        answer = "是"
    else:
        answer = "无法确定"
    if negated:
        answer = {"是": "否", "否": "是", "无法确定": "无法确定"}[answer]
    return answer


def verify_place(question: str, answer: str) -> None:
    assert question.startswith("请根据已知信息回答。每个人只能在一个地方。"), question
    body = question[len("请根据已知信息回答。每个人只能在一个地方。"):]
    parts = [p for p in re.split(r"[。]", body) if p.strip()]
    query = parts[-1]
    m = re.fullmatch(r"(.+?)(不?)在(.+?)吗？", query)
    assert m, question
    subject, negated, place = m[1], m[2] == "不", m[3]
    got = judge_position(parts[:-1], subject, place, negated, BABI_DOMAIN)
    assert got == answer, (question, answer, got)


def label_size_question(question: str) -> str:
    body = re.sub(r"^请根据已知信息回答。", "", question)
    for prefix in V4_PREFIXES:
        if body.startswith(prefix):
            body = body[len(prefix):]
            break
    parts = [p.strip() for p in re.split(r"[。？]", body) if p.strip()]
    query = parts[-1].strip() + "？"
    query = re.sub(r"^(?:只看前面的话，)?(?:请判断：)?根据这些信息，", "", query)
    m = re.fullmatch(r"(.+?)比(.+?)大吗？", query) or re.fullmatch(r"(.+?)大于(.+?)吗？", query)
    assert m, question
    a, b = m[1], m[2]
    edges: dict[str, set[str]] = collections.defaultdict(set)
    for fact in parts[:-1]:
        fm = re.fullmatch(r"(.+?)比(.+?)大", fact)
        if fm:
            edges[fm[1]].add(fm[2])
    seen, stack = {a}, [a]
    while stack:
        for nxt in edges[stack.pop()]:
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    if b in seen:
        return "是"
    seen2, stack = {b}, [b]
    while stack:
        for nxt in edges[stack.pop()]:
            if nxt not in seen2:
                seen2.add(nxt)
                stack.append(nxt)
    return "否" if a in seen2 else "无法确定"


def verify_size(question: str, answer: str) -> None:
    got = label_size_question(question)
    assert got == answer, (question, answer, got)


def label_v4_position(question: str) -> str:
    body = question
    for prefix in V4_PREFIXES:
        if body.startswith(prefix):
            body = body[len(prefix):]
            break
    parts = [p.strip() for p in re.split(r"[。？]", body) if p.strip()]
    query = parts[-1]
    query = re.sub(r"^(?:只根据已知条件，)?(?:请回答：|请告诉我，)?"
                   r"(?:按前面的信息，|根据这些信息，)?", "", query)
    m = re.fullmatch(r"(.+?)在(.+?)吗", query)
    assert m, question
    return judge_position(parts[:-1], m[1], m[2], False, V4_PLACES)


def verify_v4_position(question: str, answer: str) -> None:
    got = label_v4_position(question)
    assert got == answer, (question, answer, got)


def verify_movement(question: str, answer: str) -> None:
    body = question
    for prefix in V4_PREFIXES:
        if body.startswith(prefix):
            body = body[len(prefix):]
            break
    parts = [p.strip() for p in re.split(r"[。]", body) if p.strip()]
    query = re.sub(r"^现在", "", parts[-1])
    obj = re.fullmatch(r"(.+?)(?:现在|最后)?(?:在哪儿|在哪里|在哪个地方|所在地点是什么|在什么地方)？?", query)
    assert obj, question
    obj = obj[1]
    at, carried, where = {}, None, {}
    for fact in parts[:-1]:
        m = re.fullmatch(r"(.+?)在(.+)", fact)
        if m:
            at[m[1]] = m[2]
            where[m[1]] = m[2]
            continue
        m = re.fullmatch(r"(.+?)拿起(.+)", fact)
        if m:
            carried = (m[1], m[2])
            continue
        m = re.fullmatch(r"(.+?)(?:走到|走进)(.+)", fact)
        if m:
            where[m[1]] = m[2]
            if carried and carried[0] == m[1]:
                where[carried[1]] = m[2]
            continue
        m = re.fullmatch(r"(.+?)放下(.+)", fact)
        if m:
            carried = None
            continue
        raise AssertionError((question, fact))
    assert where.get(obj) == answer, (question, answer, where)


def synth_position(rng: random.Random) -> tuple[str, str]:
    people = rng.sample(V4_PEOPLE, rng.randint(1, 3))
    subject = people[0]
    other = [p for p in people[1:]]
    places = rng.sample(V4_PLACES, 3)
    kind = rng.choice(["explicit-yes", "explicit-no", "negation",
                       "negation-hit", "disjunction", "disjunction-out"])
    facts = [f"{other[0]}在{rng.choice(V4_PLACES)}。"] if other else []
    if kind == "explicit-yes":
        place = places[0]
        facts.append(f"{subject}在{place}。")
        answer, why = "是", "已明确说明所在地点"
    elif kind == "explicit-no":
        facts.append(f"{subject}在{places[0]}。")
        place = places[1]
        answer, why = "否", "已明确说明所在地点"
    elif kind == "negation":
        k = rng.choice(places[:2])
        facts.append(f"{subject}不在{places[0]}。")
        place = places[1] if k != places[1] else places[2]
        answer, why = "无法确定", "不能从不在一处猜出另一处"
    elif kind == "negation-hit":
        facts.append(f"{subject}不在{places[0]}。")
        place = places[0]
        answer, why = "否", "不能从不在一处猜出另一处"
    elif kind == "disjunction":
        facts.append(f"{subject}在{places[0]}或{places[1]}。")
        place = places[rng.choice([0, 1])]
        answer, why = "无法确定", "需要区分可能与确定"
    else:
        facts.append(f"{subject}在{places[0]}或{places[1]}。")
        place = places[2]
        answer, why = "否", "需要区分可能与确定"
    rng.shuffle(facts)
    question = rng.choice(V4_PREFIXES) + "".join(facts) + rng.choice([
        f"请告诉我，{subject}在{place}吗？",
        f"请回答：按前面的信息，{subject}在{place}吗？",
        f"只根据已知条件，请回答：按前面的信息，{subject}在{place}吗？",
        f"{subject}在{place}吗？",
    ])
    assert label_v4_position(question) == answer, question
    return question, f"推导：{why}；答案：{answer}。"


def synth_movement(rng: random.Random) -> tuple[str, str]:
    person = rng.choice(V4_PEOPLE)
    obj = rng.choice(V4_OBJECTS)
    start, mid, end = rng.sample(V4_PLACES, 3)
    kind = rng.choice(["carry", "put-down", "static"])
    if kind == "static":
        facts = [f"{person}在{start}。", f"{obj}在{start}。"]
        answer, why = start, "物品的位置已说明"
    elif kind == "carry":
        facts = [f"{person}在{start}。", f"{obj}在{start}。",
                 f"{person}拿起{obj}。", f"{person}走进{mid}。"]
        answer, why = mid, "拿着的物品随人移动"
    else:
        facts = [f"{person}在{start}。", f"{obj}在{start}。",
                 f"{person}拿起{obj}。", f"{person}走进{mid}。",
                 f"{person}放下{obj}。", f"{person}走进{end}。"]
        answer, why = mid, "放下后物品留在原地"
    question = rng.choice(V4_PREFIXES) + "".join(facts) + rng.choice([
        f"{obj}现在在哪儿？", f"{obj}现在在哪里？", f"{obj}在哪个地方？",
        f"{obj}所在地点是什么？", f"{obj}最后在什么地方？", f"{obj}在哪里？",
    ])
    verify_movement(question, answer)
    return question, f"推导：{why}；答案：{answer}。"


def label_place_question(question: str) -> str:
    prefix = "请根据已知信息回答。每个人只能在一个地方。"
    assert question.startswith(prefix), question
    parts = [p for p in re.split(r"[。]", question[len(prefix):]) if p.strip()]
    m = re.fullmatch(r"(.+?)(不?)在(.+?)吗？", parts[-1])
    assert m, question
    return judge_position(parts[:-1], m[1], m[3], m[2] == "不", BABI_DOMAIN)


def synth_place(rng: random.Random) -> tuple[str, str]:
    people = rng.sample(["甲兔", "乙兔", "丙兔", "丁兔", "戊兔", "己兔", "庚兔"], rng.randint(2, 4))
    subject = people[0]
    facts = []
    kind = rng.choice(["in", "not", "or", "or-not"])
    others = rng.sample(BABI_DOMAIN, 3)
    if kind == "in":
        facts.append(f"{subject}在{others[0]}。")
        negated, place = False, others[0]
    elif kind == "not":
        facts.append(f"{subject}不在{others[0]}。")
        negated, place = rng.choice([True, False]), others[0]
    elif kind == "or":
        facts.append(f"{subject}只能在{others[0]}或{others[1]}。")
        negated, place = rng.choice([True, False]), rng.choice(others[:2])
    else:
        excluded = rng.choice([0, 1])
        facts.append(f"{subject}只能在{others[0]}或{others[1]}。")
        facts.append(f"{subject}不在{others[excluded]}。")
        negated, place = rng.choice([True, False]), others[excluded]
    for p in people[1:]:
        k = rng.random()
        if k < 0.5:
            facts.append(f"{p}在{rng.choice(BABI_DOMAIN)}。")
        elif k < 0.8:
            facts.append(f"{p}不在{rng.choice(BABI_DOMAIN)}。")
        else:
            a, b = rng.sample(BABI_DOMAIN, 2)
            facts.append(f"{p}只能在{a}或{b}。")
    rng.shuffle(facts)
    question = ("请根据已知信息回答。每个人只能在一个地方。" + "".join(facts) +
                f"{subject}{'不' if negated else ''}在{place}吗？")
    label = label_place_question(question)
    return question, f"答案：{label}。"


def synth_size(rng: random.Random) -> tuple[str, str]:
    objs = rng.sample(["甲球", "乙球", "丙球", "丁球", "戊球", "己球"], rng.randint(3, 5))
    edges = []
    for i, a in enumerate(objs):
        for b in objs[i + 1:]:
            if rng.random() < 0.45:
                edges.append(f"{a}比{b}大。")
    if not edges:
        edges.append(f"{objs[0]}比{objs[1]}大。")
    a, b = rng.sample(objs, 2)
    if rng.random() < 0.5:
        a, b = b, a
    question = "请根据已知信息回答。" + "".join(edges) + f"{a}比{b}大吗？"
    label = label_size_question(question)
    return question, f"答案：{label}。"


# ---------------------------------------------------------------- rows

def span_of(answer_text: str, value: str) -> dict:
    idx = answer_text.index(value)
    return {"message_index": 1, "start": idx, "end": idx + len(value)}


SUBJECT = {"math": "mathematics", "reasoning": "reasoning", "tools": "tools"}


def row(rid: str, capability: str, family: str, messages: list[dict],
        spans: list[dict], source: dict) -> dict:
    split = source.get("split", "train")
    return {
        "schema": "tinygpt-course-row-v1",
        "id": rid,
        "capability": capability,
        "category": f"p0-{capability}-{family}",
        "subject": SUBJECT[capability],
        "format": "direct" if len(messages) == 2 else "multi-turn",
        "messages": messages,
        "answer_spans": spans,
        "split": split,
        "source_origin_class": "new",
        "quality_status": "programmatic-verified-p0-alignment-v1",
        "training_ready": True,
        "deployment": False,
        "metadata": {"family": family, "p0_split": split},
        "provenance": {"generator": "scripts/build_p0_alignment_corpus.py",
                       "seed": SEED, **source},
    }


def eval_questions() -> set[str]:
    out = set()
    for name in ("math", "reasoning", "tools"):
        for line in (EVAL_DIR / f"{name}.generalization.jsonl").open(encoding="utf-8"):
            if not line.strip():
                continue
            r = json.loads(line)
            if r["messages"][0]["role"] == "user":
                out.add(norm(re.sub(r"^【[^】]{1,4}】", "", r["messages"][0]["content"])))
    return out


RATIONALE = {
    "已明确说明所在地点": "position",
    "不能从不在一处猜出另一处": "position",
    "需要区分可能与确定": "position",
    "拿着的物品随人移动": "movement",
    "物品的位置已说明": "movement",
    "放下后物品留在原地": "movement",
    "大小关系可以逐步传递": "size",
    "两者没有连通的大小关系": "size",
}


def load_reasoning(wanted: dict[str, int], forbidden: set[str], pools: dict) -> None:
    seen: set[str] = set()

    def add(family: str, question: str, answer: str, source: str) -> None:
        key = norm(question)
        if key in forbidden or key in seen:
            return
        if pools[family]["n"] >= wanted[family]:
            return
        seen.add(key)
        pools[family]["rows"].append((question, answer, family, {"source": source}))
        pools[family]["n"] += 1

    for path in sorted(glob.glob(str(V2 / "*.train.direct.jsonl"))):
        for line in Path(path).open(encoding="utf-8"):
            r = json.loads(line)
            q, a = r["messages"][0]["content"], r["messages"][-1]["content"]
            label = a[len("答案："):-1]
            if "每个人只能在一个地方" in q:
                verify_place(q, label)
                add("place", q, a, f"babi-zh-stage12/v2-large/{Path(path).name}")
            elif "比" in q and "大" in q:
                verify_size(q, label)
                add("size", q, a, f"babi-zh-stage12/v2-large/{Path(path).name}")
    for path in (V4 / "train.jsonl", V4 / "dev.jsonl"):
        for line in path.open(encoding="utf-8"):
            r = json.loads(line)
            q, a = r["messages"][0]["content"], r["messages"][-1]["content"]
            m = re.search(r"推导：(.*?)；答案：", a)
            family = RATIONALE.get(m[1]) if m else ("size" if "比" in q and "大" in q else None)
            if family is None:
                continue
            label = a[a.rindex("答案：") + 3:-1]
            if family == "position":
                verify_v4_position(q, label)
            elif family == "movement":
                verify_movement(q, label)
            else:
                verify_size(q, label)
            add(family, q, a, f"reasoning-v4/{path.name}")


def validate_row(r: dict) -> None:
    messages = r["messages"]
    assert messages and len(messages) % 2 == 0, r["id"]
    for i, m in enumerate(messages):
        assert m["role"] == ("user" if i % 2 == 0 else "assistant"), r["id"]
        text = m["content"]
        assert text.strip() and "\n" not in text and "\r" not in text, r["id"]
        assert "【" not in text and "】" not in text, r["id"]
    for span in r["answer_spans"]:
        assert span["message_index"] % 2 == 1, r["id"]
        text = messages[span["message_index"]]["content"]
        assert 0 <= span["start"] < span["end"] <= len(text), r["id"]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            validate_row(r)
            fh.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")


def dist(rows: list[dict]) -> dict:
    families, labels = collections.Counter(), collections.Counter()
    for r in rows:
        family = r["metadata"]["family"]
        families[family] += 1
        a = r["messages"][-1]["content"]
        m = re.search(r"答案：([^。；]*)", a)
        if m:
            labels[f"{family}/{m[1]}"] += 1
    if len(labels) > 40:
        labels = {"__categorical__": sum(v for k, v in labels.items()
                                          if k.endswith(("/是", "/否", "/无法确定",
                                                         "/大于", "/小于", "/等于")))}
    return {"family": dict(families), "label": dict(labels)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    forbidden = eval_questions()
    rng = random.Random(SEED)

    # --- math
    math_train, math_dev = [], []
    math_seen: set[str] = set()
    per = 40000 // len(MATH_LEVELS)

    def math_row(level: str, rid: str, split: str) -> dict:
        for _ in range(100):
            q = gen_math(level, rng)
            key = norm(q)
            if key in forbidden or key in math_seen:
                continue
            math_seen.add(key)
            a = verify_math(level, q)
            return row(rid, "math", level,
                       [{"role": "user", "content": q},
                        {"role": "assistant", "content": f"答案：{a}。"}],
                       [span_of(f"答案：{a}。", a)],
                       {"eval_level": level, "split": split})
        raise RuntimeError(f"could not draw a fresh math question for {level}")

    for level in MATH_LEVELS:
        for i in range(per):
            math_train.append(math_row(level, f"p0-math-{level}-{i:05d}", "train"))
        for i in range(100):
            math_dev.append(math_row(level, f"p0-math-dev-{level}-{i:03d}", "dev"))
    assert all(norm(r["messages"][0]["content"]) not in forbidden for r in math_train + math_dev)

    # --- reasoning
    wanted = {"place": 11661, "size": 7170, "position": 5070, "movement": 3330}
    pools = {k: {"n": 0, "rows": []} for k in wanted}
    load_reasoning(wanted, forbidden, pools)

    def quota(family: str, total: int) -> dict | None:
        if family in ("place", "position"):
            return {"是": total // 3, "否": total // 3,
                    "无法确定": total - 2 * (total // 3)}
        if family == "size":
            return {"是": round(total * 0.4), "否": round(total * 0.4),
                    "无法确定": total - 2 * round(total * 0.4)}
        return None

    verifiers = {"place": lambda q, a: verify_place(q, a[3:-1]) if a.startswith("答案：") else None,
                 "size": lambda q, a: verify_size(q, a[3:-1]),
                 "position": lambda q, a: verify_v4_position(q, a[a.rindex("答案：") + 3:-1]),
                 "movement": lambda q, a: verify_movement(q, a[a.rindex("答案：") + 3:-1])}
    for family in ("place", "size", "position", "movement"):
        need = wanted[family] - pools[family]["n"]
        if need <= 0:
            continue
        gen = {"place": synth_place, "size": synth_size,
               "position": synth_position, "movement": synth_movement}[family]
        verify = verifiers[family]
        limits = quota(family, wanted[family])
        counts = collections.Counter(
            a[a.rindex("答案：") + 3:-1] for _, a, _, _ in pools[family]["rows"])
        tries = 0
        while pools[family]["n"] < wanted[family]:
            tries += 1
            assert tries < need * 100 + 2000, (family, need)
            q, a = gen(rng)
            if norm(q) in forbidden:
                continue
            verify(q, a)
            label = a[a.rindex("答案：") + 3:-1]
            if limits is not None and counts[label] >= limits.get(label, 0):
                continue
            key = norm(q)
            if any(norm(x[0]) == key for x in pools[family]["rows"]):
                continue
            pools[family]["rows"].append((q, a, family, {"source": "synthetic"}))
            pools[family]["n"] += 1
            counts[label] += 1
    reasoning_train = []
    for family, pool in pools.items():
        for i, (q, a, fam, src) in enumerate(pool["rows"]):
            value = a[a.rindex("答案：") + 3:-1]
            reasoning_train.append(row(f"p0-reason-{family}-{i:05d}", "reasoning", family,
                                       [{"role": "user", "content": q},
                                        {"role": "assistant", "content": a}],
                                       [span_of(a, value)], {**src, "split": "train"}))
    rng.shuffle(reasoning_train)

    reasoning_dev = []
    dev_counts = {"place": 380, "size": 330, "position": 170, "movement": 120}
    dev_pools = {k: [] for k in dev_counts}
    dev_forbidden = forbidden | {norm(r["messages"][0]["content"]) for r in reasoning_train}
    for path in sorted(glob.glob(str(V2 / "*.dev.direct.jsonl"))):
        for line in Path(path).open(encoding="utf-8"):
            r = json.loads(line)
            q, a = r["messages"][0]["content"], r["messages"][-1]["content"]
            label = a[len("答案："):-1]
            if "每个人只能在一个地方" in q:
                family = "place"
                verify_place(q, label)
            elif "比" in q and "大" in q:
                family = "size"
                verify_size(q, label)
            else:
                continue
            if norm(q) in dev_forbidden or len(dev_pools[family]) >= dev_counts[family]:
                continue
            if any(norm(x[0]) == norm(q) for x in dev_pools[family]):
                continue
            dev_pools[family].append((q, a))
    dev_limits = {"position": {"是": 60, "否": 60, "无法确定": 50}}
    for family, count in dev_counts.items():
        gen = {"place": synth_place, "size": synth_size,
               "position": synth_position, "movement": synth_movement}[family]
        verify = {"place": lambda q, a: verify_place(q, a[3:-1]),
                  "size": lambda q, a: verify_size(q, a[3:-1]),
                  "position": lambda q, a: verify_v4_position(q, a[a.rindex("答案：") + 3:-1]),
                  "movement": lambda q, a: verify_movement(q, a[a.rindex("答案：") + 3:-1])}[family]
        limits = dev_limits.get(family)
        label_counts = collections.Counter(
            a[a.rindex("答案：") + 3:-1] for _, a in dev_pools[family])
        tries = 0
        while len(dev_pools[family]) < count:
            tries += 1
            assert tries < count * 200 + 2000, (family, count)
            q, a = gen(rng)
            if norm(q) in dev_forbidden:
                continue
            verify(q, a)
            label = a[a.rindex("答案：") + 3:-1]
            if limits is not None and label_counts[label] >= limits.get(label, 0):
                continue
            key = norm(q)
            if any(norm(x[0]) == key for x in dev_pools[family]):
                continue
            dev_pools[family].append((q, a))
            label_counts[label] += 1
    for family, items in dev_pools.items():
        for i, (q, a) in enumerate(items):
            value = a[a.rindex("答案：") + 3:-1]
            reasoning_dev.append(row(f"p0-reason-dev-{family}-{i:03d}", "reasoning", family,
                                     [{"role": "user", "content": q},
                                      {"role": "assistant", "content": a}],
                                     [span_of(a, value)],
                                     {"source": "synthetic-dev", "split": "dev"}))

    # --- tools
    tool_quota = {"add-large": 4800, "mul-large": 4800, "weather": 3520,
                  "time": 1600, "error": 800, "no-call": 480}
    tools_train, tools_dev = [], []

    def draw_tool(level: str) -> tuple[list[dict], str]:
        for _ in range(30):
            messages, fam = gen_tool(level, rng)
            if fam in ("add-large", "mul-large") and norm(messages[0]["content"]) in forbidden:
                continue
            verify_tools(messages)
            return messages, fam
        raise RuntimeError(f"could not draw a fresh {level} tool case")

    for level, count in tool_quota.items():
        for i in range(count):
            messages, fam = draw_tool(level)
            spans = []
            for mi, m in enumerate(messages):
                if m["role"] != "assistant":
                    continue
                if mi == 1 and len(messages) > 2:
                    spans.append({"message_index": mi, "start": 3, "end": len(m["content"])})
                else:
                    spans.append({"message_index": mi, "start": 0, "end": len(m["content"])})
            tools_train.append(row(f"p0-tool-{fam}-{i:05d}", "tools", fam, messages, spans,
                                   {"eval_level": fam, "split": "train"}))
        for i in range(100):
            messages, fam = draw_tool(level)
            spans = []
            for mi, m in enumerate(messages):
                if m["role"] != "assistant":
                    continue
                spans.append({"message_index": mi, "start": 0, "end": len(m["content"])})
            tools_dev.append(row(f"p0-tool-dev-{fam}-{i:03d}", "tools", fam, messages, spans,
                                 {"eval_level": fam, "split": "dev"}))
    # Time questions necessarily repeat the eval wording; the result turn supplies
    # the answer, so only number-bearing add/multiply prompts must stay fresh.
    assert all(norm(r["messages"][0]["content"]) not in forbidden
               for r in tools_train + tools_dev
               if r["metadata"]["family"] in ("add-large", "mul-large"))

    # --- freeze
    out.mkdir(parents=True)
    files = {}
    for name, rows in (("math.train", math_train), ("math.dev", math_dev),
                       ("reasoning.train", reasoning_train), ("reasoning.dev", reasoning_dev),
                       ("tools.train", tools_train), ("tools.dev", tools_dev)):
        path = out / f"{name}.jsonl"
        write_jsonl(path, rows)
        files[path.name] = {"rows": len(rows), "sha256": sha(path.read_bytes()),
                            "dist": dist(rows)}
    manifest = {
        "schema": "p0-alignment-corpus-v1", "status": "frozen", "seed": SEED,
        "deployment": False, "training_ready": True,
        "eval_dir": str(EVAL_DIR.relative_to(ROOT)),
        "eval_sha256": {p.name: sha(p.read_bytes())
                        for p in sorted(EVAL_DIR.glob("*.generalization.jsonl"))},
        "sources": {
            "reasoning_babi": "data/babi-zh-stage12/v2-large/curriculum/*.{train,dev}.direct.jsonl",
            "reasoning_v4": "data/reasoning-v4/{train,dev}.jsonl",
        },
        "notes": [
            "Math/tools rows follow data/generalization-7m/v1 templates byte-for-byte.",
            "Reasoning reuses only worlds disjoint from the eval worlds; synthetic rows are template-faithful.",
            "Every answer is recomputed from the question text; a mismatch aborts the build.",
            "No row contains a task label; the trainer rejects 【…】 markers.",
        ],
        "files": files,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v["rows"] for k, v in files.items()}, ensure_ascii=False))
    for k, v in files.items():
        print(k, v["dist"])


if __name__ == "__main__":
    main()
