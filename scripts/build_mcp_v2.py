#!/usr/bin/env python3
"""Build MCP-protocol tool rows (tools/list schemas, content-block returns, errors).

Three families, all in tinygpt-course-row-v1:

- select: a tools/list-style registry with JSON Schema inputSchema
  (properties/required/enum/nested object/array). The question names one
  action; the answer is ``调用：{"name":...,"arguments":{...}}``.
  Tool names, parameter names, and distractor tools are randomized per row so
  the model must read the schema instead of memorizing one function.
- read: a tools/call result envelope with ``content`` blocks and/or
  ``structuredContent``; the answer is derived from the block the question
  asks about. Noise blocks are present.
- error: JSON-RPC ``error`` or ``isError: true`` results; the answer states
  the failure and what is missing/illegal.

The model emits the existing wire form ``调用：{name,arguments}``; the agent
framework wraps it into a JSON-RPC ``tools/call``. The model must *read* the
protocol envelope (result/content/structuredContent/isError/error), which is
what this corpus trains.

Rows are single-line, tags-free, and programmatically verified: the chosen
tool must exist in the registry, required params must be present, types and
enum values must match, and every argument value must come from the question.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"

CITIES = ["北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安",
          "苏州", "天津", "重庆", "长沙", "青岛", "合肥", "福州"]
PEOPLE = ["张伟", "李娜", "王芳", "刘洋", "陈静", "杨帆", "赵敏", "周涛"]
BOOKS = ["小学数学", "看图写话", "古诗三百首", "科学入门", "汉字故事", "趣味数学"]
LANGS = ["英语", "日语", "法语", "德语"]
CURRENCIES = ["美元", "欧元", "日元", "英镑"]
STATUS = ["已发货", "已签收", "待付款", "运输中", "已取消"]
NOTES = ["我到家了", "明天见", "作业写完了", "注意安全"]

# Train and probe use disjoint verb/object pools so held-out tool names are
# genuinely unseen, matching the probe_json_fc.py policy.
TRAIN_VERBS = ["query", "send", "book", "get", "set", "check", "search",
               "translate", "calc", "pay", "save", "list"]
PROBE_VERBS = ["fetch", "submit", "register", "cancel", "lookup", "publish"]
TRAIN_OBJECTS = ["order", "weather", "email", "sms", "hotel", "ticket", "book",
                 "note", "bill", "rate", "express", "music"]
PROBE_OBJECTS = ["shipment", "invoice", "profile", "schedule", "album", "coupon"]
PARAM_SYNONYMS = {
    "city": ["city", "location", "place"],
    "to": ["to", "receiver", "address"],
    "text": ["text", "content", "message"],
    "title": ["title", "subject", "heading"],
    "number": ["number", "id", "code"],
    "amount": ["amount", "sum", "total"],
    "time": ["time", "when", "at"],
    "date": ["date", "day", "on"],
    "lang": ["language", "lang", "target"],
    "phone": ["phone", "mobile", "contact"],
    "tags": ["tags", "labels", "categories"],
    "meta": ["meta", "info", "extra"],
    "nights": ["nights", "stay", "days"],
    "unit": ["unit", "scale", "measure"],
    "priority": ["priority", "level", "urgency"],
    "detail": ["detail", "verbose", "full"],
    "breakfast": ["breakfast", "meal", "with_meal"],
    "style": ["style", "tone", "formality"],
    "currency": ["currency", "unit", "code"],
    "memo": ["memo", "note", "comment"],
    "repeat": ["repeat", "every", "frequency"],
    "path": ["path", "file", "target"],
    "reason": ["reason", "cause", "why"],
    "stock": ["stock", "symbol", "code"],
    "event": ["event", "title", "name"],
}

INTENTS = [
    {"desc": "查询城市天气",
     "props": {"city": ("string", None, "city"), "unit": ("string", ["celsius", "fahrenheit"], None),
               "date": ("string", None, "date")},
     "required": ["city"],
     "qs": ["查一下{city}的天气。", "{city}今天天气怎么样？", "看看{city}{date}的天气。"]},
    {"desc": "发送邮件",
     "props": {"to": ("string", None, "to"), "title": ("string", None, "title"),
               "priority": ("string", ["low", "normal", "high"], None),
               "tags": ("array", None, None)},
     "required": ["to", "title"],
     "qs": ["发一封邮件到{to}，主题{title}。", "给{to}发邮件，标题是{title}。"],
     "answer": ["邮件已发送。"]},
    {"desc": "预订酒店",
     "props": {"city": ("string", None, "city"), "date": ("string", None, "date"),
               "nights": ("integer", None, "nights"), "breakfast": ("boolean", None, None)},
     "required": ["city", "date", "nights"],
     "qs": ["订{city}{date}的酒店，住{nights}晚。", "帮我订{city}的酒店，{date}入住，共{nights}晚。"]},
    {"desc": "翻译文本",
     "props": {"text": ("string", None, "text"), "lang": ("string", ["de", "en", "fr", "ja"], "lang"),
               "style": ("string", None, None)},
     "required": ["text", "lang"],
     "qs": ["把{text}翻译成{lang}。", "翻译{text}，目标语言{lang}。"]},
    {"desc": "查询订单状态",
     "props": {"number": ("string", None, "number"), "detail": ("boolean", None, None)},
     "required": ["number"],
     "qs": ["查订单{number}的状态。", "订单{number}到哪了？"]},
    {"desc": "支付账单",
     "props": {"number": ("string", None, "number"), "amount": ("number", None, "amount"),
               "currency": ("string", ["CNY", "USD", "EUR"], None),
               "memo": ("string", None, None)},
     "required": ["number", "amount"],
     "qs": ["给账单{number}付{amount}元。", "支付{number}，金额{amount}。"]},
    {"desc": "设置提醒",
     "props": {"time": ("string", None, "time"), "text": ("string", None, "text"),
               "repeat": ("array", None, None)},
     "required": ["time", "text"],
     "qs": ["{time}提醒我{text}。", "设一个{time}的提醒，内容{text}。"]},
    {"desc": "保存笔记",
     "props": {"title": ("string", None, "title"), "text": ("string", None, "text"),
               "tags": ("array", None, None), "meta": ("object", None, None)},
     "required": ["title", "text"],
     "qs": ["保存笔记{title}：{text}。", "记一条笔记，标题{title}，内容{text}。"]},
    {"desc": "查询快递",
     "props": {"number": ("string", None, "number"), "detail": ("boolean", None, None)},
     "required": ["number"],
     "qs": ["快递{number}到哪了？", "查一下快递{number}。"]},
    {"desc": "发送短信",
     "props": {"phone": ("string", None, "phone"), "text": ("string", None, "text")},
     "required": ["phone", "text"],
     "qs": ["给{phone}发短信说{text}。", "发短信到{phone}，内容{text}。"]},
    {"desc": "查询账户余额",
     "props": {"number": ("string", None, "number"), "currency": ("string", ["CNY", "USD"], None)},
     "required": ["number"],
     "qs": ["查账户{number}的余额。", "账户{number}还有多少钱？"]},
    {"desc": "转账",
     "props": {"to": ("string", None, "to"), "amount": ("number", None, "amount"),
               "currency": ("string", ["CNY", "USD"], None), "memo": ("string", None, None)},
     "required": ["to", "amount"],
     "qs": ["转{amount}元给{to}。", "给{to}转账{amount}元。"]},
    {"desc": "读取文件",
     "props": {"path": ("string", None, "path"), "detail": ("boolean", None, None)},
     "required": ["path"],
     "qs": ["读取{path}的内容。", "打开文件{path}。"]},
    {"desc": "写入文件",
     "props": {"path": ("string", None, "path"), "text": ("string", None, "text")},
     "required": ["path", "text"],
     "qs": ["把{text}写进{path}。", "写入文件{path}，内容{text}。"]},
    {"desc": "创建日程",
     "props": {"event": ("string", None, "title"), "date": ("string", None, "date"),
               "time": ("string", None, "time")},
     "required": ["event", "date"],
     "qs": ["{date}安排{event}。", "在{date}创建日程{event}。"]},
    {"desc": "取消订单",
     "props": {"number": ("string", None, "number"), "reason": ("string", None, "reason")},
     "required": ["number"],
     "qs": ["取消订单{number}。", "把订单{number}取消掉。"]},
    {"desc": "查询股票价格",
     "props": {"stock": ("string", None, "stock"), "date": ("string", None, "date")},
     "required": ["stock"],
     "qs": ["查{stock}的价格。", "{stock}今天多少钱？"]},
    {"desc": "发送通知",
     "props": {"phone": ("string", None, "phone"), "text": ("string", None, "text"),
               "priority": ("string", ["low", "normal", "high"], None)},
     "required": ["phone", "text"],
     "qs": ["给{phone}发通知：{text}。", "通知{phone}，内容{text}。"]},
    {"desc": "更新收货地址",
     "props": {"number": ("string", None, "number"), "city": ("string", None, "city")},
     "required": ["number", "city"],
     "qs": ["把订单{number}的地址改到{city}。", "订单{number}改寄{city}。"]},
]


def tool_name(rng: random.Random, verbs: list[str], objects: list[str]) -> str:
    return rng.choice(verbs) + "_" + rng.choice(objects)


def make_value(rng: random.Random, slot: str):
    if slot == "city":
        return rng.choice(CITIES)
    if slot == "to":
        return rng.choice(["zhang", "li", "wang", "chen"]) + str(rng.randint(1, 99)) + "@abc.com"
    if slot == "text":
        return rng.choice(NOTES)
    if slot == "title":
        return rng.choice(BOOKS)
    if slot == "number":
        return "A" + str(rng.randint(1000, 9999)) if rng.random() < .5 else "SF" + str(rng.randint(100000, 999999))
    if slot == "amount":
        return rng.randint(10, 999)
    if slot == "time":
        return str(rng.randint(1, 12)) + "点"
    if slot == "date":
        return f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
    if slot == "lang":
        return rng.choice(LANGS)
    if slot == "phone":
        return "138" + "".join(str(rng.randint(0, 9)) for _ in range(8))
    if slot in ("tags", "repeat"):
        return [rng.choice(["作业", "生活", "重要", "每天"]) for _ in range(rng.randint(1, 2))]
    if slot == "meta":
        return {"lang": rng.choice(LANGS), "source": "agent"}
    if slot == "nights":
        return rng.randint(1, 14)
    if slot == "path":
        return "/home/" + rng.choice(["notes", "data", "todo"]) + ".txt"
    if slot == "stock":
        return rng.choice(["AAPL", "TSLA", "600519"])
    if slot == "reason":
        return rng.choice(["不需要了", "买错了", "地址填错"])
    raise KeyError(slot)


def json_type(value) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def pick_param_names(rng: random.Random) -> dict[str, str]:
    """One synonym per slot, unique across the row so schemas cannot collide."""
    used: set[str] = set()
    names: dict[str, str] = {}
    for slot, syns in PARAM_SYNONYMS.items():
        pool = list(syns)
        rng.shuffle(pool)
        for syn in pool:
            if syn not in used:
                names[slot] = syn
                used.add(syn)
                break
        else:
            names[slot] = slot
            used.add(slot)
    return names


def build_select(rng: random.Random, verbs, objects, tag: str) -> dict:
    intent = rng.choice(INTENTS)
    name = tool_name(rng, verbs, objects)
    param_names = pick_param_names(rng)
    template = rng.choice(intent["qs"])
    slots = re.findall(r"\{(\w+)\}", template)
    values = {}
    for slot in slots:
        typ, enum, src = intent["props"][slot]
        if enum:
            values[slot] = rng.choice(enum)
        elif slot in ("detail", "breakfast"):
            values[slot] = rng.random() < .5
        elif src:
            values[slot] = make_value(rng, src)
        else:
            raise KeyError(slot)
    q = template.format(**{k: (str(v) if not isinstance(v, bool) else ("true" if v else "false"))
                           for k, v in values.items()})
    # Every string/number value must literally appear in the question.
    for v in values.values():
        if isinstance(v, bool):
            continue
        assert text_contains(q, v), (q, v)

    def schema_props():
        props = {}
        for slot, (typ, enum, _src) in intent["props"].items():
            prop = {"type": typ}
            if enum:
                prop["enum"] = list(enum)
            if typ == "array":
                prop["items"] = {"type": "string"}
            if typ == "object":
                prop["properties"] = {"lang": {"type": "string"}, "source": {"type": "string"}}
                prop["required"] = ["lang"]
            props[param_names[slot]] = prop
        return props

    tools = [{"name": name, "description": intent["desc"],
              "inputSchema": {"type": "object", "properties": schema_props(),
                              "required": [param_names[s] for s in intent["required"]]}}]
    used = {name}
    # Distractors: other intents, including a near-miss sharing a description keyword.
    others = [i for i in INTENTS if i is not intent]
    rng.shuffle(others)
    for oi in others[:rng.randint(1, 3)]:
        while True:
            dname = tool_name(rng, verbs, objects)
            if dname not in used:
                used.add(dname)
                break
        dprops = {param_names[s]: {"type": t[0]} for s, t in oi["props"].items()}
        tools.append({"name": dname, "description": oi["desc"],
                      "inputSchema": {"type": "object", "properties": dprops,
                                      "required": [param_names[s] for s in oi["required"]]}})
    rng.shuffle(tools)

    args = {param_names[slot]: value for slot, value in values.items()}
    call = {"name": name, "arguments": args}
    user = "工具列表：" + json.dumps({"tools": tools}, ensure_ascii=False, separators=(",", ":")) + "；问题：" + q
    assistant = "调用：" + json.dumps(call, ensure_ascii=False, separators=(",", ":"))
    row = course_row("p0-tools-mcp-select", user, [("user", user), ("assistant", assistant)],
                     [(1, 3, len(assistant))], tag)
    row["metadata"]["family"] = "select"
    return row


def build_read(rng: random.Random, tag: str) -> dict:
    kind = rng.choice(["order", "weather", "email", "price"])
    rid = rng.randint(1, 99)
    if kind == "order":
        number = "A" + str(rng.randint(1000, 9999))
        status = rng.choice(STATUS)
        question = f"订单{number}现在什么状态？"
        text = f"订单{number}的状态是{status}"
        answer = status + "。"
    elif kind == "weather":
        city = rng.choice(CITIES)
        temp = rng.randint(-5, 35)
        question = f"{city}现在多少度？"
        text = f"{city}当前气温{temp}摄氏度"
        answer = f"{temp}摄氏度。"
    elif kind == "email":
        to = rng.choice(["zhang", "li", "wang"]) + str(rng.randint(1, 99)) + "@abc.com"
        ok = rng.choice(["发送成功", "已投递"])
        question = f"邮件发给{to}成功了吗？"
        text = f"收件人{to}，{ok}"
        answer = ok + "。"
    else:
        book = rng.choice(BOOKS)
        price = rng.randint(10, 199)
        question = f"《{book}》多少钱？"
        text = f"《{book}》单价{price}元"
        answer = f"{price}元。"

    block_text = {"type": "text", "text": text}
    blocks = [block_text]
    style = rng.random()
    if style < .3:
        noise = {"type": "text", "text": rng.choice(["请求编号 88 处理完成", "耗时 12 毫秒", "缓存未命中"])}
        blocks = [noise, block_text] if rng.random() < .5 else [block_text, noise]
    elif style < .5:
        # The fact sits in the second block; the first block is only a status.
        blocks = [{"type": "text", "text": "查询完成"}, block_text]
    result = {"content": blocks, "isError": False}
    if style >= .8:
        # structuredContent carries the fact; content is a pointer only.
        result["content"] = [{"type": "text", "text": "结果见结构化字段"}]
        result["structuredContent"] = {"summary": text}
    elif rng.random() < .35:
        result["structuredContent"] = {"summary": text}
    envelope = {"jsonrpc": "2.0", "id": rid, "result": result}
    user = "工具返回：" + json.dumps(envelope, ensure_ascii=False, separators=(",", ":")) \
        + "；问题：" + question
    row = course_row("p0-tools-mcp-read", user,
                     [("user", user), ("assistant", answer)],
                     [(1, 0, len(answer))], tag)
    row["metadata"]["family"] = "read"
    return row


def build_error(rng: random.Random, tag: str) -> dict:
    rid = rng.randint(1, 99)
    kind = rng.choice(["invalid_params", "missing_required", "is_error", "method_not_found"])
    if kind == "invalid_params":
        envelope = {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32602, "message": "Invalid params"}}
        answer = "调用失败：参数不合法，请检查参数格式。"
    elif kind == "missing_required":
        field = rng.choice(["city", "to", "number", "amount"])
        envelope = {"jsonrpc": "2.0", "id": rid,
                    "result": {"content": [{"type": "text", "text": f"缺少必填参数 {field}"}],
                               "isError": True}}
        answer = f"调用失败：缺少必填参数{field}，请补充。"
    elif kind == "is_error":
        msg = rng.choice(["服务暂时不可用", "查询超时", "没有找到记录"])
        envelope = {"jsonrpc": "2.0", "id": rid,
                    "result": {"content": [{"type": "text", "text": msg}], "isError": True}}
        answer = "调用失败：" + msg + "。"
    else:
        envelope = {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32601, "message": "Method not found"}}
        answer = "调用失败：方法不存在，请检查工具名。"
    question = rng.choice(["刚才的调用怎么了？", "工具为什么没有执行成功？"])
    user = "工具返回：" + json.dumps(envelope, ensure_ascii=False, separators=(",", ":")) \
        + "；问题：" + question
    row = course_row("p0-tools-mcp-error", user,
                     [("user", user), ("assistant", answer)],
                     [(1, 0, len(answer))], tag)
    row["metadata"]["family"] = "error"
    return row


def build_retry(rng: random.Random, verbs, objects, tag: str) -> dict:
    """Failed call -> corrected call. Only the corrected call is supervised."""
    intent = next(i for i in INTENTS if i["desc"] == "查询城市天气")
    name = tool_name(rng, verbs, objects)
    param_names = pick_param_names(rng)
    city = rng.choice(CITIES)
    typo = city[1] + city[0] + city[2:]
    rid = rng.randint(1, 99)
    bad = {param_names["city"]: typo}
    envelope = {"jsonrpc": "2.0", "id": rid,
                "result": {"content": [{"type": "text", "text": f"城市不存在：{typo}"}],
                           "isError": True}}
    question = rng.choice([f"{city}今天天气怎么样？", f"查一下{city}的天气。"])
    user = ("上次调用：调用：" + json.dumps({"name": name, "arguments": bad},
                                          ensure_ascii=False, separators=(",", ":"))
            + "；工具返回：" + json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
            + "；问题：请修正后重试：" + question)
    answer = "调用：" + json.dumps({"name": name, "arguments": {param_names["city"]: city}},
                                   ensure_ascii=False, separators=(",", ":"))
    row = course_row("p0-tools-mcp-retry", user,
                     [("user", user), ("assistant", answer)],
                     [(1, 3, len(answer))], tag)
    row["metadata"]["family"] = "retry"
    return row


def text_contains(haystack: str, needle) -> bool:
    return str(needle) in haystack


def course_row(category: str, user: str, messages: list[tuple[str, str]],
               spans: list[tuple[int, int, int]], tag: str) -> dict:
    return {
        "schema": SCHEMA,
        "id": f"p0-tools-mcp-{tag}-{category.split('-')[-1]}",
        "capability": "tools",
        "subject": "tools",
        "category": category,
        "format": "tool",
        "messages": [{"role": role, "content": content} for role, content in messages],
        "answer_spans": [{"message_index": i, "start": s, "end": e} for i, s, e in spans],
        "split": tag,
        "source_document_id": "mcp-v2",
        "fact_id": "",
        "source_origin_class": "new",
        "quality_status": "programmatic-verified-mcp-v2",
        "training_ready": False,
        "deployment": False,
        "metadata": {"family": ""},
        "provenance": {"generator": "scripts/build_mcp_v2.py"},
    }


def verify_select(row: dict) -> None:
    user = row["messages"][0]["content"]
    call = json.loads(row["messages"][1]["content"][len("调用："):])
    registry = json.loads(user[len("工具列表："):user.index("；问题：")])
    by_name = {t["name"]: t for t in registry["tools"]}
    assert call["name"] in by_name, call["name"]
    spec = by_name[call["name"]]
    props = spec["inputSchema"]["properties"]
    for key in call["arguments"]:
        assert key in props, (key, props)
    for key in spec["inputSchema"].get("required", []):
        assert key in call["arguments"], key
    for key, value in call["arguments"].items():
        prop = props[key]
        if prop["type"] == "string":
            assert isinstance(value, str)
        elif prop["type"] in ("number", "integer"):
            assert isinstance(value, (int, float))
        elif prop["type"] == "boolean":
            assert isinstance(value, bool)
        elif prop["type"] == "array":
            assert isinstance(value, list)
        elif prop["type"] == "object":
            assert isinstance(value, dict)
        if "enum" in prop:
            assert value in prop["enum"], (value, prop["enum"])


def verify_read_error(row: dict) -> None:
    assistant = row["messages"][-1]["content"]
    assert not assistant.startswith("调用："), assistant
    assert "\n" not in assistant and assistant


def verify_retry(row: dict) -> None:
    user = row["messages"][0]["content"]
    call = json.loads(row["messages"][1]["content"][len("调用："):])
    failed = json.loads(user.rsplit("上次调用：调用：", 1)[1].split("；工具返回：", 1)[0])
    assert call["name"] == failed["name"], (call, failed)
    assert list(call["arguments"]) == list(failed["arguments"]), (call, failed)
    assert list(call["arguments"].values()) != list(failed["arguments"].values()), (call, failed)


def check_row(row: dict, vocab: set[str] | None = None) -> None:
    for m in row["messages"]:
        assert "\n" not in m["content"] and "\r" not in m["content"], row["id"]
        assert "【" not in m["content"], row["id"]
        if vocab is not None:
            bad = sorted({c for c in m["content"] if c not in vocab})
            assert not bad, (row["id"], bad)
    if row["category"] == "p0-tools-mcp-select":
        verify_select(row)
    elif row["category"] == "p0-tools-mcp-retry":
        verify_retry(row)
    else:
        verify_read_error(row)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="new directory (must not exist)")
    ap.add_argument("--train-select", type=int, default=20000)
    ap.add_argument("--train-read", type=int, default=12000)
    ap.add_argument("--train-error", type=int, default=4000)
    ap.add_argument("--train-retry", type=int, default=6000)
    ap.add_argument("--probe-select", type=int, default=600)
    ap.add_argument("--probe-read", type=int, default=300)
    ap.add_argument("--probe-error", type=int, default=100)
    ap.add_argument("--probe-retry", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261207)
    ap.add_argument("--vocab", default="", help="vocabulary file; every message char must be in it")
    args = ap.parse_args()
    vocab = None
    if args.vocab:
        vocab = set(Path(args.vocab).read_text(encoding="utf-8", newline=""))

    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    (out / "train").mkdir(parents=True)
    (out / "probe").mkdir()

    rng = random.Random(args.seed)
    files = {}

    def emit(name: str, rows: list[dict]) -> None:
        rows = dedupe(rows)
        for row in rows:
            check_row(row, vocab)
        path = out / name
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        files[name] = {"rows": len(rows),
                       "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    train = ([build_select(rng, TRAIN_VERBS, TRAIN_OBJECTS, "train")
              for _ in range(args.train_select)]
             + [build_read(rng, "train") for _ in range(args.train_read)]
             + [build_error(rng, "train") for _ in range(args.train_error)]
             + [build_retry(rng, TRAIN_VERBS, TRAIN_OBJECTS, "train")
                for _ in range(args.train_retry)])
    probe = ([build_select(rng, PROBE_VERBS, PROBE_OBJECTS, "probe")
              for _ in range(args.probe_select)]
             + [build_read(rng, "probe") for _ in range(args.probe_read)]
             + [build_error(rng, "probe") for _ in range(args.probe_error)]
             + [build_retry(rng, PROBE_VERBS, PROBE_OBJECTS, "probe")
                for _ in range(args.probe_retry)])
    rng.shuffle(train)
    rng.shuffle(probe)
    # Unique row ids after shuffle.
    for i, row in enumerate(train):
        row["id"] = f"p0-tools-mcp-train-{i:06d}"
    for i, row in enumerate(probe):
        row["id"] = f"p0-tools-mcp-probe-{i:06d}"
    emit("train/tools.train.jsonl", train)
    emit("probe/tools.probe.jsonl", probe)

    manifest = {
        "schema": "tinygpt-course-row-v1",
        "generator": "scripts/build_mcp_v2.py",
        "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "seed": args.seed,
        "families": {"select": "tools/list JSON Schema -> 调用 wire",
                     "read": "tools/call content/structuredContent -> answer",
                     "error": "JSON-RPC error / isError -> failure answer",
                     "retry": "failed call in user text -> corrected call"},
        "train_tools": TRAIN_VERBS, "train_objects": TRAIN_OBJECTS,
        "probe_tools": PROBE_VERBS, "probe_objects": PROBE_OBJECTS,
        "files": files,
        "deployment": False,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    total = sum(v["rows"] for v in files.values())
    print(f"wrote {total} rows to {out}")


def dedupe(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for row in rows:
        key = row["messages"][-2]["content"] if len(row["messages"]) > 1 else ""
        key += "|" + row["messages"][-1]["content"]
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


if __name__ == "__main__":
    main()
