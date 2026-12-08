#!/usr/bin/env python3
"""Build schema-diverse JSON tool results for Agent/MCP style tool use.

Not weather-specific: the corpus covers the MCP content envelope, arbitrary
key names, distractors, nesting, arrays, booleans and null. Each row asks a
natural Chinese question whose answer is one value in the JSON, so the model
learns "find the field, copy the value" instead of memorizing one schema.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"

NOUNS = ["这本书", "这个订单", "这个包裹", "这件商品", "这门课程", "这张账单",
         "这张会员卡", "这批货", "这个房间", "这台机器", "这份合同", "这个账号"]
PERSON = ["张伟", "李娜", "王芳", "刘洋", "陈静", "杨帆", "赵敏", "周涛"]
CITIES = ["北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安",
          "苏州", "天津", "重庆", "长沙", "青岛", "合肥", "福州"]
ROADS = ["人民路", "中山路", "解放路", "建设路", "文化路", "长江路", "黄河路"]
STATUS = ["待处理", "已完成", "已取消", "进行中", "已发货", "已签收"]
TITLES = ["小学数学", "看图写话", "古诗三百首", "科学入门", "汉字故事", "趣味数学"]

# question templates, candidate keys, answer format
INTENTS = [
    (["{n}多少钱？", "{n}的价格是多少？", "查一下{n}的价格。"],
     ["price", "cost", "amount"], "{v}元。"),
    (["{n}有几个？", "{n}的数量是多少？"], ["count", "quantity", "number"], "{v}个。"),
    (["{n}是什么状态？", "{n}的状态如何？"], ["status", "state"], "{v}。"),
    (["{n}是谁的？", "{n}的作者是谁？", "{n}的负责人是谁？"],
     ["owner", "author", "holder"], "{v}。"),
    (["{n}是哪天的？", "{n}的日期是什么时候？"], ["date", "time", "created_at"], "{v}。"),
    (["{n}在哪里？", "{n}的地址是什么？"], ["address", "location"], "{v}。"),
    (["{n}的电话是多少？"], ["phone", "mobile"], "{v}。"),
    (["{n}的邮箱是什么？"], ["email"], "{v}。"),
    (["{n}的编号是多少？"], ["id", "order_id", "serial"], "{v}。"),
    (["{n}的标题是什么？"], ["title"], "{v}。"),
    (["{n}的余额是多少？"], ["balance"], "{v}元。"),
    (["{n}的年龄是多少？"], ["age"], "{v}岁。"),
    (["{n}在哪个城市？"], ["city"], "{v}。"),
    (["{n}的温度是多少？"], ["temperature"], "{v}度。"),
    (["{n}的库存有多少？"], ["stock"], "{v}件。"),
    (["{n}是什么时候更新的？"], ["updated_at", "modified"], "{v}。"),
    (["{n}的网址是什么？"], ["url", "link"], "{v}。"),
]
DISTRACTOR_KEYS = ["note", "remark", "tag", "version", "level", "channel",
                   "region", "code", "type", "source"]


def value_for(key: str, rng: random.Random):
    if key in ("price", "cost", "amount", "balance"):
        return rng.randint(1, 9999)
    if key in ("count", "quantity", "number", "stock"):
        return rng.randint(0, 500)
    if key in ("status", "state"):
        return rng.choice(STATUS)
    if key in ("owner", "author", "holder"):
        return rng.choice(PERSON)
    if key in ("date", "time", "created_at", "updated_at", "modified"):
        return f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
    if key in ("address", "location"):
        return rng.choice(CITIES) + rng.choice(ROADS) + str(rng.randint(1, 200)) + "号"
    if key in ("phone", "mobile"):
        return "138" + "".join(str(rng.randint(0, 9)) for _ in range(8))
    if key == "email":
        return rng.choice(["zhang", "li", "wang", "liu"]) + str(rng.randint(1, 99)) + "@abc.com"
    if key in ("id", "order_id", "serial"):
        return "P" + str(rng.randint(1000, 99999))
    if key == "title":
        return rng.choice(TITLES)
    if key == "age":
        return rng.randint(6, 80)
    if key == "city":
        return rng.choice(CITIES)
    if key == "temperature":
        return rng.randint(-10, 38)
    if key in ("url", "link"):
        return "www.abc.com/" + str(rng.randint(1, 9999))
    return str(rng.randint(1, 99))


def distractor_value(rng: random.Random):
    return str(rng.randint(1, 9999))


def kv_row(rng: random.Random):
    nouns, keys, fmt = rng.choice(INTENTS)
    key = rng.choice(keys)
    value = value_for(key, rng)
    obj = {key: value}
    for _ in range(rng.randint(1, 3)):
        obj[rng.choice(DISTRACTOR_KEYS)] = distractor_value(rng)
    shuf = list(obj.items())
    rng.shuffle(shuf)
    body = json.dumps(dict(shuf), ensure_ascii=False, separators=(",", ":"))
    q = rng.choice(nouns).format(n=rng.choice(NOUNS))
    return q, body, fmt.format(v=value), "kv"


def envelope_row(rng: random.Random):
    q, body, answer, _ = kv_row(rng)
    if rng.random() < 0.5:
        text = body                    # text block carries JSON
    else:
        text = answer.rstrip("。")     # text block carries plain text
        answer = text + "。"
    env = {"content": [{"type": "text", "text": text}]}
    if rng.random() < 0.3:
        env["isError"] = False
    return q, json.dumps(env, ensure_ascii=False, separators=(",", ":")), answer, "envelope"


def array_row(rng: random.Random):
    noun = rng.choice(NOUNS)
    n = rng.randint(2, 4)
    names = rng.sample(TITLES, n)
    items = [{"name": t, "price": rng.randint(5, 300)} for t in names]
    body = json.dumps({"items": items}, ensure_ascii=False, separators=(",", ":"))
    if rng.random() < 0.5:
        return f"{noun}有哪些？", body, "有" + "、".join(names) + "。", "array-names"
    return f"{noun}有几个？", body, f"一共有{n}个。", "array-count"


def nested_row(rng: random.Random):
    q, body, answer, _ = kv_row(rng)
    env = {"result": {"data": json.loads(body)}}
    return q, json.dumps(env, ensure_ascii=False, separators=(",", ":")), answer, "nested"


def scalar_row(rng: random.Random):
    choice = rng.random()
    if choice < 0.4:
        ok = rng.random() < 0.5
        return ("操作成功了吗？", '{"success":true}', "成功了。", "bool") if ok else \
               ("操作成功了吗？", '{"success":false}', "没有成功。", "bool")
    if choice < 0.7:
        return ("还有空位吗？", '{"available":false}', "没有空位了。", "bool")
    if choice < 0.85:
        return ("还有空位吗？", '{"available":true}', "还有空位。", "bool")
    if choice < 0.95:
        return ("查到结果了吗？", '{"value":null}', "没有查到。", "null")
    return ("找到这个记录了吗？", '{"error":"not_found"}', "没有找到。", "error")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--vocab", type=Path, required=True)
    ap.add_argument("--kv", type=int, default=30000)
    ap.add_argument("--envelope", type=int, default=14000)
    ap.add_argument("--array", type=int, default=6000)
    ap.add_argument("--nested", type=int, default=8000)
    ap.add_argument("--scalar", type=int, default=6)
    ap.add_argument("--seed", type=int, default=20261211)
    args = ap.parse_args()

    if any(args.out.glob("*.jsonl")):
        raise FileExistsError(f"refusing to overwrite {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)

    vocab = set(args.vocab.read_text(encoding="utf-8"))
    rng = random.Random(args.seed)
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows, seen = [], set()

    def emit(category, q, body, answer, family):
        key = (q, body, answer)
        if key in seen or not (set(q + body + answer) <= vocab):
            return False
        seen.add(key)
        turns = [("assistant", '调用：{"name":"query","arguments":{}}'),
                 ("user", "结果：" + body), ("assistant", answer)]
        rows.append(row(category, q, turns, len(rows), sha, family))
        return True

    def generate(target, fn):
        n = tries = 0
        while n < target:
            tries += 1
            if tries > 2_000_000:
                raise SystemExit(f"{fn.__name__}: exhausted at {n}/{target}")
            if emit(f"p0-tools-json-{fn.__name__.split('_')[0]}", *fn(rng)):
                n += 1

    generate(args.kv, kv_row)
    generate(args.envelope, envelope_row)
    generate(args.array, array_row)
    generate(args.nested, nested_row)
    generate(args.scalar, scalar_row)

    path = args.out / "tools.train.jsonl"
    with open(path, "x", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest = {"schema": "tools-json-v2", "seed": args.seed, "rows": len(rows),
                "files": {"tools.train.jsonl": {
                    "rows": len(rows),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}},
                "generator_sha256": sha, "deployment": False, "training_ready": True}
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), **manifest["files"]}, ensure_ascii=False))


def row(category, q, turns, idx, sha, family):
    messages = [{"role": "user", "content": q}]
    spans = []
    for role, content in turns:
        messages.append({"role": role, "content": content})
        if role == "assistant":
            start = 3 if content.startswith("调用：") else 0
            spans.append({"message_index": len(messages) - 1, "start": start, "end": len(content)})
    return {"schema": SCHEMA, "id": f"{category}-{idx:06d}", "capability": "tools",
            "category": category, "subject": "tools", "format": "multi-turn",
            "messages": messages, "answer_spans": spans, "split": "train",
            "source_origin_class": "new",
            "quality_status": "programmatic-verified-tools-json-v2",
            "training_ready": True, "deployment": False,
            "metadata": {"family": family},
            "provenance": {"generator": "scripts/build_tools_json_v2.py",
                           "generator_sha256": sha, "split": "train"}}


if __name__ == "__main__":
    main()
