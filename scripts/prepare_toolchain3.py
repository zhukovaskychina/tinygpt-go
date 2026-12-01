#!/usr/bin/env python3
"""Three-tool-call dialogues for the 7.1M elementary model.

Types:
  three-math        multiply -> add -> multiply
  temp-sum          temperature A -> temperature B -> add the two values
  fact-gather       temperature -> weather -> time -> one combined answer
  error-recover-two bad city error -> weather A -> weather B -> combined answer
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
OUT = ROOT / "data/toolchain3-7m/v1"
PREFIX = "【工具】"
CITIES = ["上海", "北京", "广州", "成都", "杭州", "南京", "武汉", "西安", "天津", "苏州",
          "长沙", "青岛", "大连", "厦门", "昆明", "重庆", "济南", "郑州", "合肥", "福州"]
BAD_CITIES = ["森林", "沙漠", "海边", "火星", "海底", "山上", "地下", "天上", "河边", "桥下"]
WEATHERS = ["晴", "多云", "小雨", "大雨", "阴", "雪", "风", "冷", "雷阵雨", "冰雹", "沙尘"]
TIMES = ["上午8点30分", "下午3点", "晚上7点", "中午12点", "凌晨2点", "傍晚6点"]
KINDS = [("three-math", 30_000), ("temp-sum", 30_000),
         ("fact-gather", 30_000), ("error-recover-two", 10_000)]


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
    if kind == "three-math":
        a, b = rng.randint(2, 99), rng.randint(2, 99)
        first = a * b
        messages = tool_turn(f"帮我算{a}乘{b}。", "multiply", {"a": a, "b": b}, str(first), f"{a}乘{b}等于{first}。")
        c = rng.randint(1, 99)
        second = first + c
        messages += tool_turn(f"再加{c}呢？", "add", {"a": first, "b": c}, str(second), f"{first}加{c}等于{second}。")
        d = rng.randint(2, 9)
        third = second * d
        messages += tool_turn(f"再乘{d}呢？", "multiply", {"a": second, "b": d}, str(third), f"{second}乘{d}等于{third}。")
        return messages
    if kind == "temp-sum":
        c1, c2 = rng.sample(CITIES, 2)
        t1, t2 = rng.randint(-10, 40), rng.randint(-10, 40)
        messages = tool_turn(f"{c1}今天气温多少度？", "get_temperature", {"city": c1}, str(t1), f"{c1}今天{t1}度。")
        messages += tool_turn(f"那{c2}呢？", "get_temperature", {"city": c2}, str(t2), f"{c2}今天{t2}度。")
        total = t1 + t2
        messages += tool_turn("两个气温加起来是多少？", "add", {"a": t1, "b": t2}, str(total), f"{t1}加{t2}等于{total}度。")
        return messages
    if kind == "fact-gather":
        city = rng.choice(CITIES)
        temp = rng.randint(-10, 40)
        weather = rng.choice(WEATHERS)
        time = rng.choice(TIMES)
        messages = tool_turn(f"{city}今天气温多少度？", "get_temperature", {"city": city}, str(temp), f"{city}今天{temp}度。")
        messages += tool_turn(f"{city}今天天气怎么样？", "get_weather", {"city": city}, weather, f"{city}今天是{weather}。")
        messages += tool_turn("现在是什么时间？", "get_time", {}, time, f"{city}现在{temp}度，{weather}，现在是{time}。")
        return messages
    if kind == "error-recover-two":
        bad = rng.choice(BAD_CITIES)
        c1, c2 = rng.sample(CITIES, 2)
        w1, w2 = rng.choice(WEATHERS), rng.choice(WEATHERS)
        messages = tool_turn(f"{bad}今天天气怎么样？", "get_weather", {"city": bad}, "错误：城市不对", f"我查不到{bad}的天气。")
        messages += tool_turn(f"那{c1}呢？", "get_weather", {"city": c1}, w1, f"{c1}今天是{w1}。")
        messages += tool_turn(f"那{c2}呢？", "get_weather", {"city": c2}, w2, f"{c1}是{w1}，{c2}是{w2}。")
        return messages
    raise ValueError(kind)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261204)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving existing three-tool package: {OUT}")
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
        "schema": "toolchain3-7m-v1", "status": "frozen-before-training", "seed": args.seed,
        "kinds": dict(KINDS), "counts": counts, "unique_dialogues": len(seen),
        "split_policy": "full-dialogue hash % 20: 0 -> gen, 1 -> dev, else train",
        "eval_policy": "25 dialogues per kind sampled from gen",
        "prefix": PREFIX, "files": files,
        "tools": ["add", "multiply", "get_time", "get_weather", "get_temperature"],
        "notes": ["three tool calls per dialogue", "the last answer combines earlier results"],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": counts, "unique": len(seen), "files": {k: v["rows"] for k, v in files.items()}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
