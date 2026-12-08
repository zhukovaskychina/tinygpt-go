#!/usr/bin/env python3
"""Freeze 18k tool + 18k chat + 18k essay rows from the untagged corpus."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_replay_v1 import row_length

TAG = re.compile(r"【[^】]+】")
PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"
CHAT_MARKERS = ("你叫什么", "你读几年级", "你爸爸", "你在哪个城市", "聊聊天",
                "你喜欢什么", "你好，今天", "你平时喜欢", "你学过")
ESSAY_MARKERS = ("写一篇", "作文", "写一段", "写一个故事", "写一段话")
TOOLS = {"add", "multiply", "get_time"}


def row_key(row: dict) -> str:
    return hashlib.sha256(json.dumps(row["messages"], ensure_ascii=False).encode()).hexdigest()


def tool_names(row: dict) -> list[str]:
    names = []
    for message in row["messages"]:
        if "调用：" not in message.get("content", ""):
            continue
        try:
            names.append(json.loads(message["content"].split("调用：", 1)[1].splitlines()[0]).get("name"))
        except (json.JSONDecodeError, IndexError):
            return []
    return names


def classify(row: dict):
    messages = row["messages"]
    if any(TAG.search(m.get("content", "")) for m in messages):
        return None
    if any("调用：" in m.get("content", "") for m in messages):
        names = tool_names(row)
        return "tool" if names and all(name in TOOLS for name in names) else None
    user = messages[0].get("content", "")
    last = messages[-1].get("content", "")
    if any(marker in user for marker in ESSAY_MARKERS) and len(last) >= 80:
        return "essay"
    if (any(marker in user for marker in CHAT_MARKERS)
            and not any(bad in last for bad in ("等于", "答案：", "推导：", "调用："))
            and 2 <= len(last) <= 200):
        return "chat"
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--per-kind", type=int, default=18000)
    ap.add_argument("--tool-count", type=int)
    ap.add_argument("--chat-count", type=int)
    ap.add_argument("--essay-count", type=int)
    ap.add_argument("--require-multiply", action="store_true")
    ap.add_argument("--max-seq", type=int, default=768)
    ap.add_argument("--seed", default="20261203-natural")
    ap.add_argument("--allow-short", action="store_true")
    args = ap.parse_args()
    counts = {"tool": args.tool_count or args.per_kind,
              "chat": args.chat_count or args.per_kind,
              "essay": args.essay_count or args.per_kind}
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    persona = json.loads(Path("data/persona/rabbit.json").read_text(encoding="utf-8"))
    prefix = PREFIX.format(**persona)
    pools = {"tool": [], "chat": [], "essay": []}
    seen = set()
    source_digest = hashlib.sha256()
    with args.src.open("rb") as source:
        for block in iter(lambda: source.read(1 << 20), b""):
            source_digest.update(block)
    source_sha = source_digest.hexdigest()
    for line in args.src.open(encoding="utf-8"):
        if not line.strip():
            continue
        row = json.loads(line)
        kind = classify(row)
        if kind is None:
            continue
        if kind == "tool" and args.require_multiply and "multiply" not in tool_names(row):
            continue
        key = row_key(row)
        if key in seen:
            continue
        if row_length(row, prefix) > args.max_seq:
            continue
        seen.add(key)
        row = dict(row)
        row.pop("group", None)
        row.pop("counterfactual_group", None)
        pools[kind].append(row)
    selected = []
    manifest = {"source": str(args.src), "source_sha256": source_sha,
                "seed": args.seed, "per_kind": args.per_kind,
                "max_seq": args.max_seq, "pools": {}, "selected": {}}
    for kind in ("tool", "chat", "essay"):
        rows = sorted(pools[kind], key=lambda row: hashlib.sha256(
            f"{args.seed}|{kind}|{row_key(row)}".encode()).hexdigest())
        take = rows[:counts[kind]]
        manifest["pools"][kind] = len(rows)
        manifest["selected"][kind] = len(take)
        selected.extend(take)
    if len(selected) != sum(counts.values()) and not args.allow_short:
        raise SystemExit(f"not enough rows: {manifest['pools']}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with args.out.open("wb") as handle:
        for row in selected:
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            handle.write(raw)
            digest.update(raw)
    manifest["rows"] = len(selected)
    manifest["output_sha256"] = digest.hexdigest()
    args.out.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
