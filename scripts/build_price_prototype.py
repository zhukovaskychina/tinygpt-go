#!/usr/bin/env python3
"""Small price-state prototype: unit price, quantity, total, changes and corrections."""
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

ITEMS = ["苹果", "香蕉", "梨", "橘子", "桃子"]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class Scene:
    def __init__(self, scene_id: str, kind: str, pair_id: str = "", variant: str = ""):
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


def item_state(state, name):
    return state.setdefault(name, {"unit": None, "qty": None, "total": None})


def recompute(state, name):
    it = state[name]
    it["total"] = None if it["unit"] is None or it["qty"] is None else it["unit"] * it["qty"]


def pick(rng, n=1):
    items = ITEMS[:]
    rng.shuffle(items)
    return items[:n]


def price_multi(rng, i):
    x, other = pick(rng, 2)
    p = rng.randint(3, 9)
    q = rng.randint(2, 6)
    p2 = p + rng.randint(1, 3)
    k = rng.randint(1, 4)
    p3 = p2 + rng.randint(1, 2)
    s = Scene(f"pm-{i:02d}", "price_multi")
    st = {}
    it = item_state(st, x); it.update(unit=p, qty=q); recompute(st, x)
    s.add(f"{x}每个{p}元，小明买了{q}个。", f"{x}单价{p}元，买{q}个，总价{p * q}元。",
          "price_init", x, "real", st)
    it["unit"] = p2; recompute(st, x)
    s.add(f"后来每个涨价到{p2}元。", f"涨价后{x}单价{p2}元，{q}个总价{p2 * q}元。",
          "price_change", x, "real", st)
    branch = json.loads(json.dumps(st))
    branch[x]["qty"] = q + k; recompute(branch, x)
    s.add(f"如果再多买{k}个呢？",
          f"如果再多买{k}个，共{q + k}个，按{p2}元算总价{p2 * (q + k)}元；现在还是{q}个、{p2 * q}元。",
          "price_hypothetical", x, "conditional", st, branch)
    it["unit"] = p3; recompute(st, x)
    s.add(f"不对，是涨价到{p3}元。", f"更正：{x}单价{p3}元，{q}个总价{p3 * q}元。",
          "price_correction", x, "real", st)
    s.add(f"{x}是红色的。", f"{x}的颜色或味道不影响价格；{x}现在总价{p3 * q}元。",
          "irrelevant", x, "real", st)
    item_state(st, other)
    s.add(f"{other}每个多少钱？", f"你没有告诉我{other}的单价，我无法确定。",
          "price_unknown", other, "unknown_price", st)
    return s


def price_hypothetical(rng, i):
    x, _ = pick(rng, 2)
    p = rng.randint(3, 9)
    q = rng.randint(2, 6)
    k = rng.randint(1, 4)
    k2 = k + rng.randint(1, 3)
    s = Scene(f"ph-{i:02d}", "price_hypothetical")
    st = {}
    it = item_state(st, x); it.update(unit=p, qty=q); recompute(st, x)
    s.add(f"{x}每个{p}元，小明买了{q}个。", f"{x}单价{p}元，买{q}个，总价{p * q}元。",
          "price_init", x, "real", st)
    branch = json.loads(json.dumps(st)); branch[x]["qty"] = q + k; recompute(branch, x)
    s.add(f"如果再多买{k}个呢？",
          f"如果再多买{k}个，共{q + k}个，按{p}元算总价{p * (q + k)}元；现在还是{q}个、{p * q}元。",
          "price_hypothetical", x, "conditional", st, branch)
    return s


def price_compare(rng, i):
    x, y = pick(rng, 2)
    p, q = rng.randint(3, 9), rng.randint(2, 6)
    r, s2 = rng.randint(3, 9), rng.randint(2, 6)
    if p * q == r * s2:
        s2 += 1
    s = Scene(f"pc-{i:02d}", "price_compare")
    st = {}
    a = item_state(st, x); a.update(unit=p, qty=q); recompute(st, x)
    s.add(f"{x}每个{p}元，买了{q}个。", f"{x}单价{p}元，买{q}个，总价{p * q}元。",
          "price_init", x, "real", st)
    b = item_state(st, y); b.update(unit=r, qty=s2); recompute(st, y)
    s.add(f"{y}每个{r}元，买了{s2}个。", f"{y}单价{r}元，买{s2}个，总价{r * s2}元。",
          "price_init", y, "real", st)
    if p * q > r * s2:
        answer = f"{x}总价更高：{x}{p * q}元，{y}{r * s2}元。"
    elif p * q < r * s2:
        answer = f"{y}总价更高：{y}{r * s2}元，{x}{p * q}元。"
    else:
        answer = f"{x}和{y}总价一样高：都是{p * q}元。"
    s.add("哪种总价更高？", answer, "price_compare", f"{x},{y}", "real", st)
    s.add("它的单价是多少？", f"{y}的单价是{r}元。", "price_clear_pronoun", y, "real", st)
    s.add("今天天气很好。", f"天气不影响价格；{y}单价{r}元。", "irrelevant", y, "real", st)
    return s


def price_ambiguous(rng, i):
    x, y = pick(rng, 2)
    p, r = rng.randint(3, 9), rng.randint(3, 9)
    q, s2 = rng.randint(2, 6), rng.randint(2, 6)
    s = Scene(f"pa-{i:02d}", "price_ambiguous")
    st = {}
    a = item_state(st, x); a["unit"] = p
    b = item_state(st, y); b["unit"] = r
    s.add(f"{x}每个{p}元，{y}每个{r}元。", f"{x}单价{p}元，{y}单价{r}元。",
          "price_state", f"{x},{y}", "real", st)
    s.add("它多少钱？", f"‘它’可能指{x}，也可能指{y}；{x}{p}元，{y}{r}元。",
          "price_ambiguous", f"{x},{y}", "clarify", st)
    a["qty"] = q; recompute(st, x)
    s.add(f"那{x}买{q}个要多少钱？", f"{x}买{q}个，单价{p}元，总价{p * q}元。",
          "price_qty_total", x, "real", st)
    b["qty"] = s2; recompute(st, y)
    s.add(f"{y}买{s2}个呢？", f"{y}买{s2}个，单价{r}元，总价{r * s2}元。",
          "price_qty_total", y, "real", st)
    return s


def price_control(rng, i):
    x, y = pick(rng, 2)
    p, q = rng.randint(3, 8), rng.randint(2, 6)
    r, s2 = rng.randint(3, 8), rng.randint(2, 6)
    key = i % 2 == 0
    a = Scene(f"px-{i:02d}-base", "price_control", f"ppair-{i:02d}", "base")
    b = Scene(f"px-{i:02d}-changed", "price_control", f"ppair-{i:02d}",
              "key" if key else "irrelevant")
    variants = ((a, p, "苹果是红色的。"), (b, p + 1 if key else p, "苹果是红色的。" if key else "今天天气很好。"))
    for scene, price, color in variants:
        st = {}
        u = item_state(st, x); u.update(unit=price, qty=q); recompute(st, x)
        scene.add(f"{x}每个{price}元，买了{q}个。", f"{x}单价{price}元，买{q}个，总价{price * q}元。",
                  "price_init", x, "real", st)
        v = item_state(st, y); v.update(unit=r, qty=s2); recompute(st, y)
        scene.add(f"{y}每个{r}元，买了{s2}个。", f"{y}单价{r}元，买{s2}个，总价{r * s2}元。",
                  "price_init", y, "real", st)
        if price * q > r * s2:
            answer = f"{x}总价更高：{x}{price * q}元，{y}{r * s2}元。"
        elif price * q < r * s2:
            answer = f"{y}总价更高：{y}{r * s2}元，{x}{price * q}元。"
        else:
            answer = f"{x}和{y}总价一样高：都是{price * q}元。"
        scene.add("哪种总价更高？", answer, "price_compare", f"{x},{y}", "real", st)
        fact = "红色的" if scene.variant in ("base", "key") else "甜的"
        scene.add(f"{x}是{fact}。", f"{x}的颜色或味道不影响价格；{x}现在总价{price * q}元。",
                  "irrelevant", x, "real", st)
    return [a, b]


def price_unknown(rng, i):
    x, y = pick(rng, 2)
    p = rng.randint(3, 9)
    s = Scene(f"pu-{i:02d}", "price_unknown")
    st = {}
    item_state(st, x)["unit"] = p
    s.add(f"{x}每个{p}元。", f"{x}单价{p}元；数量未知，总价无法确定。",
          "price_unit_only", x, "unknown_total", st)
    s.add("小明买了几个？", "你没有告诉我数量，我无法确定。",
          "price_unknown_qty", x, "unknown_quantity", st)
    item_state(st, y)
    s.add(f"{y}每个多少钱？", f"你没有告诉我{y}的单价，我无法确定。",
          "price_unknown", y, "unknown_price", st)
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
        raise SystemExit(f"{scene['scene_id']}: expected_turns")
    st = {}
    last_item = None
    for idx, (user, asst, target) in enumerate(zip(users, assts, targets), 1):
        user = canonicalize(user, "price")
        if target["turn"] != idx:
            raise SystemExit(f"{scene['scene_id']}: turn label")
        branch_state = None
        m = re.match(r"^(.+?)每个(\d+)元，(?:小明)?买了(\d+)个。$", user)
        if m:
            x, p, q = m.group(1), int(m.group(2)), int(m.group(3))
            it = item_state(st, x); it.update(unit=p, qty=q); recompute(st, x)
            expected = f"{x}单价{p}元，买{q}个，总价{p * q}元。"
            referent, answer_type, event = x, "real", "price_init"
            last_item = x
        else:
            m = re.match(r"^后来每个涨价到(\d+)元。$", user)
            if m:
                p2 = int(m.group(1)); x = last_item
                st[x]["unit"] = p2; recompute(st, x)
                expected = f"涨价后{x}单价{p2}元，{st[x]['qty']}个总价{p2 * st[x]['qty']}元。"
                referent, answer_type, event = x, "real", "price_change"
            else:
                m = re.match(r"^如果再多买(\d+)个呢？$", user)
                if m:
                    k = int(m.group(1)); x = last_item
                    branch = json.loads(json.dumps(st)); branch[x]["qty"] += k; recompute(branch, x)
                    branch_state = branch
                    expected = (f"如果再多买{k}个，共{branch[x]['qty']}个，按{st[x]['unit']}元算总价{branch[x]['total']}元；"
                                f"现在还是{st[x]['qty']}个、{st[x]['total']}元。")
                    referent, answer_type, event = x, "conditional", "price_hypothetical"
                else:
                    m = re.match(r"^不对，是涨价到(\d+)元。$", user)
                    if m:
                        p3 = int(m.group(1)); x = last_item
                        st[x]["unit"] = p3; recompute(st, x)
                        expected = f"更正：{x}单价{p3}元，{st[x]['qty']}个总价{p3 * st[x]['qty']}元。"
                        referent, answer_type, event = x, "real", "price_correction"
                    else:
                        m = re.match(r"^(.+?)是(?:红色的|甜的)。$", user)
                        if m:
                            x = m.group(1); last_item = x
                            expected = f"{x}的颜色或味道不影响价格；{x}现在总价{st[x]['total']}元。"
                            referent, answer_type, event = x, "real", "irrelevant"
                        else:
                            m = re.match(r"^(.+?)每个多少钱？$", user)
                            if m:
                                x = m.group(1); item_state(st, x)
                                if st[x]["unit"] is not None:
                                    expected = f"{x}每个{st[x]['unit']}元。"
                                    referent, answer_type, event = x, "real", "price_known_quote"
                                else:
                                    expected = f"你没有告诉我{x}的单价，我无法确定。"
                                    referent, answer_type, event = x, "unknown_price", "price_unknown"
                            else:
                                m = re.match(r"^(.+?)每个(\d+)元，(.+?)每个(\d+)元。$", user)
                                if m:
                                    x, p, y, r = m.group(1), int(m.group(2)), m.group(3), int(m.group(4))
                                    item_state(st, x)["unit"] = p; item_state(st, y)["unit"] = r
                                    expected = f"{x}单价{p}元，{y}单价{r}元。"
                                    referent, answer_type, event = f"{x},{y}", "real", "price_state"
                                    last_item = y
                                else:
                                    m = re.match(r"^它多少钱？$", user)
                                    if m:
                                        expected = f"‘它’可能指{list(st)[0]}，也可能指{list(st)[1]}；{list(st)[0]}{st[list(st)[0]]['unit']}元，{list(st)[1]}{st[list(st)[1]]['unit']}元。"
                                        referent, answer_type, event = ",".join(list(st)[:2]), "clarify", "price_ambiguous"
                                    else:
                                        m = re.match(r"^那(.+?)买(\d+)个要多少钱？$", user)
                                        if m:
                                            x, q = m.group(1), int(m.group(2)); st[x]["qty"] = q; recompute(st, x)
                                            expected = f"{x}买{q}个，单价{st[x]['unit']}元，总价{st[x]['total']}元。"
                                            referent, answer_type, event = x, "real", "price_qty_total"
                                        else:
                                            m = re.match(r"^(.+?)买(\d+)个呢？$", user)
                                            if m:
                                                x, q = m.group(1), int(m.group(2)); st[x]["qty"] = q; recompute(st, x)
                                                expected = f"{x}买{q}个，单价{st[x]['unit']}元，总价{st[x]['total']}元。"
                                                referent, answer_type, event = x, "real", "price_qty_total"
                                            else:
                                                m = re.match(r"^(.+?)每个(\d+)元。$", user)
                                                if m:
                                                    x, p = m.group(1), int(m.group(2)); item_state(st, x)["unit"] = p
                                                    last_item = x
                                                    expected = f"{x}单价{p}元；数量未知，总价无法确定。"
                                                    referent, answer_type, event = x, "unknown_total", "price_unit_only"
                                                else:
                                                    m = re.match(r"^小明买了几个？$", user)
                                                    if m:
                                                        expected = "你没有告诉我数量，我无法确定。"
                                                        referent, answer_type, event = last_item, "unknown_quantity", "price_unknown_qty"
                                                    else:
                                                        m = re.match(r"^哪种总价更高？$", user)
                                                        if m:
                                                            items = [k for k, v in st.items() if v["total"] is not None]
                                                            a, b = items[0], items[1]
                                                            if st[a]["total"] > st[b]["total"]:
                                                                expected = f"{a}总价更高：{a}{st[a]['total']}元，{b}{st[b]['total']}元。"
                                                            elif st[a]["total"] < st[b]["total"]:
                                                                expected = f"{b}总价更高：{b}{st[b]['total']}元，{a}{st[a]['total']}元。"
                                                            else:
                                                                expected = f"{a}和{b}总价一样高：都是{st[a]['total']}元。"
                                                            referent, answer_type, event = f"{a},{b}", "real", "price_compare"
                                                        else:
                                                            m = re.match(r"^它的单价是多少？$", user)
                                                            if m:
                                                                if st[last_item]["unit"] is None:
                                                                    expected = f"你没有告诉我{last_item}的单价，我无法确定。"
                                                                    referent, answer_type, event = last_item, "unknown_price", "price_unknown"
                                                                else:
                                                                    expected = f"{last_item}的单价是{st[last_item]['unit']}元。"
                                                                    referent, answer_type, event = last_item, "real", "price_clear_pronoun"
                                                            else:
                                                                m = re.match(r"^今天天气很好。$", user)
                                                                if m:
                                                                    expected = f"天气不影响价格；{last_item}单价{st[last_item]['unit']}元。"
                                                                    referent, answer_type, event = last_item, "real", "irrelevant"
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
        if event == "price_hypothetical":
            if target["branch_state"] != branch_state:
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
    ap.add_argument("--out", default="data/state-price-proto-v1")
    ap.add_argument("--seed", type=int, default=20261221)
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    scenes = []
    for i in range(30):
        scenes.append(price_multi(random.Random(args.seed + 100 + i), i))
    for i in range(20):
        scenes.append(price_hypothetical(random.Random(args.seed + 200 + i), i))
        scenes.append(price_compare(random.Random(args.seed + 300 + i), i))
        scenes.append(price_ambiguous(random.Random(args.seed + 400 + i), i))
    for i in range(5):
        scenes.extend(price_control(random.Random(args.seed + 500 + i), i))
    scenes.append(price_unknown(random.Random(args.seed + 600), 0))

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
                message["content"], _ = paraphrase(message["content"], "price", rng, mode=mode)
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
    manifest = {"schema": "state-price-proto-v1", "status": "prototype-for-review",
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
