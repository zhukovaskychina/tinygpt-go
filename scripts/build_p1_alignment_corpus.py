#!/usr/bin/env python3
"""Build P1 aligned training data for cot, essay and chat (2026-12-06).

Sources are the complements of the retention eval split:
- cot: bAbI-zh v2-large information proof rows + synthetic place proofs.
- essay/chat: the mixed-7m train split (the eval is the disjoint 5% gen split).

Everything is emitted in tinygpt-course-row-v1 (messages + answer_spans) into a
new directory; deployment=false; every row is verified or dropped.
"""
from __future__ import annotations

import collections
import itertools
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_p0_alignment_corpus as p0  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/p1-aligned-20261206/v1"
MIXED = ROOT / "data/mixed-7m/v1"
V2 = ROOT / "data/babi-zh-stage12/v2-large/curriculum"
EVAL = ROOT / "data/generalization-7m/v1"
PERSONA = json.loads((ROOT / "data/persona/rabbit.json").read_text(encoding="utf-8"))
SEED = 20261206
TASK_TAG = re.compile(r"^【[^】]{1,4}】")
COT_SUFFIX = "请写出推导过程。"
SUBJECT = {"cot": "reasoning", "essay": "essay", "chat": "chat"}


def row(rid: str, capability: str, family: str, messages: list[dict],
        spans: list[dict], source: dict) -> dict:
    return {
        "schema": "tinygpt-course-row-v1",
        "id": rid,
        "capability": capability,
        "category": f"p1-{capability}-{family}",
        "subject": SUBJECT[capability],
        "format": family if capability in ("essay", "chat") else "proof",
        "messages": messages,
        "answer_spans": spans,
        "split": source.get("split", "train"),
        "source_origin_class": "new",
        "quality_status": "programmatic-verified-p1-alignment-v1",
        "training_ready": True,
        "deployment": False,
        "metadata": {"family": family, "p1_split": source.get("split", "train")},
        "provenance": {"generator": "scripts/build_p1_alignment_corpus.py",
                       "seed": SEED, **source},
    }


def eval_questions() -> dict[str, set[str]]:
    out = {}
    for ability in ("cot", "essay", "chat"):
        qs = set()
        for line in (EVAL / f"{ability}.generalization.jsonl").open(encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                qs.add(p0.norm(TASK_TAG.sub("", r["messages"][0]["content"])))
        out[ability] = qs
    return out


def eval_pairs(ability: str) -> set[tuple[str, str]]:
    out = set()
    for line in (EVAL / f"{ability}.generalization.jsonl").open(encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            out.add((p0.norm(TASK_TAG.sub("", r["messages"][0]["content"])),
                     p0.norm(r["messages"][-1]["content"])))
    return out


def facts_of(question: str) -> tuple[list[str], str, str, bool]:
    prefix = "请根据已知信息回答。每个人只能在一个地方。"
    assert question.startswith(prefix), question
    parts = [p for p in re.split(r"[。]", question[len(prefix):]) if p.strip()]
    m = re.fullmatch(r"(.+?)(不?)在(.+?)吗？", parts[-1])
    assert m, question
    return parts[:-1], m[1], m[3], m[2] == "不"


def proof_support(question: str, label: str) -> list[str]:
    facts, subject, place, negated = facts_of(question)
    own = [f for f in facts if f.startswith(subject)]
    if label == "无法确定":
        return own
    for size in range(1, len(own) + 1):
        for subset in itertools.combinations(own, size):
            if p0.judge_position(list(subset), subject, place, negated, p0.BABI_DOMAIN) == label:
                return list(subset)
    raise AssertionError((question, label))


def proof_answer(question: str, label: str) -> str:
    support = proof_support(question, label)
    text = "".join(f + "。" for f in support)
    tail = "，已有信息不能确定" if label == "无法确定" else ""
    return f"推导：{text}{tail}；答案：{label}。"


def verify_proof(question: str, answer: str) -> None:
    base = question[:-len(COT_SUFFIX)] if question.endswith(COT_SUFFIX) else question
    label = p0.label_place_question(base)
    m = re.fullmatch(r"推导：(.*?)；答案：(.+)。", answer)
    assert m, (question, answer)
    assert m[2] == label, (question, answer, label)
    text = m[1].replace("，已有信息不能确定", "")
    support = [s for s in text.split("。") if s]
    facts = facts_of(base)[0]
    assert all(s in facts for s in support), (question, answer, support, facts)
    _, subject, place, negated = facts_of(base)
    assert p0.judge_position(support, subject, place, negated, p0.BABI_DOMAIN) == label, \
        (question, answer, support, label)


# ---------------------------------------------------------------- cot

def build_cot(rng: random.Random, forbidden: set[str], target: int) -> list[dict]:
    rows, seen = [], set()

    def add(q: str, a: str, source: str) -> None:
        q = q + COT_SUFFIX
        key = p0.norm(q)
        if key in forbidden or key in seen:
            return
        verify_proof(q, a)
        seen.add(key)
        rows.append(row(f"p1-cot-{len(rows):05d}", "cot", "place",
                        [{"role": "user", "content": q},
                         {"role": "assistant", "content": a}],
                        [p0.span_of(a, a[a.rindex("答案：") + 3:-1])],
                        {"source": source, "split": "train"}))

    for path in (V2 / "information-step1.train.proof.jsonl",
                 V2 / "information-step2.train.proof.jsonl"):
        for line in path.open(encoding="utf-8"):
            r = json.loads(line)
            add(r["messages"][0]["content"], r["messages"][-1]["content"],
                f"babi-zh-stage12/v2-large/{path.name}")
    while len(rows) < target:
        q, a = p0.synth_place(rng)
        add(q, proof_answer(q, a[3:-1]), "synthetic")
    return rows


# ---------------------------------------------------------------- essay/chat

def load_mixed() -> tuple[list[dict], list[dict]]:
    essay, chat = [], []
    for line in (MIXED / "train.jsonl").open(encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        if not r.get("messages"):
            continue
        head = r["messages"][0]["content"]
        if head.startswith("【作文】"):
            essay.append(r)
        elif head.startswith("【对话】"):
            chat.append(r)
    return essay, chat


def strip_tag(messages: list[dict]) -> list[dict]:
    out = [dict(m) for m in messages]
    out[0]["content"] = TASK_TAG.sub("", out[0]["content"], count=1)
    return out


def essay_ok(text: str) -> bool:
    n = len(text.strip())
    return (40 <= n <= 900 and len(re.findall(r"[。！？]", text)) >= 5
            and len(set(text)) >= 80 and "【" not in text and "】" not in text)


def build_essay(mixed: list[dict], forbidden: set[tuple[str, str]], target: int) -> list[dict]:
    rows, seen = [], set()
    for r in mixed:
        msgs = strip_tag(r["messages"])
        key = p0.norm(msgs[0]["content"])
        pair = (key, p0.norm(msgs[-1]["content"]))
        if pair in forbidden or pair in seen:
            continue
        if not essay_ok(msgs[-1]["content"]):
            continue
        if any("【" in m["content"] or "】" in m["content"] or "\ufffd" in m["content"]
               for m in msgs):
            continue
        seen.add(pair)
        rows.append(row(f"p1-essay-{len(rows):05d}", "essay", "title",
                        msgs, [], {"source": "mixed-7m/v1/train.jsonl", "split": "train"}))
        if len(rows) >= target:
            break
    assert len(rows) == target, len(rows)
    return rows


def chat_family(text: str) -> str:
    if any(w in text for w in ("几年级", "年级")):
        return "grade"
    if any(w in text for w in ("城市", "住在哪", "哪里住", "学校在", "哪座城市")):
        return "city"
    if any(w in text for w in ("爸爸", "父亲", "爹", "老爸")):
        return "father"
    if any(w in text for w in ("叫什么", "是谁", "介绍", "称呼", "你是谁")):
        return "name"
    if any(w in text for w in ("积分", "换什么")):
        return "knowledge"
    if any(w in text for w in ("红楼梦", "作者", "三角形", "内角", "直角")):
        return "knowledge"
    if any(w in text for w in ("微积分", "导数", "积分", "线性代数", "矩阵",
                               "特征向量", "微分方程", "相对论", "级数")):
        return "unknown"
    if any(w in text for w in ("加", "减", "乘", "除", "等于", "+", "算")):
        return "math"
    return "other"


CHAT_QUOTA = {"name": 150, "grade": 150, "city": 110, "father": 150,
              "math": 8000, "unknown": 9600, "knowledge": 720, "other": 6120}


def build_chat_pool(chat: list[dict]) -> dict[str, list[tuple[str, str]]]:
    pools = collections.defaultdict(list)
    seen = set()

    def add(user: str, answer: str) -> None:
        key = (p0.norm(user), p0.norm(answer))
        if key in seen:
            return
        seen.add(key)
        pools[chat_family(user)].append((user, answer))

    for r in chat:
        msgs = strip_tag(r["messages"])
        add(msgs[0]["content"], msgs[1]["content"])
        if len(msgs) > 2:
            first = msgs[0]["content"]
            if not re.match(r"^(那|这|它|然后|还有|所以|但是|为什么|呢|再|又)", first):
                add(first, msgs[1]["content"])
    return pools


def synth_chat(family: str, rng: random.Random) -> tuple[str, str]:
    name, city, grade, father = (PERSONA["name"], PERSONA["city"],
                                 PERSONA["grade"], PERSONA["father"])
    lead = rng.choice(["", "小兔，", "告诉我一下，", "我想知道", "能不能告诉我，", "请问"])
    tail = rng.choice(["？", "呀？", "呢？", "，可以说说吗？"])
    if family == "name":
        q = rng.choice(["你叫什么名字", "你自己叫什么", "你是谁", "你能介绍一下自己吗",
                        "你怎么称呼", "你的名字是什么"]) + tail
        a = rng.choice([f"我叫{name}。",
                        f"我叫{name}，在{city}读小学{grade}。",
                        f"我的名字是{name}。"])
    elif family == "grade":
        q = rng.choice(["你读几年级", "你现在是几年级", "你在几年级读书",
                        "你是小学几年级的学生"]) + tail
        a = rng.choice([f"我读{grade}。", f"我读小学{grade}。", f"我现在读{grade}。"])
    elif family == "city":
        q = rng.choice(["你在哪个城市上学", "你上学的城市叫什么", "你在什么地方上小学",
                        "你在哪座城市读书", "你住在哪里"]) + tail
        a = rng.choice([f"我在{city}上小学。", f"我在{city}读书。"])
    elif family == "father":
        q = rng.choice(["你爸爸叫什么名字", "你爹叫什么", "你父亲是谁",
                        "你老爸的名字是什么", "你爸爸是谁"]) + tail
        a = rng.choice([f"我爸爸叫{father}。", f"{father}是我爸爸的名字。"])
    elif family == "math":
        a_, b_ = rng.randint(0, 500), rng.randint(0, 500)
        op = rng.choice(["+", "加", "减", "-"])
        if op in ("+", "加"):
            q = rng.choice([f"帮我算算{a_}+{b_}。", f"{a_}加{b_}等于几？",
                            f"请你计算{a_}+{b_}。", f"{a_}加上{b_}等于几呀？",
                            f"告诉我{a_}+{b_}的结果。"])
            ans = a_ + b_
        else:
            a_, b_ = max(a_, b_), min(a_, b_)
            q = rng.choice([f"{a_}减{b_}等于几？", f"帮我算算{a_}-{b_}。",
                            f"{a_}减去{b_}得几？"])
            ans = a_ - b_
        a = f"等于{ans}。"
    elif family == "unknown":
        topic = rng.choice(["微积分", "导数", "不定积分", "微分方程", "线性代数",
                            "矩阵乘法", "特征向量", "广义相对论", "级数收敛",
                            "概率论", "统计学", "复数", "向量", "三角函数",
                            "对数", "极限", "排列组合"])
        q = lead + rng.choice([f"你学过{topic}吗", f"能讲讲{topic}", f"你会{topic}",
                               f"你知道{topic}是什么意思", f"用{topic}算一道题",
                               f"给我推导{topic}的公式", f"解释一下{topic}"]) + tail
        a = rng.choice(["我还不会用这个算题，得以后再学。",
                        "这个我没学过，不过我想听听它是做什么的。",
                        "这题我还不会算，我们还没学到这里。",
                        "我还不会这个，不能乱猜答案。",
                        "这个我还没学过，能讲简单一点吗？",
                        "这个词我不太懂，它是什么意思呀？",
                        "我还不会自己算，只是听懂了一点点。"])
    elif family == "knowledge":
        kind = rng.choice(["triangle", "angle", "book", "shopping"])
        if kind == "triangle":
            q = lead + rng.choice(["三角形的内角和是多少度", "三角形三个内角之和是多少",
                                   "三角形内角加起来有几度"]) + tail
            a = rng.choice(["三角形的内角和是180度。", "是180度。"])
        elif kind == "angle":
            q = lead + rng.choice(["一个直角是多少度", "直角的度数是多少", "直角有几度"]) + tail
            a = rng.choice(["一个直角是90度。", "90度。"])
        elif kind == "book":
            q = lead + rng.choice(["红楼梦是谁写的", "谁是红楼梦的作者"]) + tail
            a = rng.choice(["《红楼梦》的作者是曹雪芹。", "曹雪芹。"])
        else:
            q = lead + rng.choice(["购物时攒的积分能换什么", "购物得到的积分怎么用"]) + tail
            a = rng.choice(["有些商场的积分可以换礼物。", "有时能用这些积分兑换礼物。"])
    else:
        raise ValueError(family)
    return q, a


def build_chat(pools: dict[str, list[tuple[str, str]]], rng: random.Random,
               forbidden: set[str]) -> list[dict]:
    target = sum(CHAT_QUOTA.values())
    rows, used = [], set()
    counts = collections.Counter()

    def add(user: str, answer: str, family: str, source: str,
            check_quota: bool = True) -> bool:
        key = (p0.norm(user), p0.norm(answer))
        text = user + answer
        if any(ch in text for ch in ("【", "】", "\n", "\r", "\ufffd")):
            return False
        if (len(rows) >= target or p0.norm(user) in forbidden or key in used
                or (check_quota and counts[family] >= CHAT_QUOTA[family])):
            return False
        used.add(key)
        counts[family] += 1
        rows.append(row(f"p1-chat-{len(rows):05d}", "chat", family,
                        [{"role": "user", "content": user},
                         {"role": "assistant", "content": answer}],
                        [{"message_index": 1, "start": 0, "end": len(answer)}],
                        {"source": source, "split": "train"}))
        return True

    order = ["other", "math", "unknown", "knowledge", "name", "grade", "city", "father"]
    for family in order:
        cap = 5000 if family == "math" else CHAT_QUOTA[family]
        for user, answer in pools.get(family, []):
            if len(rows) >= target or counts[family] >= cap:
                break
            add(user, answer, family, "mixed-7m/v1/train.jsonl")
    for family, count in CHAT_QUOTA.items():
        tries = 0
        while counts[family] < count and len(rows) < target:
            tries += 1
            if tries > max(2000, (count - counts[family]) * 50):
                break
            if family == "other":
                q = rng.choice(["你好", "早上好", "下午好", "晚上好", "你好呀",
                                "在吗", "你在干什么", "今天开心吗", "再见", "晚安"])
                a = rng.choice(["你好呀，很高兴见到你。", "我在呢，有什么想聊的吗？",
                                "我今天很开心，谢谢你问我。", "再见，明天见。",
                                "晚安，做个好梦。", "我在看书，也想听你说话。"])
                add(q + rng.choice(["？", "呀？", "。", "！"]), a, family, "synthetic")
                continue
            user, answer = synth_chat(family, rng)
            add(user, answer, family, "synthetic")
    for user, answer in pools.get("other", []):
        if len(rows) >= target:
            break
        add(user, answer, "other", "mixed-7m/v1/train.jsonl", check_quota=False)
    assert len(rows) == target, len(rows)
    return rows

# ---------------------------------------------------------------- main

def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")
    forbidden = eval_questions()
    rng = random.Random(SEED)

    cot_train = build_cot(rng, forbidden["cot"], 12000)
    cot_dev = []
    seen = {p0.norm(r["messages"][0]["content"]) for r in cot_train}
    for line in (V2 / "information-step1.dev.proof.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        q = r["messages"][0]["content"] + COT_SUFFIX
        if p0.norm(q) in forbidden["cot"] or p0.norm(q) in seen:
            continue
        verify_proof(q, r["messages"][-1]["content"])
        seen.add(p0.norm(q))
        cot_dev.append(row(f"p1-cot-dev-{len(cot_dev):04d}", "cot", "place",
                           [{"role": "user", "content": q},
                            {"role": "assistant", "content": r["messages"][-1]["content"]}],
                           [p0.span_of(r["messages"][-1]["content"],
                                       r["messages"][-1]["content"].rsplit("答案：", 1)[1][:-1])],
                           {"source": "babi-zh-stage12/v2-large/information-step1.dev.proof.jsonl",
                            "split": "dev"}))
        if len(cot_dev) >= 600:
            break

    essay_mixed, chat_mixed = load_mixed()
    essay_train = build_essay(essay_mixed, eval_pairs("essay"), 5300)
    chat_pools = build_chat_pool(chat_mixed)
    chat_train = build_chat(chat_pools, rng, forbidden["chat"])

    # dev: mixed dev split, same templates.
    essay_dev, chat_dev = [], []
    for line in (MIXED / "dev.jsonl").open(encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        if not r.get("messages"):
            continue
        head = r["messages"][0]["content"]
        if head.startswith("【作文】") and len(essay_dev) < 300:
            msgs = strip_tag(r["messages"])
            if essay_ok(msgs[-1]["content"]):
                essay_dev.append(row(f"p1-essay-dev-{len(essay_dev):03d}", "essay", "title",
                                     msgs, [], {"source": "mixed-7m/v1/dev.jsonl", "split": "dev"}))
        elif head.startswith("【对话】") and len(chat_dev) < 1000:
            msgs = strip_tag(r["messages"])[:2]
            if p0.norm(msgs[0]["content"]) in forbidden["chat"]:
                continue
            chat_dev.append(row(f"p1-chat-dev-{len(chat_dev):04d}", "chat",
                                chat_family(msgs[0]["content"]), msgs,
                                [{"message_index": 1, "start": 0, "end": len(msgs[1]["content"])}],
                                {"source": "mixed-7m/v1/dev.jsonl", "split": "dev"}))

    files = {}
    for name, rows in (("cot.train", cot_train), ("cot.dev", cot_dev),
                       ("essay.train", essay_train), ("essay.dev", essay_dev),
                       ("chat.train", chat_train), ("chat.dev", chat_dev)):
        path = OUT / f"{name}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        p0.write_jsonl(path, rows)
        files[path.name] = {"rows": len(rows), "sha256": p0.sha(path.read_bytes()),
                            "dist": p0.dist(rows)}
    manifest = {
        "schema": "p1-alignment-corpus-v1", "status": "frozen", "seed": SEED,
        "deployment": False, "training_ready": True,
        "sources": {
            "cot": "bAbi-zh v2-large information proof train/dev + synthetic place proofs",
            "essay": "mixed-7m/v1/train+dev essay split (eval is the disjoint gen split)",
            "chat": "mixed-7m/v1/train+dev chat split + synthetic persona/math/unknown turns",
        },
        "notes": [
            "CoT questions append 请写出推导过程。 and reuse the eval proof rationale style.",
            "Essay prompts are the eval 请以《…》为题写一篇作文。 template; rubric-passing rows only.",
            "Chat is single-turn persona/arithmetic/unknown-topic; eval question overlap is checked.",
            "No task labels; the trainer rejects 【…】 markers.",
        ],
        "files": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps({k: v["rows"] for k, v in files.items()}, ensure_ascii=False))
    for k, v in files.items():
        print(k, v["dist"])


if __name__ == "__main__":
    main()
