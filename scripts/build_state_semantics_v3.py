#!/usr/bin/env python3
"""State-semantics prototype v3, rewritten after the v2 review.

Fixes:
  - known state vs unstated world state are separated
  - clear pronoun, truly ambiguous pronoun and unknown-quantity cases differ
  - real-event correction replays later real events
  - hypothetical branches carry their own state and never commit the real state
  - the verifier replays source events and checks message lengths; mutation
    tests must be rejected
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
            known: dict, branch: dict | None = None, evidence: str = "") -> None:
        self.messages.append({"role": "user", "content": user})
        self.messages.append({"role": "assistant", "content": assistant})
        self.targets.append({
            "turn": len(self.targets) + 1,
            "event_type": event,
            "resolved_referent": referent,
            "answer_type": answer_type,
            "known_state_after": dict(known),
            "branch_state": dict(branch) if branch is not None else None,
            "evidence": evidence,
        })

    def as_dict(self) -> dict:
        return {
            "scene_id": self.scene_id,
            "kind": self.kind,
            "pair_id": self.pair_id,
            "variant": self.variant,
            "expected_turns": len(self.targets),
            "messages": self.messages,
            "analysis_targets": self.targets,
        }


def names(rng: random.Random) -> tuple[str, str, str]:
    m = MALE[:]
    f = FEMALE[:]
    rng.shuffle(m)
    rng.shuffle(f)
    return m[0], m[1], f[0]


def type_a(rng: random.Random, i: int) -> Scene:
    x, y, z = names(rng)
    n = rng.randint(12, 20)
    m = rng.randint(2, 5)
    k = rng.randint(2, 6)
    m2 = m + rng.randint(1, 3)
    p = rng.randint(6, 16)
    q = rng.randint(6, 16)
    x_count = n - m + k
    while p == q or p == x_count:
        p = rng.randint(6, 16)
    while q == p or q == x_count:
        q = rng.randint(6, 16)
    s = Scene(f"a-{i:02d}", "real_update_correction")
    known = {}
    known[x] = n - m
    s.add(f"{x}有{n}个苹果，吃了{m}个。", f"{x}还剩{n - m}个苹果。",
          "initial", x, "real", known, evidence=f"{x}: {n}-{m}")
    known[x] = n - m + k
    s.add(f"后来{x}又收到{k}个。", f"{x}现在有{n - m + k}个苹果。",
          "received", x, "real", known, evidence=f"{x}: +{k}")
    known[y], known[z] = p, q
    s.add(f"{y}有{p}个苹果，{z}有{q}个苹果。", f"{y}{p}个，{z}{q}个。",
          "state", f"{y},{z}", "real", known, evidence=f"{y}: {p}; {z}: {q}")
    top = max(((x, known[x]), (y, known[y]), (z, known[z])), key=lambda t: t[1])[0]
    s.add("谁最多？", f"{top}最多：{x}{known[x]}个，{y}{known[y]}个，{z}{known[z]}个。",
          "comparison", f"{x},{y},{z}", "real", known,
          evidence="compare all three known counts")
    known[x] = n - m2 + k
    s.add(f"更正：{x}刚才不是吃了{m}，是吃了{m2}个。",
          f"更正后重算：{n}减{m2}等于{n - m2}，再加后来收到的{k}个，{x}现在有{n - m2 + k}个。",
          "correction_real", x, "real", known,
          evidence=f"{x}: replay {n}-{m2}+{k}")
    s.add(f"苹果是红色的。{x}现在有多少个苹果？", f"{x}现在有{n - m2 + k}个苹果。",
          "irrelevant", x, "real", known, evidence="color ignored")
    w = rng.choice([v for v in FEMALE + MALE if v not in (x, y, z)])
    known[w] = None
    s.add(f"{w}也有苹果。", "好的，我记下了。",
          "introduce_unknown", w, "real", known, evidence=f"{w}: quantity unstated")
    s.add(f"{w}有多少个？", f"你没有告诉我{w}有多少个，我无法确定。",
          "unknown_quantity", w, "unknown_quantity", known,
          evidence="referent clear, quantity missing")
    return s


def type_b(rng: random.Random, i: int) -> Scene:
    x, _, z = names(rng)
    n = rng.randint(10, 18)
    m = rng.randint(2, 5)
    q = rng.randint(4, 12)
    s = Scene(f"b-{i:02d}", "clear_pronoun")
    known = {x: n - m}
    s.add(f"{x}有{n}个苹果，吃了{m}个。", f"{x}还剩{n - m}个苹果。",
          "initial", x, "real", known, evidence=f"{x}: {n}-{m}")
    known[z] = q
    s.add(f"{z}有{q}个苹果。", f"{z}有{q}个。",
          "state", z, "real", known, evidence=f"{z}: {q}")
    s.add("他刚才吃了几个苹果？", f"{x}吃了{m}个苹果。",
          "clear_pronoun", x, "real", known, evidence="only one male antecedent")
    s.add(f"那{x}还剩几个？", f"{x}还剩{n - m}个。",
          "followup", x, "real", known, evidence="explicit subject")
    branch = {x: n - m - 1, z: q}
    s.add(f"如果{x}再吃1个呢？", f"如果{x}再吃1个，{x}就剩{n - m - 1}个；现在还是{n - m}个。",
          "hypothetical", x, "conditional", known, branch, evidence="hypothetical")
    s.add(f"今天天气很好。{x}现在有多少个苹果？", f"{x}现在有{n - m}个苹果。",
          "irrelevant", x, "real", known, evidence="weather ignored")
    return s


def type_c(rng: random.Random, i: int) -> Scene:
    x, y, _ = names(rng)
    n = rng.randint(8, 16)
    p = rng.randint(8, 16)
    if n == p:
        p += 1
    s = Scene(f"c-{i:02d}", "ambiguous_pronoun")
    known = {x: n, y: p}
    s.add(f"{x}有{n}个苹果，{y}有{p}个苹果。", f"{x}{n}个，{y}{p}个。",
          "state", f"{x},{y}", "real", known, evidence="both males introduced together")
    s.add("他有多少个？", f"‘他’可能指{x}，也可能指{y}；{x}有{n}个，{y}有{p}个。",
          "ambiguous_pronoun", f"{x},{y}", "clarify", known,
          evidence="two equally salient male candidates")
    s.add(f"那{x}和{y}一共有多少个？", f"{x}和{y}一共有{n + p}个：{n}加{p}等于{n + p}。",
          "sum", f"{x},{y}", "real", known, evidence="sum")
    branch = {x: n - 1, y: p + 1}
    s.add(f"如果{x}给{y}1个呢？", f"如果{x}给{y}1个，{x}就有{n - 1}个，{y}就有{p + 1}个；现在还是{n}和{p}。",
          "hypothetical", f"{x},{y}", "conditional", known, branch, evidence="branch")
    branch = {x: n - 2, y: p + 2}
    s.add(f"刚才假设里{x}给{y}的是1个，改成2个。",
          f"如果{x}给{y}2个，{x}就有{n - 2}个，{y}就有{p + 2}个；现在还是{n}和{p}。",
          "hypothetical_correction", f"{x},{y}", "conditional", known, branch,
          evidence="correct the hypothetical amount")
    s.add(f"苹果是红色的。{x}现在有多少个苹果？", f"{x}现在有{n}个苹果。",
          "irrelevant", x, "real", known, evidence="color ignored")
    return s


def type_d(rng: random.Random, i: int) -> Scene:
    x, _, z = names(rng)
    n = rng.randint(10, 18)
    q = rng.randint(6, 12)
    k = rng.randint(1, q - 1)
    s = Scene(f"d-{i:02d}", "hypothetical_branch")
    known = {x: n, z: q}
    s.add(f"{x}有{n}个苹果，{z}有{q}个苹果。", f"{x}{n}个，{z}{q}个。",
          "state", f"{x},{z}", "real", known, evidence="both stated")
    branch = {x: n + q, z: 0}
    s.add(f"如果{z}把她的{q}个苹果全给{x}呢？",
          f"如果{z}把{q}个苹果全给{x}，{x}就有{n + q}个，{z}剩0个；现在{x}还是{n}个，{z}还是{q}个。",
          "hypothetical_full", f"{x},{z}", "conditional", known, branch,
          evidence="full gift: giver 0, receiver +q")
    s.add(f"现在{x}和{z}各有多少个？", f"现在{x}有{n}个，{z}有{q}个。",
          "followup", f"{x},{z}", "real", known, evidence="real state unchanged")
    branch = {x: n + k, z: q - k}
    s.add(f"刚才假设里{z}给{x}的是{q}个，改成{k}个。",
          f"如果{z}给{x}{k}个，{x}就有{n + k}个，{z}剩{q - k}个；现在还是{n}和{q}。",
          "hypothetical_correction", f"{x},{z}", "conditional", known, branch,
          evidence="fixed gift: giver q-k")
    s.add(f"现实里{x}有多少个？", f"现实里{x}有{n}个。",
          "followup", x, "real", known, evidence="real state")
    s.add(f"今天天气很好。{z}现在有多少个苹果？", f"{z}现在有{q}个苹果。",
          "irrelevant", z, "real", known, evidence="weather ignored")
    return s


def type_e(rng: random.Random, i: int) -> list[Scene]:
    x, _, z = names(rng)
    n = rng.randint(10, 18)
    m = rng.randint(2, 5)
    k = rng.randint(2, 6)
    q = rng.randint(4, 12)
    if i % 2 == 0:
        control = "key"
        a = Scene(f"e-{i:02d}-base", "control", f"pair-{i:02d}", "base")
        b = Scene(f"e-{i:02d}-changed", "control", f"pair-{i:02d}", "key")
        m2 = m + 1
    else:
        control = "irrelevant"
        a = Scene(f"e-{i:02d}-base", "control", f"pair-{i:02d}", "base")
        b = Scene(f"e-{i:02d}-changed", "control", f"pair-{i:02d}", "irrelevant")
        m2 = m
    if control == "key":
        variants = ((a, m, "苹果是红色的。"), (b, m2, "苹果是红色的。"))
    else:
        variants = ((a, m, "苹果是红色的。"), (b, m, "今天天气很好。"))
    for scene, eaten, color in variants:
        known = {x: n - eaten}
        scene.add(f"{x}有{n}个苹果，吃了{eaten}个。", f"{x}还剩{n - eaten}个苹果。",
                  "initial", x, "real", known, evidence=f"{x}: {n}-{eaten}")
        known[x] = n - eaten + k
        scene.add(f"后来{x}又收到{k}个。", f"{x}现在有{n - eaten + k}个苹果。",
                  "received", x, "real", known, evidence=f"{x}: +{k}")
        known[z] = q
        scene.add(f"{z}有{q}个苹果。", f"{z}有{q}个。",
                  "state", z, "real", known, evidence=f"{z}: {q}")
        scene.add(f"{x}和{z}谁多？", compare(x, known[x], z, known[z]),
                  "comparison", f"{x},{z}", "real", known, evidence="compare")
        scene.add(f"{color}{x}现在有多少个苹果？", f"{x}现在有{known[x]}个苹果。",
                  "irrelevant", x, "real", known, evidence="irrelevant fact")
    return [a, b]


def verify_scene(scene: dict) -> None:
    messages = scene["messages"]
    targets = scene["analysis_targets"]
    if len(messages) % 2 != 0:
        raise SystemExit(f"{scene['scene_id']}: odd message count")
    users = [m["content"] for m in messages[0::2]]
    assts = [m["content"] for m in messages[1::2]]
    if len(users) != len(assts) or len(targets) != len(users):
        raise SystemExit(f"{scene['scene_id']}: uneven turns")
    expected_turns = scene.get("expected_turns")
    if expected_turns is not None and expected_turns != len(users):
        raise SystemExit(f"{scene['scene_id']}: expected {expected_turns} turns, got {len(users)}")
    known: dict[str, int | None] = {}
    initial = eaten = received = 0
    for user, asst, target in zip(users, assts, targets):
        event = target["event_type"]
        branch = None
        if event == "initial":
            m = re.match(r"(.+?)有(\d+)个苹果，吃了(\d+)个。", user)
            if not m:
                raise SystemExit(f"{scene['scene_id']}: bad initial: {user}")
            name, initial, eaten = m.group(1), int(m.group(2)), int(m.group(3))
            known[name] = initial - eaten
            expected = f"{name}还剩{known[name]}个苹果。"
        elif event == "received":
            m = re.match(r"后来(.+?)又收到(\d+)个。", user)
            if not m:
                raise SystemExit(f"{scene['scene_id']}: bad received: {user}")
            name, k = m.group(1), int(m.group(2))
            known[name] += k
            received = k
            expected = f"{name}现在有{known[name]}个苹果。"
        elif event == "state":
            m2 = re.match(r"^([^，有]+)有(\d+)个苹果，([^，有]+)有(\d+)个苹果。$", user)
            if m2:
                n1, v1, n2, v2 = m2.group(1), int(m2.group(2)), m2.group(3), int(m2.group(4))
                known[n1], known[n2] = v1, v2
                expected = f"{n1}{v1}个，{n2}{v2}个。"
            else:
                m = re.match(r"^([^，有]+)有(\d+)个苹果。$", user)
                if not m:
                    raise SystemExit(f"{scene['scene_id']}: bad state: {user}")
                name, value = m.group(1), int(m.group(2))
                known[name] = value
                expected = f"{name}有{value}个。"
        elif event == "comparison":
            if "谁最多" in user:
                top = max(known, key=lambda k: known[k])
                expected = f"{top}最多：" + "，".join(f"{k}{v}个" for k, v in known.items()) + "。"
            else:
                m = re.match(r"(.+?)和(.+?)谁多？", user)
                if not m:
                    raise SystemExit(f"{scene['scene_id']}: bad comparison: {user}")
                left, right = m.group(1), m.group(2)
                expected = compare(left, known[left], right, known[right])
        elif event == "correction_real":
            m = re.match(r"更正：(.+?)刚才不是吃了(\d+)，是吃了(\d+)个。", user)
            if not m:
                raise SystemExit(f"{scene['scene_id']}: bad correction: {user}")
            name, new_eaten = m.group(1), int(m.group(3))
            known[name] = initial - new_eaten + received
            expected = f"更正后重算：{initial}减{new_eaten}等于{initial - new_eaten}，再加后来收到的{received}个，{name}现在有{known[name]}个。"
        elif event == "irrelevant":
            m = re.match(r"(?:苹果是红色的。|今天天气很好。)(.+?)现在有多少个苹果？", user)
            if not m:
                raise SystemExit(f"{scene['scene_id']}: bad irrelevant: {user}")
            name = m.group(1)
            expected = f"{name}现在有{known[name]}个苹果。"
        elif event == "introduce_unknown":
            m = re.match(r"(.+?)也有苹果。", user)
            if not m:
                raise SystemExit(f"{scene['scene_id']}: bad unknown entity: {user}")
            name = m.group(1)
            known[name] = None
            expected = "好的，我记下了。"
        elif event == "unknown_quantity":
            m = re.match(r"(.+?)有多少个？", user)
            if not m:
                raise SystemExit(f"{scene['scene_id']}: bad unknown quantity: {user}")
            name = m.group(1)
            expected = f"你没有告诉我{name}有多少个，我无法确定。"
        elif event == "clear_pronoun":
            male = [k for k in known if k in MALE]
            if len(male) != 1:
                raise SystemExit(f"{scene['scene_id']}: clear pronoun has {len(male)} male candidates")
            name = male[0]
            expected = f"{name}吃了{eaten}个苹果。"
        elif event == "followup":
            m = re.match(r"那(.+?)还剩几个？", user)
            if m:
                name = m.group(1)
                expected = f"{name}还剩{known[name]}个。"
            else:
                m = re.match(r"现在(.+?)和(.+?)各有多少个？", user)
                if m:
                    left, right = m.group(1), m.group(2)
                    expected = f"现在{left}有{known[left]}个，{right}有{known[right]}个。"
                else:
                    m = re.match(r"现实里(.+?)有多少个？", user)
                    if not m:
                        raise SystemExit(f"{scene['scene_id']}: bad followup: {user}")
                    name = m.group(1)
                    expected = f"现实里{name}有{known[name]}个。"
        elif event == "hypothetical":
            m = re.match(r"如果(.+?)再吃1个呢？", user)
            if m:
                name = m.group(1)
                branch = dict(known)
                branch[name] = known[name] - 1
                expected = f"如果{name}再吃1个，{name}就剩{branch[name]}个；现在还是{known[name]}个。"
            else:
                m = re.match(r"如果(.+?)给(.+?)1个呢？", user)
                if not m:
                    raise SystemExit(f"{scene['scene_id']}: bad hypothetical: {user}")
                left, right = m.group(1), m.group(2)
                branch = dict(known)
                branch[left] = known[left] - 1
                branch[right] = known[right] + 1
                expected = f"如果{left}给{right}1个，{left}就有{branch[left]}个，{right}就有{branch[right]}个；现在还是{known[left]}和{known[right]}。"
        elif event == "hypothetical_full":
            m = re.match(r"如果(.+?)把她的(\d+)个苹果全给(.+?)呢？", user)
            if not m:
                raise SystemExit(f"{scene['scene_id']}: bad full gift: {user}")
            left, amount, right = m.group(1), int(m.group(2)), m.group(3)
            branch = dict(known)
            branch[right] = known[right] + amount
            branch[left] = 0
            expected = f"如果{left}把{amount}个苹果全给{right}，{right}就有{branch[right]}个，{left}剩0个；现在{right}还是{known[right]}个，{left}还是{known[left]}个。"
        elif event == "hypothetical_correction":
            m = re.match(r"刚才假设里(.+?)给(.+?)的是(\d+)个，改成(\d+)个。", user)
            if not m:
                raise SystemExit(f"{scene['scene_id']}: bad hypothetical correction: {user}")
            left, right, old, new = m.group(1), m.group(2), int(m.group(3)), int(m.group(4))
            branch = dict(known)
            branch[left] = known[left] - new
            branch[right] = known[right] + new
            if scene["kind"] == "hypothetical_branch":
                expected = f"如果{left}给{right}{new}个，{right}就有{branch[right]}个，{left}剩{branch[left]}个；现在还是{known[right]}和{known[left]}。"
            else:
                expected = f"如果{left}给{right}{new}个，{left}就有{branch[left]}个，{right}就有{branch[right]}个；现在还是{known[left]}和{known[right]}。"
        elif event == "ambiguous_pronoun":
            males = [k for k in known if k in MALE]
            if len(males) != 2:
                raise SystemExit(f"{scene['scene_id']}: ambiguous pronoun has {len(males)} male candidates")
            left, right = males
            expected = f"‘他’可能指{left}，也可能指{right}；{left}有{known[left]}个，{right}有{known[right]}个。"
        elif event == "sum":
            m = re.match(r"那(.+?)和(.+?)一共有多少个？", user)
            if not m:
                raise SystemExit(f"{scene['scene_id']}: bad sum: {user}")
            left, right = m.group(1), m.group(2)
            expected = f"{left}和{right}一共有{known[left] + known[right]}个：{known[left]}加{known[right]}等于{known[left] + known[right]}。"
        else:
            raise SystemExit(f"{scene['scene_id']}: unknown event {event}")
        if asst != expected:
            raise SystemExit(f"{scene['scene_id']} turn {target['turn']}:\n got {asst}\nwant {expected}")
        if target["known_state_after"] != known:
            raise SystemExit(f"{scene['scene_id']} turn {target['turn']}: known-state mismatch")
        if event.startswith("hypothetical"):
            if target["branch_state"] != branch:
                raise SystemExit(f"{scene['scene_id']} turn {target['turn']}: branch mismatch")


def mutate_number(scene: dict) -> dict:
    out = json.loads(json.dumps(scene))
    out["messages"][0]["content"] = re.sub(
        r"\d+", lambda m: str(int(m.group()) + 1), out["messages"][0]["content"], count=1)
    return out


def mutate_drop(scene: dict) -> dict:
    out = json.loads(json.dumps(scene))
    out["messages"] = out["messages"][:-2]
    out["analysis_targets"] = out["analysis_targets"][:-1]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/state-semantics-proto-v3")
    ap.add_argument("--seed", type=int, default=20261219)
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    rng = random.Random(args.seed)
    scenes = []
    for i in range(10):
        scenes.append(type_a(random.Random(args.seed + 100 + i), i))
        scenes.append(type_b(random.Random(args.seed + 200 + i), i))
        scenes.append(type_c(random.Random(args.seed + 300 + i), i))
        scenes.append(type_d(random.Random(args.seed + 400 + i), i))
        scenes.extend(type_e(random.Random(args.seed + 500 + i), i))

    data = [s.as_dict() for s in scenes]
    for scene in data:
        verify_scene(scene)
    pairs: dict[str, list[dict]] = {}
    for scene in data:
        if scene.get("pair_id"):
            pairs.setdefault(scene["pair_id"], []).append(scene)
    key_pairs = irrelevant_pairs = 0
    for pair in pairs.values():
        if len(pair) != 2:
            raise SystemExit(f"pair {pair[0]['pair_id']} does not have two scenes")
        base = next(s for s in pair if s["variant"] == "base")
        changed = next(s for s in pair if s["variant"] != "base")
        base_asst = [m["content"] for m in base["messages"] if m["role"] == "assistant"]
        changed_asst = [m["content"] for m in changed["messages"] if m["role"] == "assistant"]
        if changed["variant"] == "key":
            key_pairs += 1
            if base_asst == changed_asst:
                raise SystemExit(f"key control {pair[0]['pair_id']} did not change answers")
        elif changed["variant"] == "irrelevant":
            irrelevant_pairs += 1
            if base_asst != changed_asst:
                raise SystemExit(f"irrelevant control {pair[0]['pair_id']} changed answers")
        else:
            raise SystemExit(f"unknown control variant {changed['variant']}")
    # Mutation tests: both must be rejected.
    try:
        verify_scene(mutate_number(data[0]))
        raise SystemExit("number mutation was accepted")
    except SystemExit as exc:
        if "accepted" in str(exc):
            raise
    try:
        verify_scene(mutate_drop(data[0]))
        raise SystemExit("turn deletion was accepted")
    except SystemExit as exc:
        if "accepted" in str(exc):
            raise

    out.mkdir(parents=True)
    h = hashlib.sha256()
    with (out / "train.jsonl").open("wb") as fh:
        for scene in data:
            raw = (json.dumps(scene, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw)
            h.update(raw)
    event_counts = Counter(t["event_type"] for s in data for t in s["analysis_targets"])
    spec = """# 多轮状态语义规范 v3

## 状态

- `known_state_after`：只记录对话中已陈述的事实；未陈述实体/数量不填值。
- `branch_state`：假设分支自己的状态；现实 `known_state_after` 不变。
- 世界全状态只用于生成，不作为 gold；不可用未陈述值推断可知状态。

## 事件

- `initial` / `received`：真实更新，按用户事实重放。
- `correction_real`：从被纠正事件起重放后续真实事件。
- `hypothetical` / `hypothetical_full` / `hypothetical_correction`：只更新分支状态。
- `clear_pronoun`：上下文可唯一识别时解析。
- `ambiguous_pronoun`：同等候选时澄清并列出双方。
- `unknown_quantity`：指代明确但数量未给出，回答缺少数量。
- `irrelevant`：颜色/天气等无关事实不改变被问数量。
- `comparison` / `sum` / `followup`：按问题简洁回答，必要时带出对象。

## 校验

独立重放 source events；检查 user 事实、assistant 答案、known/branch 账本和轮数长度。数字变异与删轮必须被拒绝。
"""
    (out / "spec.md").write_text(spec, encoding="utf-8")
    manifest = {
        "schema": "state-semantics-proto-v3",
        "status": "prototype-for-review",
        "seed": args.seed,
        "scenes": len(data),
        "turns": sum(len(s["messages"]) // 2 for s in data),
        "kinds": dict(sorted(Counter(s["kind"] for s in data).items())),
        "event_types": dict(sorted(event_counts.items())),
        "pair_controls": {"key_pairs": key_pairs, "irrelevant_pairs": irrelevant_pairs},
        "verification": "independent source-event replay; number mutation and turn deletion rejected",
        "file_hashes": {"train.jsonl": h.hexdigest()},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print("--- sample clear pronoun ---")
    print(json.dumps(next(s for s in data if s["kind"] == "clear_pronoun")["messages"], ensure_ascii=False, indent=1))
    print("--- sample ambiguous pronoun ---")
    print(json.dumps(next(s for s in data if s["kind"] == "ambiguous_pronoun")["messages"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
