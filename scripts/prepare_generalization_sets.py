#!/usr/bin/env python3
"""Freeze per-capability generalization sets for the 7.1M model.

Math and tools are generated on held-out ranges and unseen templates; reasoning
uses the official-story holdout plus reasoning-v4 test; chat and essay come from
the 5% split that was excluded from mixed-7m train.
"""
from __future__ import annotations

import glob
import hashlib
import json
import random
from math import gcd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
MIXED = ROOT / "data/mixed-7m/v1"
OUT = ROOT / "data/generalization-7m/v1"
PREFIX = {"math": "【解题】", "reasoning": "【推理】", "chat": "【对话】",
          "essay": "【作文】", "tools": "【工具】"}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def frac_text(a: int, b: int) -> str:
    g = gcd(abs(a), b) or 1
    a //= g; b //= g
    return str(a) if b == 1 else f"{b}分之{a}"


def fmt3(x: int) -> str:
    s = f"{x // 1000}.{x % 1000:03d}".rstrip("0").rstrip(".")
    return s


def gen_math(level: str, rng: random.Random) -> tuple[str, str, dict]:
    if level == "add-4d":
        a, b = rng.randint(1000, 9999), rng.randint(1000, 9999)
        return f"请计算{a}加{b}。", str(a + b), {"a": a, "b": b}
    if level == "mul-3x2":
        a, b = rng.randint(100, 999), rng.randint(10, 99)
        return f"请计算{a}乘{b}。", str(a * b), {"a": a, "b": b}
    if level == "div-3d":
        b, q = rng.randint(2, 9), rng.randint(100, 999)
        return f"请计算{b * q}除以{b}。", str(q), {"a": b * q, "b": b}
    if level == "decimal-3dp":
        a, b = rng.randint(1, 99999), rng.randint(1, 99999)
        return f"请计算{fmt3(a)}加{fmt3(b)}。", fmt3(a + b), {"a": a, "b": b}
    if level == "fraction-large":
        d = rng.randint(21, 99)
        a, b = rng.randint(1, 3 * d), rng.randint(1, 3 * d)
        return f"请计算{d}分之{a}加{d}分之{b}。", frac_text(a + b, d), {"a": a, "b": b, "d": d}
    if level == "equation-large":
        x, a = rng.randint(100, 999), rng.randint(100, 999)
        return f"请解方程。x加{a}等于{x + a}，求x。", f"x={x}", {"x": x, "a": a}
    if level == "geometry-large":
        a, b = rng.randint(1000, 9999), rng.randint(1000, 9999)
        return f"长方形长{a}宽{b}，面积是多少？", str(a * b), {"a": a, "b": b}
    if level == "parallelogram-large":
        a, b = rng.randint(1000, 9999), rng.randint(1000, 9999)
        return f"平行四边形底{a}高{b}，面积是多少？", str(a * b), {"a": a, "b": b}
    if level == "word-book":
        a, b = rng.randint(10, 999), rng.randint(2, 99)
        return f"小明有一本{a}元的书，买了{b}本，一共多少元？", str(a * b), {"a": a, "b": b}
    if level == "word-reading":
        a = rng.randint(100, 999)
        b = rng.randint(1, a - 1)
        return f"一本书{a}页，已经读了{b}页，还剩多少页？", str(a - b), {"a": a, "b": b}
    if level == "compare-7d":
        a, b = rng.randint(1, 9_999_999), rng.randint(1, 9_999_999)
        ans = "大于" if a > b else "小于" if a < b else "等于"
        return f"请比较{a}和{b}的大小。", ans, {"a": a, "b": b}
    if level == "paraphrase-add":
        a, b = rng.randint(100, 9999), rng.randint(100, 9999)
        q = rng.choice([f"请计算{a}加{b}的和。", f"把{a}和{b}加起来是多少？"])
        return q, str(a + b), {"a": a, "b": b}
    if level == "equation-paraphrase":
        x, a = rng.randint(100, 999), rng.randint(100, 999)
        return f"x加{a}等于{x + a}，x是多少？", f"x={x}", {"x": x, "a": a}
    raise ValueError(level)


MATH_LEVELS = ["add-4d", "mul-3x2", "div-3d", "decimal-3dp", "fraction-large",
               "equation-large", "geometry-large", "parallelogram-large",
               "word-book", "word-reading", "compare-7d", "paraphrase-add", "equation-paraphrase"]


def tool_call(name: str, args: dict) -> str:
    return "调用：" + json.dumps({"name": name, "arguments": args}, ensure_ascii=False, separators=(",", ":"))


def gen_tool(level: str, rng: random.Random) -> dict:
    if level in ("add-large", "mul-large"):
        if level == "add-large":
            a, b = rng.randint(1000, 9999), rng.randint(1000, 9999)
            result = a + b; name = "add"
        else:
            a, b = rng.randint(100, 999), rng.randint(100, 999)
            result = a * b; name = "multiply"
        question = f"帮我算一下{a}加{b}。" if level == "add-large" else f"帮我算一下{a}乘{b}。"
        final = f"{a}{'加' if level == 'add-large' else '乘'}{b}等于{result}。"
        return {"tool": name, "arguments": {"a": a, "b": b}, "result": str(result),
                "messages": [{"role": "user", "content": question},
                             {"role": "assistant", "content": tool_call(name, {"a": a, "b": b})},
                             {"role": "user", "content": f"结果：{result}"},
                             {"role": "assistant", "content": final}]}
    if level == "weather-unseen":
        city = rng.choice(["长沙", "青岛", "大连", "厦门", "昆明"])
        weather = rng.choice(["晴", "多云", "小雨", "大雨", "阴", "雪", "风", "冷"])
        question = f"{city}今天天气怎么样？"
        return {"tool": "get_weather", "arguments": {"city": city}, "result": weather,
                "messages": [{"role": "user", "content": question},
                             {"role": "assistant", "content": tool_call("get_weather", {"city": city})},
                             {"role": "user", "content": f"结果：{weather}"},
                             {"role": "assistant", "content": f"{city}今天是{weather}。"}]}
    if level == "time-new":
        result = rng.choice(["凌晨2点", "黎明5点", "傍晚6点", "深夜11点", "夜里3点"])
        question = rng.choice(["现在几点了？", "现在是什么时间？"])
        return {"tool": "get_time", "arguments": {}, "result": result,
                "messages": [{"role": "user", "content": question},
                             {"role": "assistant", "content": tool_call("get_time", {})},
                             {"role": "user", "content": f"结果：{result}"},
                             {"role": "assistant", "content": f"现在是{result}。"}]}
    if level == "error-unseen":
        city = rng.choice(["森林", "沙漠", "海边"])
        question = f"{city}今天天气怎么样？"
        return {"tool": "get_weather", "arguments": {"city": city}, "result": "错误：城市不对",
                "messages": [{"role": "user", "content": question},
                             {"role": "assistant", "content": tool_call("get_weather", {"city": city})},
                             {"role": "user", "content": "结果：错误：城市不对"},
                             {"role": "assistant", "content": f"我查不到{city}的天气。"}]}
    if level == "no-call-new":
        pairs = [("你的学校在哪里？", "我在上海上学。"),
                 ("你喜欢语文吗？", "我喜欢语文，也喜欢数学。"),
                 ("你今天开心吗？", "我很开心，谢谢你问我。"),
                 ("你会写作文吗？", "会，我会写短作文。")]
        question, final = rng.choice(pairs)
        return {"tool": "", "arguments": {}, "result": "",
                "messages": [{"role": "user", "content": question},
                             {"role": "assistant", "content": final}]}
    raise ValueError(level)


TOOL_LEVELS = ["add-large", "mul-large", "weather-unseen", "time-new", "error-unseen", "no-call-new"]


def load_mixed_gen(prefix: str) -> list[dict]:
    rows = []
    for line in (MIXED / "gen.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row["messages"] and row["messages"][0]["content"].startswith(prefix):
            rows.append(row)
    return rows


def write_rows(path: Path, rows: list[dict], tag: str) -> int:
    seen: set[str] = set()
    written = 0
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            messages = [dict(m) for m in row["messages"]]
            for message in messages:
                if message.get("role") == "user":
                    if not message["content"].startswith(tag):
                        message["content"] = tag + message["content"]
                    break
            key = text_hash("".join(m["content"] for m in messages))
            if key in seen:
                continue
            seen.add(key)
            fh.write(json.dumps({"messages": messages}, ensure_ascii=False, separators=(",", ":")) + "\n")
            written += 1
    return written


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving existing generalization package: {OUT}")
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8"))
    rng = random.Random(20261201)
    OUT.mkdir(parents=True)
    report = {}

    math_rows = []
    for i in range(1000):
        q, a, extra = gen_math(MATH_LEVELS[i % len(MATH_LEVELS)], rng)
        math_rows.append({"messages": [{"role": "user", "content": q},
                                       {"role": "assistant", "content": f"答案：{a}。"}]})
    report["math"] = write_rows(OUT / "math.generalization.jsonl", math_rows, PREFIX["math"])

    reasoning = []
    for path in sorted(glob.glob(str(ROOT / "data/babi-zh-stage12/v1/curriculum/*.holdout.direct.jsonl"))):
        reasoning.extend(json.loads(line) for line in open(path, encoding="utf-8-sig") if line.strip())
    reasoning.extend(json.loads(line) for line in open(ROOT / "data/reasoning-v4/test.jsonl", encoding="utf-8") if line.strip())
    rng.shuffle(reasoning)
    reasoning = reasoning[:1500]
    report["reasoning"] = write_rows(OUT / "reasoning.generalization.jsonl", reasoning, PREFIX["reasoning"])
    transitive = [json.loads(line) for line in open(ROOT / "data/transitive-7m/v1/gen.jsonl", encoding="utf-8") if line.strip()]
    report["reasoning_transitive"] = write_rows(OUT / "reasoning-transitive.generalization.jsonl", transitive, PREFIX["reasoning"])
    cot = [json.loads(line) for line in open(ROOT / "data/cot-7m/v1/gen.jsonl", encoding="utf-8") if line.strip()]
    report["cot"] = write_rows(OUT / "cot.generalization.jsonl", cot, "【推导】")

    chat = load_mixed_gen(PREFIX["chat"])
    report["chat"] = write_rows(OUT / "chat.generalization.jsonl", chat, PREFIX["chat"])

    essay = load_mixed_gen(PREFIX["essay"])
    report["essay"] = write_rows(OUT / "essay.generalization.jsonl", essay, PREFIX["essay"])

    tool_rows = []
    for i in range(500):
        case = gen_tool(TOOL_LEVELS[i % len(TOOL_LEVELS)], rng)
        tool_rows.append({"messages": case["messages"]})
    for extra in ("data/toolchain-7m/v1/gen.jsonl", "data/toolchain3-7m/v1/gen.jsonl",
                  "data/toolchain-cond-7m/v1/gen.jsonl"):
        tool_rows.extend(json.loads(line) for line in open(ROOT / extra, encoding="utf-8") if line.strip())
    report["tools"] = write_rows(OUT / "tools.generalization.jsonl", tool_rows, PREFIX["tools"])

    # No row may also appear in the mixed training file.
    train_hashes = {text_hash("".join(m["content"] for m in json.loads(line)["messages"]))
                    for line in (MIXED / "train.jsonl").open(encoding="utf-8")}
    overlap = {}
    for path in sorted(OUT.glob("*.jsonl")):
        bad = 0
        for line in path.open(encoding="utf-8"):
            row = json.loads(line)
            if text_hash("".join(m["content"] for m in row["messages"])) in train_hashes:
                bad += 1
        overlap[path.name] = bad
    manifest = {
        "schema": "generalization-7m-v1", "status": "frozen-before-training", "seed": 20261201,
        "counts": report, "train_overlap": overlap,
        "sources": {
            "math": "held-out ranges and unseen templates; train <=3 digits/2dp/denominator 20",
            "reasoning": "bAbI-zh v1 holdout direct + reasoning-v4 test",
            "chat": "5% hash split excluded from mixed-7m train",
            "essay": "5% hash split excluded from mixed-7m train",
            "tools": "unseen cities/times/args and new no-call questions",
        },
        "files": {p.name: {"rows": sum(1 for _ in p.open(encoding="utf-8")),
                           "sha256": sha(p.read_bytes())} for p in sorted(OUT.glob("*.jsonl"))},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": report, "train_overlap": overlap}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
