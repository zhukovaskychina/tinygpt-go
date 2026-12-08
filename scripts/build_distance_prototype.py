#!/usr/bin/env python3
"""Small distance-state prototype: start, direction, position, path and corrections."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paraphrase_bank import canonicalize, paraphrase

MALE = ["小明", "小刚", "小强", "小军"]
FEMALE = ["小红", "小丽", "小芳", "小美"]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def location(pos: int) -> str:
    if pos > 0:
        return f"家的东边{pos}公里"
    if pos < 0:
        return f"家的西边{-pos}公里"
    return "家"


class Scene:
    def __init__(self, scene_id, kind, pair_id="", variant=""):
        self.scene_id = scene_id
        self.kind = kind
        self.pair_id = pair_id
        self.variant = variant
        self.messages = []
        self.targets = []

    def add(self, user, assistant, event, referent, answer_type, state, branch=None):
        self.messages.append({"role": "user", "content": user})
        self.messages.append({"role": "assistant", "content": assistant})
        self.targets.append({"turn": len(self.targets) + 1, "event_type": event,
                             "resolved_referent": referent, "answer_type": answer_type,
                             "state_after": json.loads(json.dumps(state)),
                             "branch_state": json.loads(json.dumps(branch)) if branch is not None else None})

    def as_dict(self):
        return {"scene_id": self.scene_id, "kind": self.kind, "pair_id": self.pair_id,
                "variant": self.variant, "expected_turns": len(self.targets),
                "messages": self.messages, "analysis_targets": self.targets}


def person(state, name):
    return state.setdefault(name, {"pos": 0, "path": 0})


def pick(rng, n=1):
    m, f = MALE[:], FEMALE[:]
    rng.shuffle(m)
    rng.shuffle(f)
    return (m + f)[:n]


def distance_multi(rng, i):
    x = rng.choice(MALE)
    a = rng.randint(5, 12)
    b = rng.randint(1, 3)
    c = rng.randint(2, 6)
    d = rng.randint(1, 4)
    a2 = a + rng.randint(1, 3)
    s = Scene(f"dm-{i:02d}", "distance_multi")
    st = {}
    p = person(st, x); p["pos"] = a - b; p["path"] = a + b
    s.add(f"{x}从家向东走{a}公里，再向西走{b}公里。",
          f"{x}现在在{location(p['pos'])}；离家的距离{abs(p['pos'])}公里，走的总路程{p['path']}公里。",
          "distance_init", x, "real", st)
    p["pos"] += c; p["path"] += c
    s.add(f"后来他又向东走{c}公里。",
          f"现在在{location(p['pos'])}；离家{abs(p['pos'])}公里，总路程{p['path']}公里。",
          "distance_move", x, "real", st)
    branch = json.loads(json.dumps(st))
    branch[x]["pos"] -= d; branch[x]["path"] += d
    s.add(f"如果他又向西走{d}公里呢？",
          f"如果向西{d}公里，他在{location(branch[x]['pos'])}；离家{abs(branch[x]['pos'])}公里，总路程{branch[x]['path']}公里；现在还是{location(p['pos'])}。",
          "distance_hypothetical", x, "conditional", st, branch)
    p["pos"] = a2 - b + c; p["path"] = a2 + b + c
    s.add(f"不对，第一次是向东走{a2}公里，不是{a}公里。",
          f"更正后重算：东{a2}、西{b}、东{c} → {location(p['pos'])}；离家{abs(p['pos'])}公里，总路程{p['path']}公里。",
          "distance_correction", x, "real", st)
    s.add(f"今天天气很好。{x}离家多远？", f"{x}现在离家{abs(p['pos'])}公里。",
          "irrelevant", x, "real", st)
    s.add("小刚从家出发，走了很久。他离家多远？",
          "你没有告诉我小刚走了多少公里、朝哪个方向，我无法确定。",
          "distance_unknown", "小刚", "unknown_distance", st)
    return s


def distance_hypothetical(rng, i):
    x = rng.choice(MALE)
    a = rng.randint(5, 12)
    b = rng.randint(1, 3)
    c = rng.randint(2, 6)
    s = Scene(f"dh-{i:02d}", "distance_hypothetical")
    st = {}
    p = person(st, x); p["pos"] = a - b; p["path"] = a + b
    s.add(f"{x}从家向东走{a}公里，再向西走{b}公里。",
          f"{x}现在在{location(p['pos'])}；离家的距离{abs(p['pos'])}公里，走的总路程{p['path']}公里。",
          "distance_init", x, "real", st)
    branch = json.loads(json.dumps(st)); branch[x]["pos"] -= c; branch[x]["path"] += c
    s.add(f"如果他又向西走{c}公里呢？",
          f"如果向西{c}公里，他在{location(branch[x]['pos'])}；离家{abs(branch[x]['pos'])}公里，总路程{branch[x]['path']}公里；现在还是{location(p['pos'])}。",
          "distance_hypothetical", x, "conditional", st, branch)
    s.add(f"今天天气很好。{x}离家多远？", f"{x}现在离家{abs(p['pos'])}公里。",
          "irrelevant", x, "real", st)
    return s


def distance_compare(rng, i):
    x, z = rng.choice(MALE), rng.choice(FEMALE)
    a = rng.randint(5, 12)
    b = rng.randint(1, 3)
    c = rng.randint(2, 8)
    s = Scene(f"dc-{i:02d}", "distance_compare")
    st = {}
    p = person(st, x); p["pos"] = a - b; p["path"] = a + b
    s.add(f"{x}从家向东走{a}公里，再向西走{b}公里。",
          f"{x}现在在{location(p['pos'])}；离家的距离{abs(p['pos'])}公里，走的总路程{p['path']}公里。",
          "distance_init", x, "real", st)
    q = person(st, z); q["pos"] = -c; q["path"] = c
    s.add(f"{z}从家向西走{c}公里。",
          f"{z}现在在{location(q['pos'])}；离家的距离{c}公里，走的总路程{c}公里。",
          "distance_state", z, "real", st)
    if abs(p["pos"]) > c:
        answer = f"{x}离家更远：{x}{abs(p['pos'])}公里，{z}{c}公里。"
    elif c > abs(p["pos"]):
        answer = f"{z}离家更远：{z}{c}公里，{x}{abs(p['pos'])}公里。"
    else:
        answer = f"{x}和{z}离家一样远：都是{abs(p['pos'])}公里。"
    s.add("谁离家更远？", answer, "distance_compare", f"{x},{z}", "real", st)
    s.add("她离家多远？", f"{z}离家{c}公里。", "distance_clear_pronoun", z, "real", st)
    s.add("今天天气很好。", f"天气或时间不影响距离；{z}离家{c}公里。", "irrelevant", z, "real", st)
    return s


def distance_ambiguous(rng, i):
    x, y = rng.sample(MALE, 2)
    a = rng.randint(5, 12)
    b = rng.randint(5, 12)
    c = rng.randint(2, 6)
    s = Scene(f"da-{i:02d}", "distance_ambiguous")
    st = {}
    p = person(st, x); p["pos"] = a; p["path"] = a
    q = person(st, y); q["pos"] = -b; q["path"] = b
    s.add(f"{x}向东走{a}公里，{y}向西走{b}公里。",
          f"{x}在{location(p['pos'])}，{y}在{location(q['pos'])}。",
          "distance_state", f"{x},{y}", "real", st)
    s.add("他离家多远？",
          f"‘他’可能指{x}，也可能指{y}；{x}离家{a}公里，{y}离家{b}公里。",
          "distance_ambiguous", f"{x},{y}", "clarify", st)
    s.add(f"那{x}和{y}离家的距离一共是多少？",
          f"{x}和{y}离家的距离一共是{a + b}公里：{a}加{b}等于{a + b}。",
          "distance_sum", f"{x},{y}", "real", st)
    branch = json.loads(json.dumps(st)); branch[x]["pos"] += c; branch[x]["path"] += c
    s.add(f"如果{x}再向东走{c}公里呢？",
          f"如果{x}再向东走{c}公里，{x}离家{a + c}公里；现在还是{a}公里。",
          "distance_hypothetical", x, "conditional", st, branch)
    return s


def distance_control(rng, i):
    x, z = rng.choice(MALE), rng.choice(FEMALE)
    a = rng.randint(6, 12)
    b = rng.randint(1, 3)
    c = rng.randint(3, 8)
    key = i % 2 == 0
    s1 = Scene(f"dx-{i:02d}-base", "distance_control", f"dpair-{i:02d}", "base")
    s2 = Scene(f"dx-{i:02d}-changed", "distance_control", f"dpair-{i:02d}",
               "key" if key else "irrelevant")
    variants = ((s1, a, "今天天气很好。"),
                (s2, a + 1 if key else a, "今天天气很好。" if key else "现在是下午。"))
    for scene, east, fact in variants:
        st = {}
        p = person(st, x); p["pos"] = east - b; p["path"] = east + b
        scene.add(f"{x}从家向东走{east}公里，再向西走{b}公里。",
                  f"{x}现在在{location(p['pos'])}；离家的距离{abs(p['pos'])}公里，走的总路程{p['path']}公里。",
                  "distance_init", x, "real", st)
        q = person(st, z); q["pos"] = -c; q["path"] = c
        scene.add(f"{z}从家向西走{c}公里。",
                  f"{z}现在在{location(q['pos'])}；离家的距离{c}公里，走的总路程{c}公里。",
                  "distance_state", z, "real", st)
        if abs(p["pos"]) > c:
            answer = f"{x}离家更远：{x}{abs(p['pos'])}公里，{z}{c}公里。"
        elif c > abs(p["pos"]):
            answer = f"{z}离家更远：{z}{c}公里，{x}{abs(p['pos'])}公里。"
        else:
            answer = f"{x}和{z}离家一样远：都是{abs(p['pos'])}公里。"
        scene.add("谁离家更远？", answer, "distance_compare", f"{x},{z}", "real", st)
        scene.add(fact, f"天气或时间不影响距离；{z}离家{c}公里。", "irrelevant", z, "real", st)
    return [s1, s2]


def distance_unknown(rng, i):
    x, z = rng.choice(MALE), rng.choice(FEMALE)
    s = Scene(f"du-{i:02d}", "distance_unknown")
    st = {}
    s.add(f"{x}从家出发，走了很久。", f"你没有告诉我{x}走了多少公里、朝哪个方向，我无法确定他离家多远。",
          "distance_unknown_start", x, "unknown_distance", st)
    s.add("他走了多少公里？", "你没有告诉我路程，我无法确定。",
          "distance_unknown_path", x, "unknown_path", st)
    s.add(f"{z}从家向西走。", f"你没有告诉我{z}走了多少公里，我无法确定她离家多远。",
          "distance_unknown_distance", z, "unknown_distance", st)
    return s


def verify_scene(scene):
    messages = scene["messages"]; targets = scene["analysis_targets"]
    if len(messages) % 2:
        raise SystemExit(f"{scene['scene_id']}: odd messages")
    for i, m in enumerate(messages):
        if m["role"] != ("user" if i % 2 == 0 else "assistant"):
            raise SystemExit(f"{scene['scene_id']}: role at {i}")
    users = [m["content"] for m in messages[0::2]]
    assts = [m["content"] for m in messages[1::2]]
    if len(users) != len(assts) or len(targets) != len(users):
        raise SystemExit(f"{scene['scene_id']}: uneven turns")
    if scene.get("expected_turns") not in (None, len(users)):
        raise SystemExit(f"{scene['scene_id']}: expected_turns mismatch")
    st = {}
    last_person = last_female = None
    legs = {}
    for idx, (user, asst, target) in enumerate(zip(users, assts, targets), 1):
        user = canonicalize(user, "distance")
        if target["turn"] != idx:
            raise SystemExit(f"{scene['scene_id']}: turn label")
        branch = None
        m = re.match(r"^(.+?)从家向东走(\d+)公里，再向西走(\d+)公里。$", user)
        if m:
            x, a, b = m.group(1), int(m.group(2)), int(m.group(3))
            p = person(st, x); p["pos"] = a - b; p["path"] = a + b
            legs[x] = [("E", a), ("W", b)]
            expected = f"{x}现在在{location(p['pos'])}；离家的距离{abs(p['pos'])}公里，走的总路程{p['path']}公里。"
            referent, answer_type, event = x, "real", "distance_init"
            last_person = x
            if x in FEMALE: last_female = x
        else:
            m = re.match(r"^后来他又向东走(\d+)公里。$", user)
            if m:
                c = int(m.group(1)); x = last_person
                st[x]["pos"] += c; st[x]["path"] += c
                legs.setdefault(x, []).append(("E", c))
                expected = f"现在在{location(st[x]['pos'])}；离家{abs(st[x]['pos'])}公里，总路程{st[x]['path']}公里。"
                referent, answer_type, event = x, "real", "distance_move"
            else:
                m = re.match(r"^如果他又向西走(\d+)公里呢？$", user)
                if m:
                    d = int(m.group(1)); x = last_person
                    branch = json.loads(json.dumps(st)); branch[x]["pos"] -= d; branch[x]["path"] += d
                    expected = (f"如果向西{d}公里，他在{location(branch[x]['pos'])}；离家{abs(branch[x]['pos'])}公里，"
                                f"总路程{branch[x]['path']}公里；现在还是{location(st[x]['pos'])}。")
                    referent, answer_type, event = x, "conditional", "distance_hypothetical"
                else:
                    m = re.match(r"^不对，第一次是向东走(\d+)公里，不是(\d+)公里。$", user)
                    if m:
                        a2, old = int(m.group(1)), int(m.group(2)); x = last_person
                        legs[x][0] = ("E", a2)
                        pos = sum(v for d, v in legs[x] if d == "E") - sum(v for d, v in legs[x] if d == "W")
                        path = sum(v for _, v in legs[x])
                        st[x]["pos"], st[x]["path"] = pos, path
                        parts = "、".join(f"{'东' if d == 'E' else '西'}{v}" for d, v in legs[x])
                        expected = f"更正后重算：{parts} → {location(pos)}；离家{abs(pos)}公里，总路程{path}公里。"
                        referent, answer_type, event = x, "real", "distance_correction"
                    else:
                        m = re.match(r"^今天天气很好。(.+?)离家多远？$", user)
                        if m:
                            x = m.group(1)
                            expected = f"{x}现在离家{abs(st[x]['pos'])}公里。"
                            referent, answer_type, event = x, "real", "irrelevant"
                        else:
                            m = re.match(r"^小刚从家出发，走了很久。他离家多远？$", user)
                            if m:
                                expected = "你没有告诉我小刚走了多少公里、朝哪个方向，我无法确定。"
                                referent, answer_type, event = "小刚", "unknown_distance", "distance_unknown"
                            else:
                                m = re.match(r"^(.+?)从家向西走(\d+)公里。$", user)
                                if m:
                                    x, c = m.group(1), int(m.group(2))
                                    p = person(st, x); p["pos"] = -c; p["path"] = c
                                    expected = f"{x}现在在{location(p['pos'])}；离家的距离{c}公里，走的总路程{c}公里。"
                                    referent, answer_type, event = x, "real", "distance_state"
                                    last_person = x
                                    if x in FEMALE: last_female = x
                                else:
                                    m = re.match(r"^谁离家更远？$", user)
                                    if m:
                                        people = [k for k, v in st.items() if v["path"]]
                                        a1, b1 = people[0], people[1]
                                        if abs(st[a1]["pos"]) > abs(st[b1]["pos"]):
                                            expected = f"{a1}离家更远：{a1}{abs(st[a1]['pos'])}公里，{b1}{abs(st[b1]['pos'])}公里。"
                                        elif abs(st[a1]["pos"]) < abs(st[b1]["pos"]):
                                            expected = f"{b1}离家更远：{b1}{abs(st[b1]['pos'])}公里，{a1}{abs(st[a1]['pos'])}公里。"
                                        else:
                                            expected = f"{a1}和{b1}离家一样远：都是{abs(st[a1]['pos'])}公里。"
                                        referent, answer_type, event = f"{a1},{b1}", "real", "distance_compare"
                                    else:
                                        m = re.match(r"^她离家多远？$", user)
                                        if m:
                                            expected = f"{last_female}离家{abs(st[last_female]['pos'])}公里。"
                                            referent, answer_type, event = last_female, "real", "distance_clear_pronoun"
                                        else:
                                            m = re.match(r"^今天天气很好。$|^现在是下午。$", user)
                                            if m:
                                                expected = f"天气或时间不影响距离；{last_female}离家{abs(st[last_female]['pos'])}公里。"
                                                referent, answer_type, event = last_female, "real", "irrelevant"
                                            else:
                                                m = re.match(r"^(.+?)向东走(\d+)公里，(.+?)向西走(\d+)公里。$", user)
                                                if m:
                                                    x, a, y, b = m.group(1), int(m.group(2)), m.group(3), int(m.group(4))
                                                    p = person(st, x); p["pos"] = a; p["path"] = a
                                                    q = person(st, y); q["pos"] = -b; q["path"] = b
                                                    expected = f"{x}在{location(p['pos'])}，{y}在{location(q['pos'])}。"
                                                    referent, answer_type, event = f"{x},{y}", "real", "distance_state"
                                                else:
                                                    m = re.match(r"^他离家多远？$", user)
                                                    if m:
                                                        males = [k for k in st if k in MALE]
                                                        left, right = males[0], males[1]
                                                        expected = f"‘他’可能指{left}，也可能指{right}；{left}离家{abs(st[left]['pos'])}公里，{right}离家{abs(st[right]['pos'])}公里。"
                                                        referent, answer_type, event = f"{left},{right}", "clarify", "distance_ambiguous"
                                                    else:
                                                        m = re.match(r"^那(.+?)和(.+?)离家的距离一共是多少？$", user)
                                                        if m:
                                                            x, y = m.group(1), m.group(2)
                                                            expected = f"{x}和{y}离家的距离一共是{abs(st[x]['pos']) + abs(st[y]['pos'])}公里：{abs(st[x]['pos'])}加{abs(st[y]['pos'])}等于{abs(st[x]['pos']) + abs(st[y]['pos'])}。"
                                                            referent, answer_type, event = f"{x},{y}", "real", "distance_sum"
                                                        else:
                                                            m = re.match(r"^如果(.+?)再向东走(\d+)公里呢？$", user)
                                                            if m:
                                                                x, c = m.group(1), int(m.group(2))
                                                                branch = json.loads(json.dumps(st)); branch[x]["pos"] += c; branch[x]["path"] += c
                                                                expected = f"如果{x}再向东走{c}公里，{x}离家{abs(branch[x]['pos'])}公里；现在还是{abs(st[x]['pos'])}公里。"
                                                                referent, answer_type, event = x, "conditional", "distance_hypothetical"
                                                            else:
                                                                m = re.match(r"^(.+?)从家出发，走了很久。$", user)
                                                                if m:
                                                                    x = m.group(1)
                                                                    expected = f"你没有告诉我{x}走了多少公里、朝哪个方向，我无法确定他离家多远。"
                                                                    referent, answer_type, event = x, "unknown_distance", "distance_unknown_start"
                                                                    last_person = x
                                                                else:
                                                                    m = re.match(r"^他走了多少公里？$", user)
                                                                    if m:
                                                                        expected = "你没有告诉我路程，我无法确定。"
                                                                        referent, answer_type, event = last_person, "unknown_path", "distance_unknown_path"
                                                                    else:
                                                                        m = re.match(r"^(.+?)从家向西走。$", user)
                                                                        if m:
                                                                            x = m.group(1)
                                                                            expected = f"你没有告诉我{x}走了多少公里，我无法确定她离家多远。"
                                                                            referent, answer_type, event = x, "unknown_distance", "distance_unknown_distance"
                                                                        else:
                                                                            raise SystemExit(f"{scene['scene_id']}: unsupported {user}")
        if asst != expected:
            raise SystemExit(f"{scene['scene_id']} turn {idx}:\n got {asst}\nwant {expected}")
        if target["event_type"] != event:
            raise SystemExit(f"{scene['scene_id']} turn {idx}: event")
        if target["resolved_referent"] != referent:
            raise SystemExit(f"{scene['scene_id']} turn {idx}: referent")
        if target["answer_type"] != answer_type:
            raise SystemExit(f"{scene['scene_id']} turn {idx}: answer_type")
        if target["state_after"] != st:
            raise SystemExit(f"{scene['scene_id']} turn {idx}: state")
        if event == "distance_hypothetical":
            if target["branch_state"] != branch:
                raise SystemExit(f"{scene['scene_id']} turn {idx}: branch")
        elif target["branch_state"] is not None:
            raise SystemExit(f"{scene['scene_id']} turn {idx}: unexpected branch")


def mutate_number(scene):
    out = json.loads(json.dumps(scene))
    for m in out["messages"]:
        if m["role"] == "user" and re.search(r"\d+", m["content"]):
            m["content"] = re.sub(r"\d+", lambda x: str(int(x.group()) + 1), m["content"], count=1)
            return out
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/state-distance-proto-v1")
    ap.add_argument("--seed", type=int, default=20261222)
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    scenes = []
    for i in range(30):
        scenes.append(distance_multi(random.Random(args.seed + 100 + i), i))
    for i in range(20):
        scenes.append(distance_hypothetical(random.Random(args.seed + 200 + i), i))
        scenes.append(distance_compare(random.Random(args.seed + 300 + i), i))
        scenes.append(distance_ambiguous(random.Random(args.seed + 400 + i), i))
    for i in range(5):
        scenes.extend(distance_control(random.Random(args.seed + 500 + i), i))
    scenes.append(distance_unknown(random.Random(args.seed + 600), 0))

    data = [s.as_dict() for s in scenes]
    canonical_messages = {s["scene_id"]: json.loads(json.dumps(s["messages"])) for s in data}
    rng = random.Random(args.seed + 900)
    pair_mode = {}
    for scene in data:
        pair = scene.get("pair_id") or scene["scene_id"]
        if pair not in pair_mode:
            pair_mode[pair] = "holdout" if rng.random() < 0.25 else "train"
    for scene in data:
        mode = pair_mode[scene.get("pair_id") or scene["scene_id"]]
        for message in scene["messages"]:
            if message["role"] == "user":
                message["content"], _ = paraphrase(message["content"], "distance", rng, mode=mode)
        scene["paraphrase_mode"] = mode
        scene["paraphrase_holdout"] = mode == "holdout"
        verify_scene(scene)

    native = rejected = 0
    for scene in data:
        mut = mutate_number(scene)
        if mut is not None:
            native += 1
            try:
                verify_scene(mut)
            except SystemExit:
                rejected += 1
            else:
                raise SystemExit(f"number mutation accepted: {scene['scene_id']}")
        native += 1
        dc = json.loads(json.dumps(scene)); dc["messages"] = dc["messages"][:-2]; dc["analysis_targets"] = dc["analysis_targets"][:-1]
        try:
            verify_scene(dc)
        except SystemExit:
            rejected += 1
        else:
            raise SystemExit(f"turn drop accepted: {scene['scene_id']}")

    holdout = [s for s in data if s["paraphrase_holdout"]]
    pool = [s for s in data if not s["paraphrase_holdout"]]
    by_kind = {}
    for scene in pool:
        by_kind.setdefault(scene["kind"], []).append(scene)
    dev, train = [], []
    for kind in sorted(by_kind):
        dev.extend(by_kind[kind][:2])
        train.extend(by_kind[kind][2:])
    canonical_holdout = []
    for scene in holdout:
        copy = json.loads(json.dumps(scene))
        copy["messages"] = json.loads(json.dumps(canonical_messages[scene["scene_id"]]))
        copy["variant"] = "paraphrase_holdout_canonical"
        verify_scene(copy)
        canonical_holdout.append(copy)
    out.mkdir(parents=True)
    hashes = {}
    for name, rows in (("train", train), ("dev", dev),
                       ("paraphrase_holdout", holdout),
                       ("paraphrase_holdout_canonical", canonical_holdout)):
        digest = hashlib.sha256()
        with (out / f"{name}.jsonl").open("wb") as fh:
            for scene in rows:
                raw = (json.dumps(scene, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                fh.write(raw)
                digest.update(raw)
        hashes[f"{name}.jsonl"] = digest.hexdigest()
    manifest = {"schema": "state-distance-proto-v1", "status": "prototype-for-review",
                "seed": args.seed, "scenes": len(data),
                "turns": sum(len(s["messages"]) // 2 for s in data),
                "splits": {"train": len(train), "dev": len(dev),
                           "paraphrase_holdout": len(holdout),
                           "paraphrase_holdout_canonical": len(canonical_holdout)},
                "kinds": dict(sorted(Counter(s["kind"] for s in data).items())),
                "tests": {"native_attempts": native, "native_rejected": rejected},
                "file_hashes": hashes}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
