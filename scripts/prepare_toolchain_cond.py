#!/usr/bin/env python3
"""Conditional-branch tool dialogues for the 7.1M elementary model.

Types:
  temp-hotter-weather  read two temperatures, then call weather for the hotter city
  rain-advice          read weather; call temperature only when it rains
  threshold-math       multiply, then add or multiply again depending on the result
  temp-advice          read temperature, then answer with a conditional advice

The user's follow-up wording is the same on both branches, so the model has to
decide from the tool result, not from a keyword in the question.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
OUT = ROOT / "data/toolchain-cond-7m/v1"
PREFIX = "【工具】"
CITIES = ["上海", "北京", "广州", "成都", "杭州", "南京", "武汉", "西安", "天津", "苏州",
          "长沙", "青岛", "大连", "厦门", "昆明", "重庆", "济南", "郑州", "合肥", "福州",
          "石家庄", "哈尔滨", "沈阳", "长春", "南宁", "海口", "珠海", "无锡", "徐州", "烟台",
          "常州", "佛山"]
WEATHERS = ["晴", "多云", "小雨", "大雨", "阴", "雪", "风", "冷", "雷阵雨", "冰雹", "沙尘",
            "阵雨", "中雨", "暴雨", "小雪", "中雪", "大风"]
RAIN = {"小雨", "大雨", "雷阵雨", "阵雨", "中雨", "暴雨"}
KINDS = [("temp-hotter-weather", 40_000), ("rain-advice", 15_000),
         ("threshold-math", 40_000), ("temp-advice", 10_000)]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qhash(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def call(name: str, arguments: dict) -> str:
    return "调用：" + json.dumps({"name": name, "arguments": arguments}, ensure_ascii=False, separators=(",", ":"))


def tool_turn(question: str, name: str, arguments: dict, result: str, answer: str) -> list[dict]:
    return [
        {"role": "user", "content": question},
        {"role": "assistant", "content": call(name, arguments)},
        {"role": "user", "content": f"结果：{result}"},
        {"role": "assistant", "content": answer},
    ]


def make_dialogue(kind: str, rng: random.Random) -> list[dict]:
    if kind == "temp-hotter-weather":
        c1, c2 = rng.sample(CITIES, 2)
        t1, t2 = rng.randint(-30, 45), rng.randint(-30, 45)
        if t1 == t2:
            t2 = t1 + 1 if t1 < 40 else t1 - 1
        messages = tool_turn(f"查{c1}和{c2}的气温。", "get_temperature", {"city": c1}, str(t1), f"{c1}今天{t1}度。")
        messages += tool_turn(f"还有{c2}。", "get_temperature", {"city": c2}, str(t2), f"{c2}今天{t2}度。")
        hotter = c1 if t1 > t2 else c2
        weather = rng.choice(WEATHERS)
        messages += tool_turn("查一下更热那个城市的天气。", "get_weather", {"city": hotter}, weather,
                              f"{hotter}更热，今天是{weather}。")
        return messages
    if kind == "rain-advice":
        city = rng.choice(CITIES)
        weather = rng.choice(WEATHERS)
        first_q = rng.choice([f"{city}今天天气怎么样？", f"今天{city}天气如何？", f"{city}今天的天气是什么？"])
        messages = tool_turn(first_q, "get_weather", {"city": city}, weather, f"{city}今天是{weather}。")
        question = "我出门要注意什么？"
        if weather in RAIN:
            temp = rng.randint(-30, 45)
            messages += tool_turn(question, "get_temperature", {"city": city}, str(temp),
                                  f"{city}下雨，{temp}度，记得带伞。")
        else:
            messages += [{"role": "user", "content": question},
                         {"role": "assistant", "content": f"今天是{weather}，不用带伞。"}]
        return messages
    if kind == "threshold-math":
        a, b = rng.randint(2, 99), rng.randint(2, 99)
        first = a * b
        messages = tool_turn(f"帮我算{a}乘{b}。", "multiply", {"a": a, "b": b}, str(first), f"{a}乘{b}等于{first}。")
        c, d = rng.randint(1, 99), rng.randint(2, 9)
        rule = f"按规则：结果大于等于1000就加{c}，否则乘{d}。"
        if first >= 1000:
            second = first + c
            messages += tool_turn(rule, "add", {"a": first, "b": c}, str(second), f"{first}加{c}等于{second}。")
        else:
            second = first * d
            messages += tool_turn(rule, "multiply", {"a": first, "b": d}, str(second), f"{first}乘{d}等于{second}。")
        return messages
    if kind == "temp-advice":
        city = rng.choice(CITIES)
        temp = rng.randint(-30, 45)
        first_q = rng.choice([f"{city}今天气温多少度？", f"今天{city}气温多少度？", f"{city}今天的气温是多少度？"])
        messages = tool_turn(first_q, "get_temperature", {"city": city}, str(temp), f"{city}今天{temp}度。")
        if temp >= 30:
            advice = "很热，多喝水。"
        elif temp <= 5:
            advice = "很冷，多穿衣服。"
        else:
            advice = "温度正好。"
        messages += [{"role": "user", "content": "要注意什么？"},
                     {"role": "assistant", "content": advice}]
        return messages
    raise ValueError(kind)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261205)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving existing conditional-tool package: {OUT}")
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True)
    handles = {split: (OUT / f"{split}.jsonl").open("w", encoding="utf-8") for split in ("train", "dev", "gen")}
    counts = {kind: {"train": 0, "dev": 0, "gen": 0} for kind, _ in KINDS}
    seen: set[str] = set()
    gen_by_kind: dict[str, list[dict]] = {kind: [] for kind, _ in KINDS}
    for kind, total in KINDS:
        kind_rng = random.Random(args.seed * 1000 + qhash(kind) % 1000)
        for _ in range(total):
            messages = make_dialogue(kind, kind_rng)
            if not messages[0]["content"].startswith(PREFIX):
                messages[0] = {"role": "user", "content": PREFIX + messages[0]["content"]}
            text = "\n".join(m["content"] for m in messages)
            missing = sorted({c for c in text if c not in vocab})
            if missing:
                raise ValueError(f"{kind} uses out-of-vocabulary characters: {missing}")
            if text in seen:
                continue
            seen.add(text)
            bucket = qhash(text) % 20
            split = "gen" if bucket == 0 else "dev" if bucket == 1 else "train"
            row = {"kind": kind, "messages": messages}
            handles[split].write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            counts[kind][split] += 1
            if split == "gen":
                gen_by_kind[kind].append(row)
    for handle in handles.values():
        handle.close()

    eval_rows = []
    for kind, _ in KINDS:
        pool = gen_by_kind[kind]
        random.Random(args.seed + len(kind)).shuffle(pool)
        eval_rows.extend(pool[:25])
    with (OUT / "eval.jsonl").open("w", encoding="utf-8") as fh:
        for row in eval_rows:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    files = {p.name: {"rows": sum(1 for _ in p.open(encoding="utf-8")), "sha256": sha(p.read_bytes())}
             for p in sorted(OUT.glob("*.jsonl"))}
    manifest = {
        "schema": "toolchain-cond-7m-v1", "status": "frozen-before-training", "seed": args.seed,
        "kinds": dict(KINDS), "counts": counts, "unique_dialogues": len(seen),
        "split_policy": "full-dialogue hash % 20: 0 -> gen, 1 -> dev, else train",
        "eval_policy": "25 dialogues per kind sampled from gen",
        "prefix": PREFIX, "files": files,
        "tools": ["add", "multiply", "get_time", "get_weather", "get_temperature"],
        "notes": ["the follow-up user text is identical on both branches",
                  "branch is decided from the tool result, not from a question keyword"],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": counts, "unique": len(seen), "files": {k: v["rows"] for k, v in files.items()}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
