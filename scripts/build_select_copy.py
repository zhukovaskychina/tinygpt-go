#!/usr/bin/env python3
"""Multi-tool selection with copy-friendly arguments.

copy-v1 mixed two problems: choosing the right tool among distractors and
copying short random CJK values. This corpus keeps names random and alphanumeric
(4-8 chars) and restricts argument values to numbers, dates, times and codes,
so the name-copy rate measures selection rather than CJK copying.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_copy_v1 as b  # noqa: E402

INTENTS = [
    {"desc": "查询订单状态", "props": {"number": "string"},
     "required": ["number"], "q": "查一下订单{number}的状态。"},
    {"desc": "预订酒店", "props": {"date": "string", "nights": "integer"},
     "required": ["date", "nights"], "q": "预订{date}的酒店，住{nights}晚。"},
    {"desc": "支付账单", "props": {"number": "string", "amount": "integer"},
     "required": ["number", "amount"], "q": "支付账单{number}，金额{amount}元。"},
    {"desc": "查询库存", "props": {"code": "string"},
     "required": ["code"], "q": "查一下商品{code}的库存。"},
    {"desc": "设置闹钟", "props": {"time": "string"},
     "required": ["time"], "q": "设一个{time}的闹钟。"},
]


def values_for(intent, rng: random.Random, pools: b.Pools) -> dict:
    vals = {}
    for key in intent["props"]:
        if key == "number":
            vals[key] = pools.number(5)
        elif key == "date":
            vals[key] = f"{rng.randint(1, 12)}月{rng.randint(1, 28)}日"
        elif key == "nights":
            vals[key] = rng.randint(1, 9)
        elif key == "amount":
            vals[key] = rng.randint(10, 999)
        elif key == "code":
            vals[key] = pools.code(6)
        elif key == "time":
            vals[key] = f"{rng.randint(6, 21)}:{rng.choice(['00', '15', '30', '45'])}"
        else:
            vals[key] = pools.code(4)
    return vals


def schema_for(intent) -> dict:
    return {"type": "object",
            "properties": {k: {"type": v} for k, v in intent["props"].items()},
            "required": intent["required"]}


def build_row(rng: random.Random, pools: b.Pools, tag: str) -> dict:
    target = rng.choice(INTENTS)
    others = rng.sample([i for i in INTENTS if i is not target], rng.randint(1, 3))
    tools = [{"name": pools.tool(), "description": target["desc"],
              "inputSchema": schema_for(target)}]
    for other in others:
        tools.append({"name": pools.tool(), "description": other["desc"],
                      "inputSchema": schema_for(other)})
    rng.shuffle(tools)
    name = next(t["name"] for t in tools if t["description"] == target["desc"])
    vals = values_for(target, rng, pools)
    user = "工具列表：" + b.compact({"tools": tools}) + "；问题：" + \
        target["q"].format(**{k: str(v) for k, v in vals.items()})
    answer = "调用：" + b.compact({"name": name, "arguments": vals})
    row = b.course_row(tag, "select", user, answer)
    row["id"] = ""
    row["metadata"]["copied_name"] = name
    row["metadata"]["copied_values"] = [str(v) for v in vals.values()]
    row["metadata"]["registry_size"] = len(tools)
    return row


def verify(row: dict, vocab: set[str]) -> None:
    user = row["messages"][0]["content"]
    answer = row["messages"][-1]["content"]
    assert "\n" not in user and "\n" not in answer
    missing = {c for c in user + answer if c not in vocab}
    assert not missing, ("oov", "".join(sorted(missing)))
    call = json.loads(answer[len("调用："):])
    assert call["name"] == row["metadata"]["copied_name"]
    registry = json.loads(user[len("工具列表："):user.index("；问题：")])
    assert call["name"] in {t["name"] for t in registry["tools"]}
    for val in row["metadata"]["copied_values"]:
        assert str(val) in user and str(val) in answer


def generate(split: str, count: int, rng: random.Random, pools: b.Pools,
             vocab: set[str]) -> list[dict]:
    rows, seen = [], set()
    while len(rows) < count:
        row = build_row(rng, pools, split)
        verify(row, vocab)
        key = row["messages"][0]["content"] + row["messages"][1]["content"]
        if key in seen:
            continue
        seen.add(key)
        row["id"] = f"select-copy-{split}-{len(rows):06d}"
        rows.append(row)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--train", type=int, default=20000)
    ap.add_argument("--probe", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261223)
    ap.add_argument("--vocab", default=b.VOCAB_PATH)
    args = ap.parse_args()

    vocab = b.load_vocab(args.vocab)
    train_rng = random.Random(args.seed)
    probe_rng = random.Random(args.seed + 1)
    train_pools = b.Pools(vocab, train_rng)
    train = generate("train", args.train, train_rng, train_pools, vocab)
    probe_pools = b.Pools(vocab, probe_rng, forbidden=train_pools.tool_names | train_pools.people)
    probe = generate("probe", args.probe, probe_rng, probe_pools, vocab)

    out = Path(args.out)
    (out / "train").mkdir(parents=True, exist_ok=True)
    (out / "probe").mkdir(parents=True, exist_ok=True)
    train_path = out / "train" / "select-copy.train.jsonl"
    probe_path = out / "probe" / "select-copy.probe.jsonl"
    for path, rows in ((train_path, train), (probe_path, probe)):
        with path.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    manifest = {
        "train": {"path": str(train_path), "rows": len(train),
                  "sha256": b.sha256_file(train_path)},
        "probe": {"path": str(probe_path), "rows": len(probe),
                  "sha256": b.sha256_file(probe_path)},
        "name_pool_overlap": len(train_pools.tool_names & probe_pools.tool_names),
        "seed": args.seed,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
