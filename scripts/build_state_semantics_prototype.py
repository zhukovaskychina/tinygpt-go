#!/usr/bin/env python3
"""Build a small, verified multi-turn state-tracking prototype.

The prototype separates:
  - real event updates
  - corrections (recompute from the corrected fact)
  - hypothetical branches (do not commit the real state)
  - insufficient / ambiguous references (ask for clarification)
  - key vs irrelevant counterfactual controls

The assistant answers restate the resolved referent and the updated state, so
the ordinary next-token supervision itself teaches context tracking. Extra
fields are analysis targets, not runtime output.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

NAMES = ["小明", "小红", "小刚", "小丽", "小华", "小强", "小芳", "小军"]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def compare_text(name_a: str, a: int, name_b: str, b: int) -> str:
    if a > b:
        return f"{name_a}比{name_b}多：{name_a}{a}个，{name_b}{b}个。"
    if b > a:
        return f"{name_b}比{name_a}多：{name_b}{b}个，{name_a}{a}个。"
    return f"{name_a}和{name_b}一样多：都是{a}个。"


def build_scene(rng: random.Random, scene_id: str, variant: str, key_delta: int,
                irrelevant: str) -> dict:
    male = ["小明", "小刚"]
    female = ["小红", "小丽"]
    rng.shuffle(male)
    rng.shuffle(female)
    a_name, b_name = male[0], male[1]
    c_name, d_name = female[0], female[1]
    initial = rng.randint(6, 18)
    eaten = rng.randint(1, min(5, initial - 1))
    gift = rng.randint(1, 8)
    corrected = gift + rng.randint(1, 4)
    other_a = rng.randint(2, 15)
    other_b = rng.randint(2, 15)
    if other_a == other_b:
        other_b += 1
    if variant == "key":
        eaten += key_delta
    remaining = initial - eaten
    if_hyp = remaining + gift
    if_corrected = remaining + corrected
    all_gift = remaining + other_b

    messages = []
    targets = []

    def add(user: str, assistant: str, event: str, referent: str, answer_type: str,
            state_after: dict):
        messages.append({"role": "user", "content": user})
        messages.append({"role": "assistant", "content": assistant})
        targets.append({"turn": len(targets) + 1, "event_type": event,
                        "resolved_referent": referent, "answer_type": answer_type,
                        "state_after": state_after})

    state0 = {a_name: initial, c_name: other_b, d_name: 0}
    add(f"{a_name}有{initial}个苹果，吃了{eaten}个。",
        f"{a_name}还剩{remaining}个苹果。",
        "real_update", a_name, "real", {a_name: remaining, c_name: other_b, d_name: 0})
    add(f"如果{c_name}再给{a_name}{gift}个呢？",
        f"如果{c_name}给{a_name}{gift}个，{a_name}就有{if_hyp}个苹果；现在还是{remaining}个。",
        "hypothetical", a_name, "conditional", {a_name: remaining, c_name: other_b, d_name: 0})
    add(f"不对，是{c_name}给{a_name}{corrected}个。",
        f"更正：如果{c_name}给{a_name}{corrected}个，{a_name}就有{if_corrected}个苹果；现在还是{remaining}个。",
        "correction", a_name, "conditional", {a_name: remaining, c_name: other_b, d_name: 0})
    add(f"{b_name}有{other_a}个苹果，{c_name}有{other_b}个苹果。谁多？",
        compare_text(c_name, other_b, b_name, other_a),
        "comparison", f"{b_name},{c_name}", "real", {a_name: remaining, c_name: other_b, d_name: 0})
    add(f"那{a_name}和{c_name}谁多？",
        compare_text(a_name, remaining, c_name, other_b),
        "reference", f"{a_name},{c_name}", "real", {a_name: remaining, c_name: other_b, d_name: 0})
    add(f"如果{c_name}把她的苹果全给{a_name}呢？",
        f"如果{c_name}把{other_b}个苹果全给{a_name}，{a_name}就有{all_gift}个；现在还是{remaining}个。",
        "hypothetical", a_name, "conditional", {a_name: remaining, c_name: other_b, d_name: 0})
    add(f"{irrelevant}{a_name}现在有多少个苹果？",
        f"{a_name}现在有{remaining}个苹果。",
        "irrelevant", a_name, "real", {a_name: remaining, c_name: other_b, d_name: 0})
    clarify = f"我不确定‘他’指谁，请说明是{a_name}、{b_name}、{c_name}还是其他人。"
    add("他有多少个？", clarify,
        "insufficient", "ambiguous", "clarify", {a_name: remaining, c_name: other_b, d_name: 0})

    return {
        "scene_id": scene_id,
        "variant": variant,
        "names": {"initial": a_name, "other_male": b_name, "giver": c_name,
                  "other_female": d_name},
        "numbers": {"initial": initial, "eaten": eaten, "remaining": remaining,
                    "gift": gift, "corrected_gift": corrected,
                    "other_male": other_a, "other_female": other_b},
        "messages": messages,
        "analysis_targets": targets,
        "verified": True,
    }


def verify(scene: dict) -> None:
    m = scene["messages"]
    n = scene["numbers"]
    names = scene["names"]
    a = names["initial"]
    c = names["giver"]
    b = names["other_male"]
    expected = [
        f"{a}还剩{n['remaining']}个苹果。",
        f"如果{c}给{a}{n['gift']}个，{a}就有{n['remaining'] + n['gift']}个苹果；现在还是{n['remaining']}个。",
        f"更正：如果{c}给{a}{n['corrected_gift']}个，{a}就有{n['remaining'] + n['corrected_gift']}个苹果；现在还是{n['remaining']}个。",
        compare_text(c, n["other_female"], b, n["other_male"]),
        compare_text(a, n["remaining"], c, n["other_female"]),
        f"如果{c}把{n['other_female']}个苹果全给{a}，{a}就有{n['remaining'] + n['other_female']}个；现在还是{n['remaining']}个。",
        f"{a}现在有{n['remaining']}个苹果。",
        f"我不确定‘他’指谁，请说明是{a}、{b}、{c}还是其他人。",
    ]
    actual = [m[i]["content"] for i in range(1, len(m), 2)]
    if actual != expected:
        for i, (got, want) in enumerate(zip(actual, expected)):
            if got != want:
                raise SystemExit(f"{scene['scene_id']} turn {i + 1}:\n got {got}\nwant {want}")
    # Hypothetical/correction turns must keep the real state unchanged.
    if scene["analysis_targets"][1]["state_after"][a] != n["remaining"]:
        raise SystemExit(f"{scene['scene_id']}: hypothetical committed real state")
    if scene["analysis_targets"][2]["state_after"][a] != n["remaining"]:
        raise SystemExit(f"{scene['scene_id']}: correction committed real state")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/state-semantics-proto-v1")
    ap.add_argument("--pairs", type=int, default=25, help="key/irrelevant pairs")
    ap.add_argument("--seed", type=int, default=20261218)
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    scenes = []
    for i in range(args.pairs):
        control = "key" if i % 2 == 0 else "irrelevant"
        seed = args.seed + i
        if control == "key":
            base = build_scene(random.Random(seed), f"scene-{i:03d}-key-base",
                               "key", key_delta=0, irrelevant="苹果是红色的。")
            changed = build_scene(random.Random(seed), f"scene-{i:03d}-key-changed",
                                  "key", key_delta=1, irrelevant="苹果是红色的。")
            if base["numbers"]["eaten"] == changed["numbers"]["eaten"]:
                raise SystemExit(f"{i}: key control did not change eaten")
        else:
            base = build_scene(random.Random(seed), f"scene-{i:03d}-irr-base",
                               "irrelevant", key_delta=0, irrelevant="苹果是红色的。")
            changed = build_scene(random.Random(seed), f"scene-{i:03d}-irr-changed",
                                  "irrelevant", key_delta=0, irrelevant="今天天气很好。")
            if base["numbers"] != changed["numbers"]:
                raise SystemExit(f"{i}: irrelevant control changed numbers")
            base_asst = [m["content"] for m in base["messages"] if m["role"] == "assistant"]
            changed_asst = [m["content"] for m in changed["messages"] if m["role"] == "assistant"]
            if base_asst != changed_asst:
                raise SystemExit(f"{i}: irrelevant control changed answers")
        verify(base)
        verify(changed)
        scenes.extend([base, changed])

    out.mkdir(parents=True)
    h = hashlib.sha256()
    with (out / "train.jsonl").open("wb") as fh:
        for scene in scenes:
            raw = (json.dumps(scene, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw)
            h.update(raw)

    event_counts = Counter(t["event_type"] for s in scenes for t in s["analysis_targets"])
    spec = """# 多轮状态语义规范（原型）

## 事件类型

- `real_update`：用户陈述真实发生的事件，状态提交并更新。
- `correction`：用户纠正前文事实；从纠正后的事实重算，不保留旧结果。
- `hypothetical`：用户说“如果……”，只给条件答案；现实状态不变。
- `reference`：代词、省略或“那……”指向前文实体；回答必须带出被解析的对象。
- `irrelevant`：加入与问题无关的事实；答案必须保持不变。
- `insufficient`：指代不明或信息不足；回答要求澄清，不能猜。

## 监督目标

普通 assistant 回复本身承担三件事：带出被解析的指代、给出状态/条件结果、保持现实与假设的区分。`analysis_targets` 是分析字段，不要求运行时输出完整状态表。

## 反事实控制

- 关键事实改变（例如少吃一个苹果）：所有依赖该事实的答案必须改变。
- 无关事实改变（例如苹果颜色、天气）：答案必须完全不变。
- 假设分支不得把现实状态从 3 改成 6；只能回答“如果给了，就有 6 个”。

## 验收

- 指代解析正确率；
- 状态更新/纠正后的重算正确率；
- 假设分支不污染现实状态；
- 无关事实不改变答案；
- 信息不足时要求澄清；
- 给定正确历史与模型自生成历史（错误累积）分别评。
"""
    (out / "spec.md").write_text(spec, encoding="utf-8")
    manifest = {
        "schema": "state-semantics-proto-v1",
        "status": "prototype-for-review",
        "seed": args.seed,
        "pairs": args.pairs,
        "scenes": len(scenes),
        "turns": sum(len(s["messages"]) // 2 for s in scenes),
        "event_types": dict(sorted(event_counts.items())),
        "verification": "all assistant targets recomputed and matched",
        "file_hashes": {"train.jsonl": h.hexdigest()},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print("--- sample scene ---")
    print(json.dumps(scenes[0]["messages"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
