#!/usr/bin/env python3
"""Long-context families beyond the single-turn needle: tool returns, reading,
and long multi-turn chat. All text stays in the checkpoint vocabulary and on a
single line per message; the trainer still requires that.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import re
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"

CITIES = ["南京", "杭州", "苏州", "武汉", "成都", "西安", "长沙", "青岛",
          "厦门", "大连", "昆明", "合肥"]
STATUS = ["已完成", "处理中", "已取消", "待审核", "已发货"]
FIELDS = [("编号", None), ("城市", CITIES), ("状态", STATUS),
          ("金额", [str(n) + "元" for n in (12, 35, 68, 99, 120, 246, 358)])]

CHAT_FILLER = [
    "今天天气不错，我们下午去操场走走吧。",
    "老师说明天的课要带练习本。",
    "你上次说的那本书我找到了。",
    "午饭吃了面条，味道还可以。",
    "周末我打算去看望外婆。",
    "作业里有一道题我还没想明白。",
    "教室后面的绿植该浇水了。",
    "放学路上看到了两只小猫。",
    "下午的体育课换到了第三节。",
    "妈妈让我放学后顺路买一瓶酱油。",
    "同桌新买了一个蓝色的文具盒。",
    "广播里说明天可能下雨。",
    "我把昨天借的书还给了图书馆。",
    "班里下周要办一次读书分享会。",
    "爷爷打电话来问我的学习情况。",
    "晚自习前我们一起去食堂吃饭。",
]
CHAT_REPLIES = ["好的。", "我记住了。", "嗯，我们继续。", "明白了。", "可以呀。"]


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]


def in_vocab(text: str, vocab: set[str]) -> bool:
    return set(text) <= vocab


def tool_doc(rng: random.Random, target: int, focus: int, field: str,
             vocab: set[str]) -> tuple[str, str, str]:
    """Return (json_text, question, answer) with every record carrying the field."""
    values = dict(FIELDS)[field] or CITIES
    records, question, answer = {}, "", ""
    size = 2
    index = 0
    while size < target:
        index += 1
        rec = {"编号": str(rng.randint(1000, 9999)), "城市": rng.choice(CITIES),
               "状态": rng.choice(STATUS),
               "金额": rng.choice(dict(FIELDS)["金额"])}
        if index == focus:
            rec[field] = rng.choice(values)
            question = f"记录{index}的{field}是什么？"
            answer = rec[field]
        records[f"记录{index}"] = rec
        size += 40
    if not question:
        raise ValueError("focus record beyond generated range")
    text = json.dumps(records, ensure_ascii=False)
    if not in_vocab(text, vocab):
        raise ValueError("tool doc outside vocabulary")
    return text, question, answer


def reading_case(rng: random.Random, cmrc: list[dict], vocab: set[str]) -> tuple[str, str, str]:
    row = rng.choice(cmrc)
    user = row["messages"][0]["content"]
    passage_part, _, question = user.rpartition("问题：")
    passage = passage_part.split("短文：", 1)[-1].strip()
    answer = row["messages"][1]["content"].strip()
    if not question or not passage or not in_vocab(passage + question + answer, vocab):
        return "", "", ""
    return passage, question, answer


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--filler", required=True)
    ap.add_argument("--cmrc", required=True)
    ap.add_argument("--checkpoint", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--rows", type=int, default=400)
    ap.add_argument("--lengths", default="1024,2048,4096,7800")
    ap.add_argument("--seed", type=int, default=20261217)
    ap.add_argument("--probe", action="store_true")
    args = ap.parse_args()

    name = "long-context-v2.probe.jsonl" if args.probe else "long-context-v2.train.jsonl"
    if (args.out / name).exists():
        raise SystemExit(f"refusing to overwrite {args.out / name}")
    args.out.mkdir(parents=True, exist_ok=True)

    vocab = set(json.load(open(args.checkpoint, encoding="utf-8"))["vocabulary"]) | {" ", "\n"}
    filler = [line.strip() for line in open(args.filler, encoding="utf-8")
              if 8 <= len(line.strip()) <= 80 and in_vocab(line.strip(), vocab)]
    cmrc = [r for r in read_jsonl(Path(args.cmrc)) if r.get("category") == "reading"]
    cmrc = [r for r in cmrc if in_vocab(r["messages"][0]["content"] + r["messages"][1]["content"], vocab)]
    rng = random.Random(args.seed)
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows, seen, by_family = [], set(), collections.Counter()

    for length in [int(x) for x in args.lengths.split(",")]:
        for _ in range(args.rows):
            family = rng.choice(["tool", "reading", "chat"])
            try:
                if family == "tool":
                    field = rng.choice([f for f, _ in FIELDS])
                    focus = rng.randint(2, max(2, length // 45))
                    body, question, answer = tool_doc(rng, length, focus, field, vocab)
                    user = f"工具返回：{body} 问题：{question}"
                    messages = [{"role": "user", "content": user},
                                {"role": "assistant", "content": f"答案：{answer}。"}]
                elif family == "reading":
                    passage, question, answer = reading_case(rng, cmrc, vocab)
                    if not passage:
                        continue
                    extra = []
                    while sum(len(x) for x in extra) < length:
                        extra.append(rng.choice(filler))
                    doc = "".join(extra[:max(1, len(extra))])
                    at = rng.randint(0, max(0, len(doc) - len(passage)))
                    doc = doc[:at] + passage + doc[at:]
                    user = f"资料：{doc} 问题：{question}"
                    messages = [{"role": "user", "content": user},
                                {"role": "assistant", "content": f"答案：{answer}。"}]
                else:
                    # Long multi-turn: the fact is stated early, asked at the end.
                    fact_field = rng.choice([f for f, _ in FIELDS])
                    fact_value = rng.choice(dict(FIELDS)[fact_field] or CITIES)
                    messages = [{"role": "user",
                                 "content": f"请你记住一件事：我的{fact_field}是{fact_value}。我们随便聊几句。"},
                                {"role": "assistant", "content": rng.choice(CHAT_REPLIES)}]
                    size = len(messages[0]["content"])
                    # Leave room for per-turn 问/答 labels inside the 8,192 context.
                    while size < length - 250 and len(messages) < 240:
                        turn = "".join(rng.sample(CHAT_FILLER, k=min(8, len(CHAT_FILLER))))
                        messages.append({"role": "user", "content": turn})
                        reply = rng.choice(CHAT_REPLIES)
                        messages.append({"role": "assistant", "content": reply})
                        size += len(turn) + len(reply)
                    messages.append({"role": "user", "content": f"我的{fact_field}是什么？"})
                    messages.append({"role": "assistant", "content": f"答案：{fact_value}。"})
                    user = messages[0]["content"] + f" 问题：我的{fact_field}是什么？"
                    answer = fact_value
            except ValueError:
                continue
            if not all(in_vocab(m["content"], vocab) for m in messages):
                continue
            if any("\n" in m["content"] for m in messages):
                continue
            # Persona (~40) + 问/答 labels + EOS must stay inside 8,192.
            if sum(len(m["content"]) + 3 for m in messages) + 48 > 8140:
                continue
            digest = hashlib.sha256(json.dumps(messages, ensure_ascii=False).encode()).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            rid = f"long-v2-{len(rows):05d}"
            rows.append({
                "schema": SCHEMA, "id": rid, "capability": "reading",
                "category": f"p0-long-{family}", "subject": "reading",
                "format": f"long-{family}",
                "messages": messages, "answer_spans": [],
                "split": "probe" if args.probe else "train",
                "source_origin_class": "synthetic", "quality_status": "long-context-v2",
                "training_ready": not args.probe, "deployment": False,
                "metadata": {"family": family, "target_chars": length},
                "provenance": {"generator": "scripts/build_long_context_v2.py",
                               "generator_sha256": sha, "seed": args.seed},
            })
            by_family[family] += 1

    out = args.out / name
    with open(out, "x", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest = {"schema": "long-context-v2", "probe": args.probe, "rows": len(rows),
                "by_family": dict(by_family), "source": {"filler": args.filler, "cmrc": args.cmrc},
                "files": {name: {"rows": len(rows),
                                 "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}},
                "generator_sha256": sha, "deployment": False}
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "by_family": dict(by_family)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
