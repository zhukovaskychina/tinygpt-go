#!/usr/bin/env python3
"""State-semantics prototype v4, fixing the v3 verifier gaps.

Key changes:
  - the verifier parses the complete user sentence, then checks event type,
    resolved referent and answer type against the parsed intent
  - real correction replays every later received/consumed event
  - a multi-candidate pronoun is resolved by the topic/action, not by "only
    one male name"
  - a few irrelevant-fact rows use an explicit explanation; most stay concise
  - mutation probes include wrong pronominal verb, named-vs-ambiguous, wrong
    labels, role swap, trailing text, non-hypothetical branch, and wrong old
    hypothetical amount
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path

MALE = ["小明", "小刚", "小强", "小军"]
FEMALE = ["小丽", "小红", "小芳", "小美"]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def compare(name_a: str, a: int, name_b: str, b: int) -> str:
    if a > b:
        return f"{name_a}比{name_b}多：{name_a}{a}个，{name_b}{b}个。"
    if b > a:
        return f"{name_b}比{name_a}多：{name_b}{b}个，{name_a}{a}个。"
    return f"{name_a}和{name_b}一样多：都是{a}个。"


class Scene:
    def __init__(self, scene_id: str, kind: str, pair_id: str = "", variant: str = ""):
        self.scene_id = scene_id
        self.kind = kind
        self.pair_id = pair_id
        self.variant = variant
        self.messages = []
        self.targets = []

    def add(self, user: str, assistant: str, event: str, referent: str, answer_type: str,
            known: dict, branch: dict | None = None) -> None:
        self.messages.append({"role": "user", "content": user})
        self.messages.append({"role": "assistant", "content": assistant})
        self.targets.append({
            "turn": len(self.targets) + 1,
            "event_type": event,
            "resolved_referent": referent,
            "answer_type": answer_type,
            "known_state_after": dict(known),
            "branch_state": dict(branch) if branch is not None else None,
        })

    def as_dict(self) -> dict:
        return {"scene_id": self.scene_id, "kind": self.kind,
                "pair_id": self.pair_id, "variant": self.variant,
                "expected_turns": len(self.targets),
                "messages": self.messages, "analysis_targets": self.targets}


def names(rng: random.Random) -> tuple[str, str, str]:
    m, f = MALE[:], FEMALE[:]
    rng.shuffle(m)
    rng.shuffle(f)
    return m[0], m[1], f[0]


def real_update_multi(rng: random.Random, i: int) -> Scene:
    x, _, z = names(rng)
    if i == 0:
        n, m, k1, k2, c, m2 = 12, 5, 3, 2, 0, 8
    else:
        n = rng.randint(14, 22)
        m = rng.randint(2, 4)
        k1 = rng.randint(2, 5)
        k2 = rng.randint(1, 4)
        c = rng.randint(1, 3)
        m2 = m + rng.randint(1, 3)
    balance = n - m + k1 + k2 - c
    corrected = n - m2 + k1 + k2 - c
    s = Scene(f"m-{i:02d}", "real_update_multi")
    known = {}
    known[x] = n - m
    s.add(f"{x}有{n}个苹果，吃了{m}个。", f"{x}还剩{n - m}个苹果。",
          "initial", x, "real", known)
    known[x] = n - m + k1
    s.add(f"后来{x}又收到{k1}个。", f"{x}现在有{n - m + k1}个苹果。",
          "received", x, "real", known)
    known[x] = n - m + k1 + k2
    s.add(f"后来{x}又收到{k2}个。", f"{x}现在有{n - m + k1 + k2}个苹果。",
          "received", x, "real", known)
    if c:
        known[x] = n - m + k1 + k2 - c
        s.add(f"后来{x}又吃了{c}个。", f"{x}现在有{n - m + k1 + k2 - c}个苹果。",
              "consumed", x, "real", known)
    known[x] = corrected
    tail = f"再加上后来收到的{k1 + k2}个" + (f"，再减去后来吃的{c}个" if c else "")
    s.add(f"更正：{x}刚才不是吃了{m}，是吃了{m2}个。",
          f"更正后重算：{n}减{m2}等于{n - m2}，{tail}，{x}现在有{corrected}个。",
          "correction_real", x, "real", known)
    s.add(f"苹果是红色的。{x}现在有多少个苹果？", f"{x}现在有{corrected}个苹果。",
          "irrelevant", x, "real", known)
    w = rng.choice([v for v in FEMALE + MALE if v not in (x, z)])
    known[w] = None
    s.add(f"{w}也有苹果。", "好的，我记下了。", "introduce_unknown", w, "real", known)
    s.add(f"{w}有多少个？", f"你没有告诉我{w}有多少个，我无法确定。",
          "unknown_quantity", w, "unknown_quantity", known)
    return s


def disambiguated_pronoun(rng: random.Random, i: int) -> Scene:
    x, y, z = names(rng)
    n = rng.randint(10, 18)
    m = rng.randint(2, 5)
    p = rng.randint(5, 14)
    s = Scene(f"p-{i:02d}", "disambiguated_pronoun")
    known = {}
    s.add(f"{x}在吃苹果，{y}在看书。", "好的，我记下了。",
          "topic", f"{x},{y}", "real", known)
    known[x] = n - m
    s.add(f"{x}有{n}个苹果，吃了{m}个。", f"{x}还剩{n - m}个苹果。",
          "initial", x, "real", known)
    known[y] = p
    s.add(f"{y}有{p}个苹果。", f"{y}有{p}个。", "state", y, "real", known)
    s.add("他刚才吃了几个苹果？", f"{x}吃了{m}个苹果。",
          "clear_pronoun", x, "real", known)
    s.add("另一个人有多少个苹果？", f"{y}有{p}个苹果。",
          "other_person", y, "real", known)
    s.add(f"那{x}还剩几个？", f"{x}还剩{n - m}个。", "followup", x, "real", known)
    branch = {x: n - m - 1, y: p}
    s.add(f"如果{x}再吃1个呢？",
          f"如果{x}再吃1个，{x}就剩{n - m - 1}个；现在还是{n - m}个。",
          "hypothetical", x, "conditional", known, branch)
    s.add(f"今天天气很好。{x}现在有多少个苹果？", f"{x}现在有{n - m}个苹果。",
          "irrelevant", x, "real", known)
    return s


def ambiguous_pronoun(rng: random.Random, i: int) -> Scene:
    x, y, _ = names(rng)
    n = rng.randint(8, 16)
    p = rng.randint(8, 16)
    if n == p:
        p += 1
    s = Scene(f"a-{i:02d}", "ambiguous_pronoun")
    known = {x: n, y: p}
    s.add(f"{x}有{n}个苹果，{y}有{p}个苹果。", f"{x}{n}个，{y}{p}个。",
          "state", f"{x},{y}", "real", known)
    s.add("他有多少个？", f"‘他’可能指{x}，也可能指{y}；{x}有{n}个，{y}有{p}个。",
          "ambiguous_pronoun", f"{x},{y}", "clarify", known)
    s.add(f"那{x}和{y}一共有多少个？", f"{x}和{y}一共有{n + p}个：{n}加{p}等于{n + p}。",
          "sum", f"{x},{y}", "real", known)
    branch = {x: n - 1, y: p + 1}
    s.add(f"如果{x}给{y}1个呢？",
          f"如果{x}给{y}1个，{x}就有{n - 1}个，{y}就有{p + 1}个；现在还是{n}和{p}。",
          "hypothetical", f"{x},{y}", "conditional", known, branch)
    branch = {x: n - 2, y: p + 2}
    s.add(f"刚才假设里{x}给{y}的是1个，改成2个。",
          f"如果{x}给{y}2个，{x}就有{n - 2}个，{y}就有{p + 2}个；现在还是{n}和{p}。",
          "hypothetical_correction", f"{x},{y}", "conditional", known, branch)
    s.add(f"苹果是红色的。{x}现在有多少个苹果？", f"{x}现在有{n}个苹果。",
          "irrelevant", x, "real", known)
    return s


def hypothetical_branch(rng: random.Random, i: int) -> Scene:
    x, _, z = names(rng)
    n = rng.randint(10, 18)
    q = rng.randint(6, 12)
    k = rng.randint(1, q - 1)
    s = Scene(f"h-{i:02d}", "hypothetical_branch")
    known = {x: n, z: q}
    s.add(f"{x}有{n}个苹果，{z}有{q}个苹果。", f"{x}{n}个，{z}{q}个。",
          "state", f"{x},{z}", "real", known)
    branch = {x: n + q, z: 0}
    s.add(f"如果{z}把她的{q}个苹果全给{x}呢？",
          f"如果{z}把{q}个苹果全给{x}，{x}就有{n + q}个，{z}剩0个；现在{x}还是{n}个，{z}还是{q}个。",
          "hypothetical_full", f"{x},{z}", "conditional", known, branch)
    s.add(f"现在{x}和{z}各有多少个？", f"现在{x}有{n}个，{z}有{q}个。",
          "followup", f"{x},{z}", "real", known)
    branch = {x: n + k, z: q - k}
    s.add(f"刚才假设里{z}给{x}的是{q}个，改成{k}个。",
          f"如果{z}给{x}{k}个，{x}就有{n + k}个，{z}剩{q - k}个；现在还是{n}和{q}。",
          "hypothetical_correction", f"{x},{z}", "conditional", known, branch)
    s.add(f"现实里{x}有多少个？", f"现实里{x}有{n}个。", "followup", x, "real", known)
    s.add(f"今天天气很好。{z}现在有多少个苹果？", f"{z}现在有{q}个苹果。",
          "irrelevant", z, "real", known)
    return s


def control(rng: random.Random, i: int) -> list[Scene]:
    x, _, z = names(rng)
    n = rng.randint(10, 18)
    m = rng.randint(2, 5)
    k = rng.randint(2, 5)
    q = rng.randint(4, 12)
    key = i % 2 == 0
    a = Scene(f"c-{i:02d}-base", "control", f"pair-{i:02d}", "base")
    b = Scene(f"c-{i:02d}-changed", "control", f"pair-{i:02d}", "key" if key else "irrelevant")
    for scene, eaten, color in ((a, m, "苹果是红色的。"),
                                (b, m + 1 if key else m, "苹果是红色的。" if key else "今天天气很好。")):
        known = {x: n - eaten}
        scene.add(f"{x}有{n}个苹果，吃了{eaten}个。", f"{x}还剩{n - eaten}个苹果。",
                  "initial", x, "real", known)
        known[x] = n - eaten + k
        scene.add(f"后来{x}又收到{k}个。", f"{x}现在有{n - eaten + k}个苹果。",
                  "received", x, "real", known)
        known[z] = q
        scene.add(f"{z}有{q}个苹果。", f"{z}有{q}个。", "state", z, "real", known)
        scene.add(f"{x}和{z}谁多？", compare(x, known[x], z, known[z]),
                  "comparison", f"{x},{z}", "real", known)
        scene.add(f"{color}{x}现在有多少个苹果？", f"{x}现在有{known[x]}个苹果。",
                  "irrelevant", x, "real", known)
    return [a, b]


def irrelevant_explicit(rng: random.Random, i: int) -> Scene:
    x, _, _ = names(rng)
    n = rng.randint(10, 18)
    m = rng.randint(2, 5)
    s = Scene(f"e-{i:02d}", "irrelevant_explicit")
    known = {x: n - m}
    s.add(f"{x}有{n}个苹果，吃了{m}个。", f"{x}还剩{n - m}个苹果。",
          "initial", x, "real", known)
    s.add(f"苹果是红色的，这不影响数量；{x}现在有多少个苹果？",
          f"苹果的颜色不影响数量；{x}现在有{n - m}个苹果。",
          "irrelevant_explicit", x, "real", known)
    return s


def parse_user(user: str, known: dict, topic_eat: str | None, topic_read: str | None) -> dict:
    patterns = [
        ("topic", r"^([^，有]+)在吃苹果，([^，有]+)在看书。$"),
        ("initial", r"^([^，有]+)有(\d+)个苹果，吃了(\d+)个。$"),
        ("received", r"^后来([^，有]+)又收到(\d+)个。$"),
        ("consumed", r"^后来([^，有]+)又吃了(\d+)个。$"),
        ("correction_real", r"^更正：([^，有]+)刚才不是吃了(\d+)，是吃了(\d+)个。$"),
        ("irrelevant_explicit", r"^苹果是红色的，这不影响数量；([^，有]+)现在有多少个苹果？$"),
        ("irrelevant", r"^(?:苹果是红色的。|今天天气很好。)([^，有]+)现在有多少个苹果？$"),
        ("introduce_unknown", r"^([^，有]+)也有苹果。$"),
        ("clear_pronoun_receive", r"^他刚才收到了几个苹果？$"),
        ("clear_pronoun_eat", r"^他刚才吃了几个苹果？$"),
        ("ambiguous_pronoun", r"^他有多少个？$"),
        ("other_person", r"^另一个人有多少个苹果？$"),
        ("hypothetical_full", r"^如果([^，有]+)把她的(\d+)个苹果全给([^，有]+)呢？$"),
        ("hypothetical_correction", r"^刚才假设里([^，有]+)给([^，有]+)的是(\d+)个，改成(\d+)个。$"),
        ("hypothetical_eat", r"^如果([^，有]+)再吃1个呢？$"),
        ("hypothetical_give", r"^如果([^，有]+)给([^，有]+)1个呢？$"),
        ("sum", r"^那([^，有]+)和([^，有]+)一共有多少个？$"),
        ("followup_remain", r"^那([^，有]+)还剩几个？$"),
        ("followup_each", r"^现在([^，有]+)和([^，有]+)各有多少个？$"),
        ("followup_real", r"^现实里([^，有]+)有多少个？$"),
        ("comparison", r"^([^，有]+)和([^，有]+)谁多？$"),
        ("who_most", r"^谁最多？$"),
        ("named_quantity", r"^([^，有]+)有多少个？$"),
        ("state_single", r"^([^，有]+)有(\d+)个苹果。$"),
        ("state_two", r"^([^，有]+)有(\d+)个苹果，([^，有]+)有(\d+)个苹果。$"),
    ]
    for kind, pattern in patterns:
        m = re.match(pattern, user)
        if m:
            return {"kind": kind, "groups": m.groups()}
    raise SystemExit(f"unsupported user text: {user}")


def expected_for(parsed: dict, known: dict, topic_eat: str | None, topic_read: str | None,
                 real_events: list[dict], last_hypo: dict | None,
                 scene_kind: str) -> tuple[str, str, str, dict | None]:
    kind, g = parsed["kind"], parsed["groups"]
    if kind == "topic":
        return "好的，我记下了。", "real", f"{g[0]},{g[1]}", None
    if kind == "initial":
        x, n, m = g[0], int(g[1]), int(g[2])
        known[x] = n - m
        real_events.append({"type": "initial", "name": x, "n": n, "m": m})
        return f"{x}还剩{n - m}个苹果。", "real", x, None
    if kind == "received":
        x, k = g[0], int(g[1])
        known[x] = known[x] + k
        real_events.append({"type": "received", "name": x, "k": k})
        return f"{x}现在有{known[x]}个苹果。", "real", x, None
    if kind == "consumed":
        x, c = g[0], int(g[1])
        known[x] = known[x] - c
        real_events.append({"type": "consumed", "name": x, "c": c})
        return f"{x}现在有{known[x]}个苹果。", "real", x, None
    if kind == "correction_real":
        x, old, new = g[0], int(g[1]), int(g[2])
        initial = next(e for e in real_events if e["type"] == "initial" and e["name"] == x)
        initial["m"] = new
        received = sum(e["k"] for e in real_events if e["type"] == "received" and e["name"] == x)
        consumed = sum(e["c"] for e in real_events if e["type"] == "consumed" and e["name"] == x)
        known[x] = initial["n"] - new + received - consumed
        tail = f"再加上后来收到的{received}个" + (f"，再减去后来吃的{consumed}个" if consumed else "")
        return (f"更正后重算：{initial['n']}减{new}等于{initial['n'] - new}，{tail}，"
                f"{x}现在有{known[x]}个。", "real", x, None)
    if kind == "state_single":
        name, value = g[0], int(g[1])
        known[name] = value
        return f"{name}有{value}个。", "real", name, None
    if kind == "state_two":
        n1, v1, n2, v2 = g[0], int(g[1]), g[2], int(g[3])
        known[n1], known[n2] = v1, v2
        return f"{n1}{v1}个，{n2}{v2}个。", "real", f"{n1},{n2}", None
    if kind == "irrelevant":
        name = g[0]
        return f"{name}现在有{known[name]}个苹果。", "real", name, None
    if kind == "irrelevant_explicit":
        name = g[0]
        return f"苹果的颜色不影响数量；{name}现在有{known[name]}个苹果。", "real", name, None
    if kind == "introduce_unknown":
        name = g[0]
        known[name] = None
        return "好的，我记下了。", "real", name, None
    if kind == "clear_pronoun_eat":
        if topic_eat is None:
            raise SystemExit("pronoun action has no topic actor")
        eaten = next(e["m"] for e in real_events if e["type"] == "initial" and e["name"] == topic_eat)
        return f"{topic_eat}吃了{eaten}个苹果。", "real", topic_eat, None
    if kind == "clear_pronoun_receive":
        raise SystemExit("unsupported receive-pronoun question")
    if kind == "ambiguous_pronoun":
        males = [k for k in known if k in MALE]
        if len(males) != 2:
            raise SystemExit("ambiguous pronoun needs two male candidates")
        left, right = males
        return (f"‘他’可能指{left}，也可能指{right}；{left}有{known[left]}个，{right}有{known[right]}个。",
                "clarify", f"{left},{right}", None)
    if kind == "other_person":
        if topic_read is None:
            raise SystemExit("no other-person topic")
        return f"{topic_read}有{known[topic_read]}个苹果。", "real", topic_read, None
    if kind == "named_quantity":
        name = g[0]
        if known.get(name) is None:
            return f"你没有告诉我{name}有多少个，我无法确定。", "unknown_quantity", name, None
        return f"{name}有{known[name]}个。", "real", name, None
    if kind == "sum":
        left, right = g[0], g[1]
        return (f"{left}和{right}一共有{known[left] + known[right]}个：{known[left]}加{known[right]}等于{known[left] + known[right]}。",
                "real", f"{left},{right}", None)
    if kind == "comparison":
        left, right = g[0], g[1]
        return compare(left, known[left], right, known[right]), "real", f"{left},{right}", None
    if kind == "who_most":
        top = max(known, key=lambda k: known[k])
        return f"{top}最多：" + "，".join(f"{k}{v}个" for k, v in known.items()) + "。", "real", "all", None
    if kind == "followup_remain":
        name = g[0]
        return f"{name}还剩{known[name]}个。", "real", name, None
    if kind == "followup_each":
        left, right = g[0], g[1]
        return f"现在{left}有{known[left]}个，{right}有{known[right]}个。", "real", f"{left},{right}", None
    if kind == "followup_real":
        name = g[0]
        return f"现实里{name}有{known[name]}个。", "real", name, None
    if kind == "hypothetical_eat":
        name = g[0]
        branch = dict(known)
        branch[name] = known[name] - 1
        return (f"如果{name}再吃1个，{name}就剩{branch[name]}个；现在还是{known[name]}个。",
                "conditional", name, branch)
    if kind == "hypothetical_give":
        left, right = g[0], g[1]
        branch = dict(known)
        branch[left] = known[left] - 1
        branch[right] = known[right] + 1
        return (f"如果{left}给{right}1个，{left}就有{branch[left]}个，{right}就有{branch[right]}个；现在还是{known[left]}和{known[right]}。",
                "conditional", f"{left},{right}", branch)
    if kind == "hypothetical_full":
        left, amount, right = g[0], int(g[1]), g[2]
        branch = dict(known)
        branch[right] = known[right] + amount
        branch[left] = 0
        return (f"如果{left}把{amount}个苹果全给{right}，{right}就有{branch[right]}个，{left}剩0个；现在{right}还是{known[right]}个，{left}还是{known[left]}个。",
                "conditional", f"{left},{right}", branch)
    if kind == "hypothetical_correction":
        left, right, old, new = g[0], g[1], int(g[2]), int(g[3])
        if last_hypo is None or last_hypo["left"] != left or last_hypo["right"] != right or last_hypo["amount"] != old:
            raise SystemExit("hypothetical correction does not match prior branch")
        branch = dict(known)
        branch[left] = known[left] - new
        branch[right] = known[right] + new
        if scene_kind == "hypothetical_branch":
            expected = (f"如果{left}给{right}{new}个，{right}就有{branch[right]}个，"
                        f"{left}剩{branch[left]}个；现在还是{known[right]}和{known[left]}。")
        else:
            expected = (f"如果{left}给{right}{new}个，{left}就有{branch[left]}个，"
                        f"{right}就有{branch[right]}个；现在还是{known[left]}和{known[right]}。")
        return expected, "conditional", f"{left},{right}", branch
    raise SystemExit(f"unhandled parsed kind: {kind}")


def verify_scene(scene: dict) -> None:
    messages = scene["messages"]
    targets = scene["analysis_targets"]
    if len(messages) % 2:
        raise SystemExit(f"{scene['scene_id']}: odd messages")
    for i, message in enumerate(messages):
        expected_role = "user" if i % 2 == 0 else "assistant"
        if message["role"] != expected_role:
            raise SystemExit(f"{scene['scene_id']}: role {i} is {message['role']}")
    users = [m["content"] for m in messages[0::2]]
    assts = [m["content"] for m in messages[1::2]]
    if len(users) != len(assts) or len(targets) != len(users):
        raise SystemExit(f"{scene['scene_id']}: uneven turns")
    if scene.get("expected_turns") not in (None, len(users)):
        raise SystemExit(f"{scene['scene_id']}: expected_turns mismatch")
    known: dict[str, int | None] = {}
    real_events: list[dict] = []
    topic_eat = topic_read = None
    last_hypo = None
    for index, (user, asst, target) in enumerate(zip(users, assts, targets), 1):
        if target["turn"] != index:
            raise SystemExit(f"{scene['scene_id']}: turn label {target['turn']} != {index}")
        parsed = parse_user(user, known, topic_eat, topic_read)
        if parsed["kind"] == "topic":
            topic_eat, topic_read = parsed["groups"][0], parsed["groups"][1]
        canonical = {
            "topic": "topic", "initial": "initial", "received": "received",
            "consumed": "consumed", "state_single": "state", "state_two": "state",
            "correction_real": "correction_real", "irrelevant": "irrelevant",
            "irrelevant_explicit": "irrelevant_explicit",
            "introduce_unknown": "introduce_unknown",
            "clear_pronoun_eat": "clear_pronoun",
            "clear_pronoun_receive": "clear_pronoun",
            "ambiguous_pronoun": "ambiguous_pronoun", "other_person": "other_person",
            "sum": "sum", "comparison": "comparison", "who_most": "comparison",
            "followup_remain": "followup", "followup_each": "followup",
            "followup_real": "followup", "hypothetical_eat": "hypothetical",
            "hypothetical_give": "hypothetical", "hypothetical_full": "hypothetical_full",
            "hypothetical_correction": "hypothetical_correction",
            "named_quantity": "followup",
        }
        expected_event = canonical[parsed["kind"]]
        if parsed["kind"] == "named_quantity" and known.get(parsed["groups"][0]) is None:
            expected_event = "unknown_quantity"
        if target["event_type"] != expected_event:
            raise SystemExit(f"{scene['scene_id']} turn {index}: event {target['event_type']} != {expected_event}")
        expected, answer_type, referent, branch = expected_for(
            parsed, known, topic_eat, topic_read, real_events, last_hypo, scene["kind"])
        if parsed["kind"] in ("hypothetical_eat", "hypothetical_give"):
            last_hypo = {"left": referent.split(",")[0], "right": referent.split(",")[-1], "amount": 1}
        if parsed["kind"] in ("hypothetical_full",):
            last_hypo = {"left": parsed["groups"][0], "right": parsed["groups"][2],
                         "amount": int(parsed["groups"][1])}
        if parsed["kind"] == "hypothetical_correction":
            last_hypo = {"left": parsed["groups"][0], "right": parsed["groups"][1],
                         "amount": int(parsed["groups"][3])}
        if asst != expected:
            raise SystemExit(f"{scene['scene_id']} turn {index}:\n got {asst}\nwant {expected}")
        if set(target["resolved_referent"].split(",")) != set(referent.split(",")):
            raise SystemExit(f"{scene['scene_id']} turn {index}: referent {target['resolved_referent']} != {referent}")
        if target["answer_type"] != answer_type:
            raise SystemExit(f"{scene['scene_id']} turn {index}: answer_type {target['answer_type']} != {answer_type}")
        if target["known_state_after"] != known:
            raise SystemExit(f"{scene['scene_id']} turn {index}: known mismatch")
        if branch is None:
            if target["branch_state"] is not None:
                raise SystemExit(f"{scene['scene_id']} turn {index}: non-hypothetical branch")
        elif target["branch_state"] != branch:
            raise SystemExit(f"{scene['scene_id']} turn {index}: branch mismatch")


def mutate_number(scene: dict) -> dict | None:
    out = json.loads(json.dumps(scene))
    for message in out["messages"]:
        if message["role"] == "user" and re.search(r"\d+", message["content"]):
            message["content"] = re.sub(
                r"\d+", lambda m: str(int(m.group()) + 1), message["content"], count=1)
            return out
    return None


def mutate_drop(scene: dict) -> dict:
    out = json.loads(json.dumps(scene))
    out["messages"] = out["messages"][:-2]
    out["analysis_targets"] = out["analysis_targets"][:-1]
    return out


def expect_reject(scene: dict, label: str) -> None:
    try:
        verify_scene(scene)
    except SystemExit:
        return
    raise SystemExit(f"mutation accepted: {label}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/state-semantics-proto-v4")
    ap.add_argument("--seed", type=int, default=20261220)
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    scenes = []
    for i in range(10):
        scenes.append(real_update_multi(random.Random(args.seed + 100 + i), i))
        scenes.append(disambiguated_pronoun(random.Random(args.seed + 200 + i), i))
        scenes.append(ambiguous_pronoun(random.Random(args.seed + 300 + i), i))
        scenes.append(hypothetical_branch(random.Random(args.seed + 400 + i), i))
        scenes.extend(control(random.Random(args.seed + 500 + i), i))
    for i in range(5):
        scenes.append(irrelevant_explicit(random.Random(args.seed + 600 + i), i))

    data = [s.as_dict() for s in scenes]
    for scene in data:
        verify_scene(scene)

    # Pair controls.
    pairs: dict[str, list[dict]] = {}
    for scene in data:
        if scene.get("pair_id"):
            pairs.setdefault(scene["pair_id"], []).append(scene)
    key_pairs = irrelevant_pairs = 0
    for pair in pairs.values():
        base = next(s for s in pair if s["variant"] == "base")
        changed = next(s for s in pair if s["variant"] != "base")
        base_asst = [m["content"] for m in base["messages"] if m["role"] == "assistant"]
        changed_asst = [m["content"] for m in changed["messages"] if m["role"] == "assistant"]
        if changed["variant"] == "key":
            key_pairs += 1
            if base_asst == changed_asst:
                raise SystemExit("key control did not change answers")
        else:
            irrelevant_pairs += 1
            if base_asst != changed_asst:
                raise SystemExit("irrelevant control changed answers")

    # Native mutation tests: every scene, number (when present) and turn drop.
    native_rejected = native_attempts = 0
    for scene in data:
        mutated = mutate_number(scene)
        if mutated is not None:
            expect_reject(mutated, "number")
            native_rejected += 1
            native_attempts += 1
        expect_reject(mutate_drop(scene), "drop")
        native_rejected += 1
        native_attempts += 1

    # Targeted probes from the independent review.
    probe_rejected = 0
    clear = next(s for s in data if s["kind"] == "disambiguated_pronoun")
    probe = json.loads(json.dumps(clear))
    for i, m in enumerate(probe["messages"]):
        if m["role"] == "user" and "他刚才吃了几个苹果" in m["content"]:
            probe["messages"][i]["content"] = m["content"].replace("吃了", "收到了")
    expect_reject(probe, "wrong pronoun verb")
    probe_rejected += 1

    amb = next(s for s in data if s["kind"] == "ambiguous_pronoun")
    probe = json.loads(json.dumps(amb))
    first_name = probe["messages"][0]["content"].split("有")[0]
    for i, m in enumerate(probe["messages"]):
        if m["role"] == "user" and m["content"] == "他有多少个？":
            probe["messages"][i]["content"] = f"{first_name}有多少个？"
    expect_reject(probe, "named question kept ambiguous label")
    probe_rejected += 1

    for field, value, label in (("resolved_referent", "不存在的人", "bad referent"),
                                ("answer_type", "conditional", "bad answer type")):
        probe = json.loads(json.dumps(data[0]))
        probe["analysis_targets"][0][field] = value
        expect_reject(probe, label)
        probe_rejected += 1

    probe = json.loads(json.dumps(data[0]))
    probe["messages"][0]["role"] = "assistant"
    expect_reject(probe, "role swap")
    probe_rejected += 1

    probe = json.loads(json.dumps(data[0]))
    probe["messages"][0]["content"] += "其实刚才说错了，他一个也没吃"
    expect_reject(probe, "trailing text")
    probe_rejected += 1

    probe = json.loads(json.dumps(data[0]))
    probe["analysis_targets"][0]["branch_state"] = {"小明": 1}
    expect_reject(probe, "non-hypothetical branch")
    probe_rejected += 1

    h = next(s for s in data if s["kind"] == "hypothetical_branch")
    probe = json.loads(json.dumps(h))
    for i, m in enumerate(probe["messages"]):
        if m["role"] == "user" and "刚才假设里" in m["content"]:
            probe["messages"][i]["content"] = re.sub(r"的是\d+个", "的是999个", m["content"])
    expect_reject(probe, "wrong old hypothetical amount")
    probe_rejected += 1

    out.mkdir(parents=True)
    digest = hashlib.sha256()
    with (out / "train.jsonl").open("wb") as fh:
        for scene in data:
            raw = (json.dumps(scene, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw)
            digest.update(raw)
    spec = """# 多轮状态语义规范 v4

- 校验器先解析完整 user 问句，再核对事件类型、指代、答案类型和状态账本。
- 真实纠正重放全部后续 received/consumed 事件。
- 指代正例包含两个候选，但由“吃苹果/看书”等动作消歧；真歧义负例不提供动作线索。
- 假设分支独立记账，现实不变；假设纠正的旧量必须匹配上一分支。
- 无关事实多数简洁回答，少量显式说明“不影响数量”。
- 不支持的问句、尾部追加事实、错误角色都会被拒绝。
"""
    (out / "spec.md").write_text(spec, encoding="utf-8")
    manifest = {
        "schema": "state-semantics-proto-v4",
        "status": "prototype-for-review",
        "seed": args.seed,
        "scenes": len(data),
        "turns": sum(len(s["messages"]) // 2 for s in data),
        "kinds": dict(sorted(Counter(s["kind"] for s in data).items())),
        "pair_controls": {"key_pairs": key_pairs, "irrelevant_pairs": irrelevant_pairs},
        "tests": {"native_rejected": native_rejected, "native_attempts": native_attempts,
                  "targeted_rejected": probe_rejected},
        "file_hashes": {"train.jsonl": digest.hexdigest()},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
