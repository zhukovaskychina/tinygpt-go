#!/usr/bin/env python3
"""Build a held-out multi-step planning probe.

Each row gives a goal and a tool registry. The evaluator runs the model in a
loop: call -> deterministic tool return -> call -> ... -> final answer. Three
families exercise different planning skills:

- add_chain: the second call's argument is the first call's result.
- file_chain: read a file, then write its exact content elsewhere.
- branch: query an order, then either send a message or answer "skip".

Scoring is programmatic: final-answer exact match plus a valid step sequence.
This is a measurement corpus only; no planning training data exists yet.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"

TOOLS = {
    "add_chain": [{"name": "calc_sum", "description": "两个数相加",
                   "parameters": {"a": "number", "b": "number"}}],
    "file_chain": [{"name": "fetch_file", "description": "读取文件内容",
                    "parameters": {"path": "string"}},
                   {"name": "store_file", "description": "写入文件内容",
                    "parameters": {"path": "string", "text": "string"}}],
    "branch": [{"name": "order_lookup", "description": "查询订单状态",
                "parameters": {"number": "string"}},
               {"name": "notify_user", "description": "给用户发消息",
                "parameters": {"phone": "string", "text": "string"}}],
}


def tools_text(family: str) -> str:
    return "工具列表：" + json.dumps({"tools": TOOLS[family]}, ensure_ascii=False,
                                    separators=(",", ":"))


def row(family: str, goal: str, params: dict, expected: str, max_steps: int) -> dict:
    user = tools_text(family) + "；目标：" + goal
    return {
        "schema": SCHEMA, "id": "", "capability": "tools", "subject": "tools",
        "category": f"p0-planning-{family}", "format": "tool",
        "messages": [{"role": "user", "content": user}],
        "answer_spans": [], "split": "probe", "source_origin_class": "synthetic",
        "quality_status": "planning-probe-v1", "training_ready": False,
        "deployment": False,
        "metadata": {"family": family, "env": family, "params": params,
                     "expected": expected, "max_steps": max_steps},
        "provenance": {"generator": "scripts/build_planning_probe.py"},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-family", type=int, default=40)
    ap.add_argument("--seed", type=int, default=20261223)
    ap.add_argument("--vocab", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    if (out / "planning.probe.jsonl").exists():
        raise SystemExit(f"refusing to overwrite {out}")
    out.mkdir(parents=True, exist_ok=True)
    vocab = set(Path(args.vocab).read_text(encoding="utf-8", newline="")) | {" ", "\n"}
    rng = random.Random(args.seed)
    rows = []

    for _ in range(args.per_family):
        a, b, c = rng.randint(100, 9999), rng.randint(100, 9999), rng.randint(10, 999)
        goal = (f"先算{a}加{b}，再把结果加{c}，最后给出最终结果。")
        rows.append(row("add_chain", goal, {"a": a, "b": b, "c": c},
                        str(a + b + c), 3))

    for _ in range(args.per_family):
        src = "/home/" + rng.choice(["a", "b", "c", "d"]) + ".txt"
        dst = "/home/" + rng.choice(["x", "y", "z", "w"]) + ".txt"
        content = rng.choice(["春天来了", "今天有雨", "作业写完", "小鸟飞走"])
        goal = f"读取{src}的内容，把同样的内容写入{dst}，然后回答已完成。"
        rows.append(row("file_chain", goal, {"src": src, "dst": dst, "content": content},
                        "已完成", 4))

    for _ in range(args.per_family):
        number = "A" + str(rng.randint(1000, 9999))
        phone = "138" + "".join(str(rng.randint(0, 9)) for _ in range(8))
        status = rng.choice(["已发货", "待付款"])
        goal = f"查询订单{number}。如果已发货，就发短信给{phone}说已发货；否则直接回答已跳过。"
        rows.append(row("branch", goal, {"number": number, "phone": phone, "status": status},
                        "已发货" if status == "已发货" else "已跳过", 3))

    rng.shuffle(rows)
    for i, r in enumerate(rows):
        r["id"] = f"planning-{i:04d}"
        for m in r["messages"]:
            bad = sorted({ch for ch in m["content"] if ch not in vocab})
            assert not bad, (r["id"], bad)
            assert "\n" not in m["content"] and "\r" not in m["content"]
    path = out / "planning.probe.jsonl"
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
    manifest = {"schema": "planning-v1", "rows": len(rows),
                "families": {f: args.per_family for f in TOOLS},
                "files": {"planning.probe.jsonl": {
                    "rows": len(rows),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}},
                "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "deployment": False}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(f"wrote {len(rows)} planning probe rows to {out}")


if __name__ == "__main__":
    main()
