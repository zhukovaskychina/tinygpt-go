#!/usr/bin/env python3
"""Build a multi-turn chat pool from LCCC-base (space-tokenised JSONL.gz).

Each LCCC line is a list of alternating utterances.  We keep 1-4 exchanges,
drop identity claims that would contradict the fixed persona, filter unsafe
and noisy turns, and emit tinygpt-course-row-v1 rows with full message lists.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

CJK = r"一-鿿　-〿＀-￯"
IDENTITY = re.compile(r"我叫|我住|我今年|我读|我上小学|我爸爸|我妈妈|你叫什么|你几岁|你住哪|你读几年级|你爸爸")
BAD = re.compile(r"http|www\.|@|#|【|】|�|\n|\r")
REPEAT = re.compile(r"(.)\1{4,}")
ADULT = re.compile(r"色情|性交|裸体|约炮|做爱|黄片|操你|傻逼|他妈|妓女|嫖")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def despace(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(rf"(?<=[{CJK}])\s+", "", text)
    text = re.sub(rf"\s+(?=[{CJK}])", "", text)
    return text


def good_turn(text: str, vocab: set[str]) -> bool:
    if not (2 <= len(text) <= 80):
        return False
    if BAD.search(text) or REPEAT.search(text) or ADULT.search(text):
        return False
    if IDENTITY.search(text):
        return False
    if not re.search(rf"[{CJK}]", text):
        return False
    if vocab and any(ch not in vocab for ch in text):
        return False
    return True


def row(item: list[str], rid: str) -> dict:
    messages = []
    for i, text in enumerate(item):
        messages.append({"role": "user" if i % 2 == 0 else "assistant", "content": text})
    spans = [{"message_index": i, "start": 0, "end": len(m["content"])}
             for i, m in enumerate(messages) if m["role"] == "assistant"]
    return {
        "schema": "tinygpt-course-row-v1", "id": rid,
        "capability": "chat.multiturn", "category": "chat.mt", "subject": "chat",
        "format": "multiturn", "messages": messages, "answer_spans": spans,
        "split": "train", "source_origin_class": "new",
        "quality_status": "programmatic-lccc-v1", "training_ready": True,
        "deployment": False,
        "metadata": {"source": "lccc-base", "turns": len(messages)},
        "provenance": {"generator": "scripts/build_chat_multiturn_lccc.py"},
    }


def collect(path: Path, cap: int, seen: set[str], vocab: set[str]) -> list[dict]:
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if len(rows) >= cap:
                break
            try:
                dialog = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(dialog, list) or len(dialog) % 2:
                continue
            if not (2 <= len(dialog) <= 8):
                continue
            turns = [despace(str(t)) for t in dialog]
            if not all(good_turn(t, vocab) for t in turns):
                continue
            total = sum(len(t) for t in turns)
            if not (20 <= total <= 400):
                continue
            key = "\u0001".join(turns)
            if key in seen:
                continue
            seen.add(key)
            rows.append(row(turns, f"chat-mt-{len(rows):06d}"))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", required=True)
    ap.add_argument("--valid", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--train-cap", type=int, default=20000)
    ap.add_argument("--dev-cap", type=int, default=1000)
    ap.add_argument("--vocab-from", default="", help="checkpoint whose char vocab must cover every row")
    ap.add_argument("--tools", default="", help="dir containing torch_gpt.py for --vocab-from")
    args = ap.parse_args()

    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    train_src, valid_src = Path(args.train), Path(args.valid)
    vocab: set[str] = set()
    if args.vocab_from:
        sys.path.insert(0, str(Path(args.tools).resolve()))
        import torch_gpt as tg
        _, vocab_list, _ = tg.read_checkpoint(args.vocab_from)
        vocab = set(vocab_list)
        print(f"vocab_size={len(vocab)}", flush=True)
    seen: set[str] = set()
    train = collect(train_src, args.train_cap, seen, vocab)
    dev = collect(valid_src, args.dev_cap, seen, vocab)
    out.mkdir(parents=True)
    for name, rows in (("chat.train.jsonl", train), ("chat.dev.jsonl", dev)):
        with (out / name).open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")

    turns = sorted(r["metadata"]["turns"] for r in train)
    lens = sorted(sum(len(m["content"]) for m in r["messages"]) for r in train)
    manifest = {
        "schema": "chat-multiturn-lccc-v1", "deployment": False,
        "rows": {"train": len(train), "dev": len(dev)},
        "turns": {"min": turns[0], "median": turns[len(turns) // 2], "max": turns[-1]},
        "chars": {"min": lens[0], "median": lens[len(lens) // 2], "max": lens[-1]},
        "sha256": {"chat.train.jsonl": sha(out / "chat.train.jsonl"),
                   "chat.dev.jsonl": sha(out / "chat.dev.jsonl")},
        "sources_sha256": {"lccc_base_train": sha(train_src),
                           "lccc_base_valid": sha(valid_src)},
        "filters": [
            "1-4 exchanges, even turn count",
            "2-80 chars per turn, 20-400 chars total",
            "no URL/@/#/【】/U+FFFD/newline",
            "no 5+ repeated same char, no adult blocklist",
            "no first-person identity claims (name/city/grade/parents)",
            "all characters present in the init checkpoint vocab",
            "dedupe by exact turn sequence",
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
