#!/usr/bin/env python3
"""Build function-calling rows: read a tool schema, pick the function, fill args.

The available functions and their parameter names are randomized per row, so
the model must copy names out of the schema instead of memorizing one tool.
The schema and the question share one single-line user message (the trainer
requires single-line content).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"

TITLES = ["小学数学", "看图写话", "古诗三百首", "科学入门", "汉字故事", "趣味数学"]
CITIES = ["北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安",
          "苏州", "天津", "重庆", "长沙", "青岛", "合肥", "福州"]
PEOPLE = ["张伟", "李娜", "王芳", "刘洋", "陈静", "杨帆", "赵敏", "周涛"]
SONGS = ["小星星", "两只老虎", "茉莉花", "春天在哪里"]
LANGS = ["英语", "日语", "法语", "德语"]
CURRENCIES = ["美元", "欧元", "日元", "英镑"]

# slot: names (synonyms the schema may use), generator, type
INTENTS = [
    {"desc": "查询书籍价格",
     "slots": [(["title", "book", "name"], lambda r: r.choice(TITLES), "string")],
     "qs": ["《{0}》多少钱？", "查一下《{0}》的价格。"]},
    {"desc": "查询城市天气",
     "slots": [(["city", "location", "place"], lambda r: r.choice(CITIES), "string")],
     "qs": ["{0}今天天气怎么样？", "查一下{0}的天气。"]},
    {"desc": "查询订单状态",
     "slots": [(["id", "order_id", "number"],
                lambda r: "A" + str(r.randint(1000, 9999)), "string")],
     "qs": ["帮我查订单{0}的状态。", "订单{0}到哪了？"]},
    {"desc": "发送短信",
     "slots": [(["phone", "mobile", "number"],
                lambda r: "138" + "".join(str(r.randint(0, 9)) for _ in range(8)), "string"),
               (["text", "message", "content"],
                lambda r: r.choice(["我到家了", "明天见", "作业写完了", "注意安全"]), "string")],
     "qs": ["给{0}发短信说{1}。", "发短信到{0}，内容{1}。"]},
    {"desc": "发送邮件",
     "slots": [(["to", "email", "address"],
                lambda r: r.choice(["zhang", "li", "wang"]) + str(r.randint(1, 99)) + "@abc.com", "string"),
               (["subject", "title", "text"],
                lambda r: r.choice(["作业", "通知", "请假", "成绩单"]), "string")],
     "qs": ["给{0}发邮件，标题是{1}。", "发一封邮件到{0}，主题{1}。"]},
    {"desc": "预订酒店",
     "slots": [(["city", "location", "place"], lambda r: r.choice(CITIES), "string"),
               (["checkin", "date", "day"],
                lambda r: f"2026-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}", "string")],
     "qs": ["帮我订{0}{1}的酒店。", "预订{0}的酒店，入住日期{1}。"]},
    {"desc": "查询火车票",
     "slots": [(["from", "start", "source"], lambda r: r.choice(CITIES), "string"),
               (["to", "end", "target"], lambda r: r.choice(CITIES), "string")],
     "qs": ["查一下{0}到{1}的火车。", "{0}到{1}有火车票吗？"]},
    {"desc": "翻译文本",
     "slots": [(["text", "content", "sentence"],
                lambda r: r.choice(["我爱学习", "今天天气很好", "他是我的同学"]), "string"),
               (["language", "target", "lang"], lambda r: r.choice(LANGS), "string")],
     "qs": ["把{0}翻译成{1}。", "帮我翻译：{0}，目标语言{1}。"]},
    {"desc": "设置提醒",
     "slots": [(["time", "when", "at"],
                lambda r: f"{r.randint(1, 12)}点", "string"),
               (["text", "message", "content"],
                lambda r: r.choice(["喝水", "写作业", "练琴", "睡觉"]), "string")],
     "qs": ["{0}{1}提醒我。", "设一个{0}的提醒，内容{1}。"]},
    {"desc": "查询汇率",
     "slots": [(["currency", "unit", "code"], lambda r: r.choice(CURRENCIES), "string")],
     "qs": ["{0}的汇率是多少？", "查一下{0}汇率。"]},
    {"desc": "查询快递",
     "slots": [(["number", "id", "code"],
                lambda r: "SF" + str(r.randint(100000, 999999)), "string")],
     "qs": ["快递{0}到哪了？", "查一下快递{0}。"]},
    {"desc": "加法计算",
     "slots": [(["a", "x", "left"], lambda r: r.randint(10, 9999), "number"),
               (["b", "y", "right"], lambda r: r.randint(10, 9999), "number")],
     "qs": ["算一下{0}加{1}。", "{0}加{1}等于多少？"]},
    {"desc": "搜索内容",
     "slots": [(["keyword", "query", "text"],
                lambda r: r.choice(["恐龙", "太空", "植物", "海洋"]), "string")],
     "qs": ["搜一下{0}。", "帮我搜索{0}的资料。"]},
    {"desc": "播放音乐",
     "slots": [(["song", "title", "name"], lambda r: r.choice(SONGS), "string")],
     "qs": ["播放{0}。", "我想听{0}。"]},
]

FN_STYLES = [
    lambda base: base,
    lambda base: base.split("_")[-1] + "_" + base.split("_")[0],
    lambda base: "do_" + base,
]
BASE_NAMES = {
    "查询书籍价格": "get_book_price", "查询城市天气": "get_weather",
    "查询订单状态": "get_order", "发送短信": "send_sms", "发送邮件": "send_email",
    "预订酒店": "book_hotel", "查询火车票": "query_train", "翻译文本": "translate",
    "设置提醒": "set_reminder", "查询汇率": "get_rate", "查询快递": "track_parcel",
    "加法计算": "add", "搜索内容": "search", "播放音乐": "play_music",
}


def build_function(intent, rng):
    fn = rng.choice(FN_STYLES)(BASE_NAMES[intent["desc"]])
    params, values = {}, []
    for names, gen, typ in intent["slots"]:
        name = rng.choice(names)
        value = gen(rng)
        params[name] = typ
        values.append(value)
    return {"name": fn, "description": intent["desc"], "parameters": params}, fn, params, values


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
            "quality_status": "programmatic-verified-function-calling-v1",
            "training_ready": True, "deployment": False,
            "metadata": {"family": family},
            "provenance": {"generator": "scripts/build_function_calling_v1.py",
                           "generator_sha256": sha, "split": "train"}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--vocab", type=Path, required=True)
    ap.add_argument("--rows", type=int, default=25000)
    ap.add_argument("--seed", type=int, default=20261212)
    args = ap.parse_args()

    if any(args.out.glob("*.jsonl")):
        raise FileExistsError(f"refusing to overwrite {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)

    vocab = set(args.vocab.read_text(encoding="utf-8"))
    rng = random.Random(args.seed)
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    rows, seen = [], set()
    n = tries = 0
    while n < args.rows:
        tries += 1
        if tries > 3_000_000:
            raise SystemExit(f"exhausted at {n}/{args.rows}")
        target = rng.choice(INTENTS)
        others = rng.sample([i for i in INTENTS if i is not target],
                            k=min(2, len(INTENTS) - 1))
        fns = [build_function(target, rng)]
        fns += [build_function(o, rng) for o in others]
        rng.shuffle(fns)
        schemas = [f[0] for f in fns]
        _, fn_name, params, values = next(f for f in fns if f[0]["description"] == target["desc"])
        if len(values) == 1:
            args_obj = {list(params)[0]: values[0]}
        else:
            args_obj = {name: v for name, v in zip(params, values)}
        q = rng.choice(target["qs"]).format(*values)
        q = rng.choice(["可用函数：" + json.dumps(schemas, ensure_ascii=False, separators=(",", ":"))
                        + "；" + q,
                        "函数列表：" + json.dumps(schemas, ensure_ascii=False, separators=(",", ":"))
                        + "；问题：" + q])
        call = "调用：" + json.dumps({"name": fn_name, "arguments": args_obj},
                                     ensure_ascii=False, separators=(",", ":"))
        key = (q, call)
        if key in seen or not (set(q + call) <= vocab) or "\n" in q + call:
            continue
        seen.add(key)
        turns = [("assistant", call)]
        rows.append(row("p0-tools-fc", q, turns, len(rows), sha, target["desc"]))
        n += 1

    path = args.out / "tools.train.jsonl"
    with open(path, "x", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest = {"schema": "function-calling-v1", "seed": args.seed, "rows": len(rows),
                "files": {"tools.train.jsonl": {
                    "rows": len(rows),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}},
                "generator_sha256": sha, "deployment": False, "training_ready": True}
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), **manifest["files"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
