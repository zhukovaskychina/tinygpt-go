#!/usr/bin/env python3
"""Function-calling trajectories for a small fixed tool set.

Trajectory shape (two ordinary user/assistant pairs, no encoder change):

  user:      帮我算一下12加34。
  assistant: 调用：{"name":"add","arguments":{"a":12,"b":34}}
  user:      结果：46
  assistant: 12加34等于46。

Also generates no-call cases, weather/time lookups whose final answer must quote
the returned value, and tool-error recovery cases. The host, not the model, owns
tool selection validation and execution. Splits are stratified per kind.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
OUT = ROOT / "data/brute-force/v1/tools"

CITIES = ["上海", "北京", "广州", "成都", "杭州", "南京", "武汉", "西安", "天津", "苏州"]
BAD_CITIES = ["火星", "海底", "山上", "月球", "云端", "外面", "地下", "天上", "河里", "树上", "书里", "梦里", "天边", "远方", "窗前", "门外"]
WEATHERS = ["晴", "多云", "小雨", "大雨", "阴", "雪", "风", "冷"]
TIMES = [f"{period}{hour}点{minute}" if minute else f"{period}{hour}点"
         for period in ("上午", "中午", "下午", "晚上")
         for hour in range(1, 13)
         for minute in ("", "10分", "15分", "30分", "45分")]

NO_CALL = [
    ("你叫什么名字？", "我叫乌拉尔的野兔，读小学三年级。"),
    ("你读几年级？", "我读小学三年级。"),
    ("你住在哪里？", "我住在上海。"),
    ("你爸爸叫什么？", "我爸爸叫zhukovasky。"),
    ("你喜欢什么？", "我喜欢读书和画画。"),
    ("你几岁了？", "我上小学三年级。"),
    ("你会做什么？", "我会算数、读故事，还会写短作文。"),
    ("你是机器人吗？", "我是陪你学习的小模型。"),
    ("今天学什么？", "今天可以学算术和读故事。"),
    ("你吃饭了吗？", "我不吃饭，我只会陪你学习。"),
    ("你最好的朋友是谁？", "我最好的朋友是班里的小同学。"),
    ("你喜欢上学吗？", "我喜欢上学，也喜欢和你一起学习。"),
    ("你住在哪个城市？", "我住在上海。"),
    ("你叫什么？", "我叫乌拉尔的野兔。"),
    ("你上几年级？", "我读小学三年级。"),
    ("你爸爸是谁？", "我爸爸叫zhukovasky。"),
    ("你多大了？", "我读小学三年级。"),
    ("你有什么爱好？", "我喜欢读书和画画。"),
    ("你能帮我吗？", "可以，我能帮你算数和读题。"),
    ("你是谁？", "我叫乌拉尔的野兔，读小学三年级。"),
    ("你认识我吗？", "我还不认识你，我们可以一起学习。"),
    ("你会唱歌吗？", "我不会唱歌，我会陪你读书。"),
    ("你喜欢数学吗？", "我喜欢数学，也喜欢语文。"),
    ("你能写作文吗？", "可以，我会写短作文。"),
    ("你会画画吗？", "我会画简单的画。"),
    ("你住在学校吗？", "我住在上海。"),
    ("你有朋友吗？", "有，我有班里的好朋友。"),
    ("你喜欢读书吗？", "喜欢，我每天都在读书。"),
    ("你会讲故事吗？", "会，我会讲小故事。"),
    ("你怕黑吗？", "我不怕黑。"),
    ("你喜欢下雨吗？", "我喜欢小雨。"),
    ("你会数数吗？", "会，我会数到很大。"),
    ("你能记住我吗？", "我会记住和你一起学习。"),
    ("你每天做什么？", "我每天读书、算数和写字。"),
    ("你喜欢吃什么？", "我不吃东西。"),
    ("你住在哪里呀？", "我住在上海。"),
    ("你妈妈叫什么？", "我没有妈妈的信息。"),
    ("你几岁？", "我读小学三年级。"),
]

KINDS = [("add", 90_000), ("mul", 60_000), ("time", 40_000), ("weather", 60_000),
         ("no-call", 30_000), ("error", 20_000)]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qhash(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def call(name: str, arguments: dict) -> str:
    body = json.dumps({"name": name, "arguments": arguments}, ensure_ascii=False, separators=(",", ":"))
    return f"调用：{body}"


def make_case(kind: str, rng: random.Random) -> tuple[list[dict], dict]:
    if kind in ("add", "mul"):
        a = rng.randint(0, 999) if kind == "add" else rng.randint(1, 99)
        b = rng.randint(0, 999) if kind == "add" else rng.randint(1, 99)
        word = "加" if kind == "add" else "乘"
        question = rng.choice([f"帮我算一下{a}{word}{b}。", f"{a}{word}{b}等于多少？", f"请计算{a}{word}{b}。"])
        result = a + b if kind == "add" else a * b
        final = f"{a}{word}{b}等于{result}。"
        messages = [{"role": "user", "content": question},
                    {"role": "assistant", "content": call(kind, {"a": a, "b": b})},
                    {"role": "user", "content": f"结果：{result}"},
                    {"role": "assistant", "content": final}]
        return messages, {"tool": kind, "arguments": {"a": a, "b": b}, "result": str(result),
                          "expected_call": True, "question": question, "answer": final}
    if kind == "time":
        question = rng.choice(["现在几点了？", "现在是什么时间？", "请告诉我现在几点。", "现在的时间是多少？"])
        result = rng.choice(TIMES)
        final = f"现在是{result}。"
        messages = [{"role": "user", "content": question},
                    {"role": "assistant", "content": call("get_time", {})},
                    {"role": "user", "content": f"结果：{result}"},
                    {"role": "assistant", "content": final}]
        return messages, {"tool": "get_time", "arguments": {}, "result": result,
                          "expected_call": True, "question": question, "answer": final}
    if kind == "weather":
        city = rng.choice(CITIES)
        weather = rng.choice(WEATHERS)
        question = rng.choice([f"{city}今天天气怎么样？", f"今天{city}天气如何？",
                               f"{city}的天气怎么样？", f"今天{city}是什么天气？"])
        final = f"{city}今天是{weather}。"
        messages = [{"role": "user", "content": question},
                    {"role": "assistant", "content": call("get_weather", {"city": city})},
                    {"role": "user", "content": f"结果：{weather}"},
                    {"role": "assistant", "content": final}]
        return messages, {"tool": "get_weather", "arguments": {"city": city}, "result": weather,
                          "expected_call": True, "question": question, "answer": final}
    if kind == "error":
        city = rng.choice(BAD_CITIES)
        question = rng.choice([f"{city}今天天气怎么样？", f"今天{city}天气如何？"])
        result = "错误：城市不对"
        final = f"我查不到{city}的天气。"
        messages = [{"role": "user", "content": question},
                    {"role": "assistant", "content": call("get_weather", {"city": city})},
                    {"role": "user", "content": f"结果：{result}"},
                    {"role": "assistant", "content": final}]
        return messages, {"tool": "get_weather", "arguments": {"city": city}, "result": result,
                          "expected_call": True, "error": True, "question": question, "answer": final}
    if kind == "no-call":
        question, final = rng.choice(NO_CALL)
        messages = [{"role": "user", "content": question},
                    {"role": "assistant", "content": final}]
        return messages, {"tool": "", "arguments": {}, "result": "", "expected_call": False,
                          "question": question, "answer": final}
    raise ValueError(kind)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--dev-rate", type=float, default=0.05)
    ap.add_argument("--scale", type=float, default=1.0)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving existing tools family: {OUT}")
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8"))
    rng = random.Random(args.seed)

    for kind, _ in KINDS:
        for _ in range(200):
            messages, _ = make_case(kind, rng)
            text = "".join(m["content"] for m in messages)
            missing = sorted({c for c in text if "一" <= c <= "鿿" and c not in vocab})
            if missing:
                raise ValueError(f"{kind} uses out-of-vocabulary characters: {missing}")

    OUT.mkdir(parents=True)
    handles = {split: (OUT / f"{split}.direct.jsonl").open("w", encoding="utf-8") for split in ("train", "dev")}
    counts = {kind: {"train": 0, "dev": 0} for kind, _ in KINDS}
    seen: set[int] = set()
    for kind_index, (kind, base) in enumerate(KINDS):
        kind_seed = args.seed * 1000 + kind_index
        count = int(base * args.scale)
        hashes: set[int] = set()
        probe = random.Random(kind_seed)
        for _ in range(count):
            _, meta = make_case(kind, probe)
            hashes.add(qhash(meta["question"] + "\x00" + meta["result"] + "\x00" + meta["answer"]))
        dev_keys = set(sorted(hashes)[::max(1, round(1 / args.dev_rate))])
        writer = random.Random(kind_seed)
        for _ in range(count):
            messages, meta = make_case(kind, writer)
            h = qhash(meta["question"] + "\x00" + meta["result"] + "\x00" + meta["answer"])
            split = "dev" if h in dev_keys else "train"
            seen.add(h)
            row = {
                "id": f"tools-{h:016x}", "task": f"tools-{kind}", "category": f"tools-{kind}",
                "difficulty": kind, "question": meta["question"], "answer": meta["answer"],
                "group": f"tools-{h:016x}", "scene_group": f"tools-{h:016x}",
                "source": "project-original", "source_version": "brute-force-tools-v1",
                "license": "project-original; generated for the function-calling curriculum",
                "tool": meta["tool"], "arguments": meta["arguments"], "result": meta["result"],
                "expected_call": meta["expected_call"], "expected_error": meta.get("error", False),
                "messages": messages,
            }
            counts[kind][split] += 1
            handles[split].write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    for handle in handles.values():
        handle.close()

    files = {path.name: {"rows": sum(1 for _ in path.open(encoding="utf-8")), "sha256": sha(path.read_bytes())}
             for path in sorted(OUT.glob("*.jsonl"))}
    manifest = {
        "schema": "brute-force-tools-v1",
        "status": "frozen-before-training",
        "seed": args.seed, "dev_rate": args.dev_rate, "kinds": dict(KINDS),
        "counts": counts, "unique_trajectories": len(seen), "files": files,
        "tools": {
            "add": {"arguments": {"a": "integer", "b": "integer"}},
            "multiply": {"arguments": {"a": "integer", "b": "integer"}},
            "get_time": {"arguments": {}},
            "get_weather": {"arguments": {"city": "上海|北京|广州|成都|杭州|南京|武汉|西安|天津|苏州"}},
        },
        "format": "user question; assistant '调用：<json>'; user '结果：<value>'; assistant final answer. No-call rows have two messages.",
        "host_contract": "the host parses and validates the call, executes the real tool, appends the result; the model never executes tools",
        "split_policy": "stratified per kind: every 20th distinct trajectory key goes to dev",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": counts, "unique": len(seen), "files": files}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
