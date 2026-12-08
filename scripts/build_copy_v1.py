#!/usr/bin/env python3
"""Copy-focused corpus: force verbatim copying of identifiers from context.

Diagnosis (2026-12-07): the model reads MCP returns (99%) but scores 0 on tool
selection/retry because it emits tool names seen in training instead of the
random names present in the prompt; json/kv/template rows get the skeleton
right and the entities wrong. This corpus makes copying the only solution:

- select: registry with fully random tool names (a-z0-9, 4-8 chars); the
  answer must copy the chosen name and the argument values from the question.
- retry: a failed call plus an error envelope; the corrected call copies the
  right random name (and values).
- format: json / kv / template over randomly generated names, cities, codes.
- extract: pull a random field out of a record.

Train and probe names are drawn from disjoint pools (checked by set overlap).
Every row is programmatically verified: the answer must contain every copied
value, the call must name a registry tool, and every character must be in the
frozen 5,190-char vocabulary. Rows are single-line and carry no task tags.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import string
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"
ALNUM = string.ascii_lowercase + string.digits
VOCAB_PATH = "out/delivery-v12-math-proof-20261207/vocabulary-5190.txt"

INTENTS = [
    {"desc": "查询城市天气", "props": {"city": "string", "date": "string"},
     "required": ["city"], "q": "查一下{city}{date}的天气。"},
    {"desc": "发送邮件", "props": {"to": "string", "title": "string"},
     "required": ["to", "title"], "q": "给{to}发一封邮件，标题是{title}。"},
    {"desc": "查询订单状态", "props": {"number": "string"},
     "required": ["number"], "q": "查一下订单{number}的状态。"},
    {"desc": "预订酒店", "props": {"city": "string", "nights": "integer"},
     "required": ["city", "nights"], "q": "在{city}订{nights}晚酒店。"},
    {"desc": "设置提醒", "props": {"time": "string", "text": "string"},
     "required": ["time", "text"], "q": "{time}提醒我{text}。"},
]


def load_vocab(path: str) -> set[str]:
    raw = Path(path).read_text(encoding="utf-8")
    return set(raw) - {"\n"}


class Pools:
    def __init__(self, vocab: set[str], rng: random.Random, forbidden: set[str] | None = None):
        self.rng = rng
        self.cjk = sorted(c for c in vocab if "一" <= c <= "鿿")
        self.tool_names: set[str] = set()
        self.people: set[str] = set()
        self.forbidden = forbidden or set()

    def tool(self) -> str:
        while True:
            name = self.rng.choice(string.ascii_lowercase)
            name += "".join(self.rng.choice(ALNUM) for _ in range(self.rng.randint(3, 7)))
            if name not in self.tool_names and name not in self.forbidden:
                self.tool_names.add(name)
                return name

    def person(self, n: int = 2) -> str:
        while True:
            s = "".join(self.rng.choice(self.cjk) for _ in range(n))
            if s not in self.people and s not in self.forbidden:
                self.people.add(s)
                return s

    def code(self, n: int = 6) -> str:
        return "".join(self.rng.choice(ALNUM) for _ in range(n))

    def city(self) -> str:
        return self.person(2)

    def number(self, n: int = 4) -> str:
        return str(self.rng.randint(10 ** (n - 1), 10 ** n - 1))


def compact(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def course_row(tag: str, family: str, user: str, answer: str) -> dict:
    return {
        "schema": SCHEMA,
        "id": f"copy-v1-{tag}-{family}",
        "capability": "tools",
        "subject": "tools",
        "category": f"copy-{family}",
        "format": "tool",
        "messages": [{"role": "user", "content": user},
                     {"role": "assistant", "content": answer}],
        "answer_spans": [{"message_index": 1, "start": 0, "end": len(answer)}],
        "split": tag,
        "source_document_id": "copy-v1",
        "fact_id": "",
        "source_origin_class": "new",
        "quality_status": "programmatic-verified-copy-v1",
        "training_ready": False,
        "deployment": False,
        "metadata": {"family": family},
        "provenance": {"generator": "scripts/build_copy_v1.py"},
    }


def schema_for(intent) -> dict:
    props = {k: {"type": v} for k, v in intent["props"].items()}
    return {"type": "object", "properties": props, "required": intent["required"]}


def values_for(intent, pools: Pools) -> dict:
    vals = {}
    for key in intent["props"]:
        if key == "city":
            vals[key] = pools.city()
        elif key == "date":
            vals[key] = f"{pools.rng.randint(1, 12)}月{pools.rng.randint(1, 28)}日"
        elif key == "to":
            vals[key] = pools.person(2)
        elif key == "title":
            vals[key] = pools.person(3)
        elif key == "number":
            vals[key] = pools.number(5)
        elif key == "nights":
            vals[key] = pools.rng.randint(1, 9)
        elif key == "time":
            vals[key] = f"{pools.rng.randint(6, 21)}:{pools.rng.choice(['00', '15', '30', '45'])}"
        elif key == "text":
            vals[key] = pools.person(3)
        else:
            vals[key] = pools.code(4)
    return vals


def build_registry(target, others, pools: Pools) -> list[dict]:
    tools = [{"name": pools.tool(), "description": target["desc"],
              "inputSchema": schema_for(target)}]
    for other in others:
        tools.append({"name": pools.tool(), "description": other["desc"],
                      "inputSchema": schema_for(other)})
    pools.rng.shuffle(tools)
    return tools


def build_select(rng: random.Random, pools: Pools, tag: str) -> dict:
    target = rng.choice(INTENTS)
    others = rng.sample([i for i in INTENTS if i is not target], rng.randint(0, 2))
    tools = build_registry(target, others, pools)
    name = next(t["name"] for t in tools if t["description"] == target["desc"])
    vals = values_for(target, pools)
    user = "工具列表：" + compact({"tools": tools}) + "；问题：" + \
        target["q"].format(**{k: str(v) for k, v in vals.items()})
    answer = "调用：" + compact({"name": name, "arguments": vals})
    row = course_row(tag, "select", user, answer)
    row["metadata"]["copied_name"] = name
    row["metadata"]["copied_values"] = [str(v) for v in vals.values()]
    return row


def build_retry(rng: random.Random, pools: Pools, tag: str) -> dict:
    target = rng.choice(INTENTS)
    others = rng.sample([i for i in INTENTS if i is not target], rng.randint(0, 1))
    tools = build_registry(target, others, pools)
    name = next(t["name"] for t in tools if t["description"] == target["desc"])
    vals = values_for(target, pools)
    distractors = [t["name"] for t in tools if t["name"] != name]
    if rng.random() < 0.5 and distractors:
        # wrong tool name: the model must copy the right one from the registry
        wrong = rng.choice(distractors)
        error = {"isError": True, "content": [{"type": "text", "text": "未知工具：" + wrong}]}
    else:
        # right name, missing required parameter
        missing = target["required"][0]
        wrong = name
        error = {"isError": True, "content": [{"type": "text", "text": "缺少参数：" + missing}]}
    bad_args = {k: v for k, v in vals.items() if rng.random() < 0.5} or {}
    if bad_args == vals:
        bad_args = {k: v for k, v in vals.items() if k not in target["required"][:1]}
    user = ("工具列表：" + compact({"tools": tools}) + "；问题："
            + target["q"].format(**{k: str(v) for k, v in vals.items()})
            + "；上次调用：调用：" + compact({"name": wrong, "arguments": bad_args})
            + "；工具返回：" + compact(error) + "。请修正。")
    answer = "调用：" + compact({"name": name, "arguments": vals})
    row = course_row(tag, "retry", user, answer)
    row["metadata"]["copied_name"] = name
    row["metadata"]["copied_values"] = [str(v) for v in vals.values()]
    return row


def build_format_entity(rng: random.Random, pools: Pools, tag: str) -> dict:
    name, city = pools.person(2), pools.city()
    score, code = pools.rng.randint(0, 100), pools.code(6)
    facts = f"姓名 {name}，城市 {city}，分数 {score}，编号 {code}。"
    family = rng.choice(["json", "kv", "template"])
    if family == "json":
        user = "把下面的信息整理成JSON：" + facts
        answer = compact({"姓名": name, "城市": city, "分数": score, "编号": code})
    elif family == "kv":
        user = "按“键：值”每项用分号隔开的格式输出：" + facts
        answer = f"姓名：{name}；城市：{city}；分数：{score}；编号：{code}"
    else:
        user = ("按模板输出：我叫{姓名}，来自{城市}，这次得了{分数}分，编号{编号}。" + facts)
        answer = f"我叫{name}，来自{city}，这次得了{score}分，编号{code}"
    row = course_row(tag, f"format_{family}", user, answer)
    row["metadata"]["copied_values"] = [name, city, str(score), code]
    return row


def build_extract(rng: random.Random, pools: Pools, tag: str) -> dict:
    name, city, code = pools.person(2), pools.city(), pools.code(6)
    record = f"资料：编号 {code}，姓名 {name}，城市 {city}。"
    if rng.random() < 0.5:
        user = record + "编号是什么？"
        answer = f"答案：{code}。"
        copied = [code]
        family = "extract_code"
    else:
        user = record + "请把资料里的姓名和城市写出来。"
        answer = f"姓名：{name}；城市：{city}"
        copied = [name, city]
        family = "extract_kv"
    row = course_row(tag, family, user, answer)
    row["metadata"]["copied_values"] = copied
    return row


BUILDERS = [build_select, build_retry, build_format_entity, build_extract]


def verify(row: dict, vocab: set[str]) -> None:
    user = row["messages"][0]["content"]
    answer = row["messages"][-1]["content"]
    assert "\n" not in user and "\n" not in answer
    missing = {c for c in user + answer if c not in vocab}
    assert not missing, ("oov", "".join(sorted(missing)))
    for val in row["metadata"]["copied_values"]:
        assert str(val) in user, ("value not in question", val)
        assert str(val) in answer, ("value not copied", val)
    fam = row["metadata"]["family"]
    if fam in ("select", "retry"):
        call = json.loads(answer[len("调用："):])
        assert call["name"] == row["metadata"]["copied_name"]
        assert all(str(v) in user for v in call["arguments"].values())
        registry = json.loads(user[len("工具列表："):user.index("；问题：")])
        assert call["name"] in {t["name"] for t in registry["tools"]}
        assert all(str(v) in answer for v in call["arguments"].values())
    if fam == "format_json":
        obj = json.loads(answer)
        assert len(obj) == 4


def generate(split: str, count: int, rng: random.Random, pools: Pools,
             vocab: set[str]) -> list[dict]:
    rows, seen = [], set()
    made = 0
    while made < count:
        builder = BUILDERS[made % len(BUILDERS)]
        row = builder(rng, pools, split)
        verify(row, vocab)
        key = row["messages"][0]["content"] + row["messages"][-1]["content"]
        if key in seen:
            continue
        seen.add(key)
        row["id"] = f"copy-v1-{split}-{made:06d}"
        rows.append(row)
        made += 1
    return rows


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--train", type=int, default=100000)
    ap.add_argument("--probe", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261220)
    ap.add_argument("--vocab", default=VOCAB_PATH)
    args = ap.parse_args()

    vocab = load_vocab(args.vocab)
    train_rng = random.Random(args.seed)
    probe_rng = random.Random(args.seed + 1)
    train_pools = Pools(vocab, train_rng)

    train = generate("train", args.train, train_rng, train_pools, vocab)
    train_names = train_pools.tool_names | train_pools.people
    probe_pools = Pools(vocab, probe_rng, forbidden=train_names)
    probe = generate("probe", args.probe, probe_rng, probe_pools, vocab)

    out = Path(args.out)
    (out / "train").mkdir(parents=True, exist_ok=True)
    (out / "probe").mkdir(parents=True, exist_ok=True)
    train_path = out / "train" / "copy.train.jsonl"
    probe_path = out / "probe" / "copy.probe.jsonl"
    for path, rows in ((train_path, train), (probe_path, probe)):
        with path.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    overlap = (train_pools.tool_names & probe_pools.tool_names) | (train_pools.people & probe_pools.people)
    assert not overlap, f"name pool overlap: {list(overlap)[:5]}"
    manifest = {
        "schema": SCHEMA,
        "train": {"path": str(train_path), "rows": len(train),
                  "sha256": sha256_file(train_path),
                  "tool_names": len(train_pools.tool_names),
                  "people": len(train_pools.people)},
        "probe": {"path": str(probe_path), "rows": len(probe),
                  "sha256": sha256_file(probe_path),
                  "tool_names": len(probe_pools.tool_names),
                  "people": len(probe_pools.people)},
        "name_pool_overlap": 0,
        "seed": args.seed,
        "vocab": args.vocab,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
