#!/usr/bin/env python3
"""把四类语料合并成统一对话语料，供单一模型联合训练。

每个任务的采样权重由 `category` 字段决定：训练器先按 category 均匀抽类，再在类内
抽行，因此这里不需要手工配权重，四类天然等权。

输出格式与既有 train-chat 数据一致：{id, category, messages, ...}。
"""

import argparse
import hashlib
import json
from pathlib import Path

PERSONA = "data/persona/train-v3.jsonl"
ELEMENTARY = "data/elementary/train.jsonl"
ESSAYS = "data/essays/bnu_train.txt"
REASONING = "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"


def read_jsonl(path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def clean(text):
    return text.replace("\r", " ").replace("\n", " ").strip()


def load_persona():
    rows = []
    for r in read_jsonl(PERSONA):
        msgs = r.get("messages") or []
        if len(msgs) != 2 or msgs[0]["role"] != "user" or msgs[1]["role"] != "assistant":
            continue
        q, a = clean(msgs[0]["content"]), clean(msgs[1]["content"])
        if not q or not a:
            continue
        rows.append({"id": f"persona-{r['id']}", "category": "persona",
                     "messages": [{"role": "user", "content": q},
                                  {"role": "assistant", "content": a}]})
    return rows


def load_elementary():
    rows = []
    for i, r in enumerate(read_jsonl(ELEMENTARY)):
        q, a = clean(str(r.get("question", ""))), clean(str(r.get("answer", "")))
        if not q or not a:
            continue
        rows.append({"id": f"elementary-{i:05d}", "category": "elementary",
                     "messages": [{"role": "user", "content": q},
                                  {"role": "assistant", "content": a}]})
    return rows


def load_essays():
    rows = []
    for i, line in enumerate(Path(ESSAYS).read_text(encoding="utf-8").splitlines()):
        line = clean(line)
        if not line or "正文：" not in line:
            continue
        title_part, body = line.split("正文：", 1)
        body = clean(body)
        if not body:
            continue
        prompt = title_part.strip()
        if not prompt.endswith("。"):
            prompt += "。"
        rows.append({"id": f"essay-{i:05d}", "category": "essay",
                     "messages": [{"role": "user", "content": prompt + "正文："},
                                  {"role": "assistant", "content": body}]})
    return rows


def load_reasoning():
    rows = []
    for r in read_jsonl(REASONING):
        msgs = r.get("messages") or []
        if len(msgs) != 2:
            continue
        q, a = clean(msgs[0]["content"]), clean(msgs[1]["content"])
        if not q or not a:
            continue
        rows.append({"id": f"reasoning-{r['id']}", "category": "reasoning",
                     "task": r.get("task"), "difficulty": r.get("difficulty"),
                     "answer": r.get("answer"),
                     "messages": [{"role": "user", "content": q},
                                  {"role": "assistant", "content": a}]})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/unified-corpus/v1/train.jsonl")
    args = ap.parse_args()

    parts = {
        "persona": load_persona(),
        "elementary": load_elementary(),
        "essay": load_essays(),
        "reasoning": load_reasoning(),
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        for task in ("persona", "elementary", "essay", "reasoning"):
            for row in parts[task]:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                total += 1

    manifest = {
        "sources": {"persona": PERSONA, "elementary": ELEMENTARY,
                    "essay": ESSAYS, "reasoning": REASONING},
        "per_task_rows": {k: len(v) for k, v in parts.items()},
        "total_rows": total,
        "sampling": "train-chat 按 category 均匀抽类、类内抽行，因此四类等权",
        "sha256": hashlib.sha256(out_path.read_bytes()).hexdigest(),
    }
    (out_path.parent / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
