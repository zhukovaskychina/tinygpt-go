#!/usr/bin/env python3
"""Long-context v3: new name/value pools plus a two-needle discrimination task.

Same contract as v1: one fact hidden in filler prose, question asks for it,
answer is the fact value. v3 adds:

- disjoint name pools (train/probe) and new value pools, so no row repeats a
  v1/v2 name-value pair;
- a two-needle family: two different people's facts are both present and the
  question asks about one, so matching "the only number" is not enough;
- lengths 512/1024/2048/4096/7000.

Rows are single-line and restricted to the checkpoint vocabulary.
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

NAMES = ["唐宇", "冯佳", "韩雪", "曹阳", "邓琳", "梁晨", "宋佳", "谢宁"]
PROBE_NAMES = ["袁野", "潘晨", "龚雪", "侯明", "邹琳", "熊涛", "孟佳", "秦川"]
BIRTHDAYS = ["3月2日", "6月18日", "9月7日", "12月24日", "1月31日", "4月15日",
             "7月28日", "10月11日", "2月5日", "5月9日", "8月21日", "11月16日"]
STREETS = ["梧桐街", "枫叶路", "桂花巷", "竹林路", "石榴街", "海棠巷"]
ROOMS = ["一号书架", "绿色提包", "床头柜", "书桌右边", "阳台花盆下", "大衣口袋里"]
LUNCH = ["面条", "饺子", "米饭", "包子", "粥", "炒饭"]
PETS = ["小狗", "小猫", "兔子", "乌龟", "金鱼", "鹦鹉"]

FAMILIES = [
    ("birthday3", BIRTHDAYS,
     ["{n}的生日是哪一天？", "{n}什么时候过生日？"], "{n}的生日是{v}。"),
    ("address3", [s + str(i) + "号" for s in STREETS for i in (2, 7, 14, 21, 33)],
     ["{n}家住在哪里？", "{n}家的地址是什么？"], "{n}家住在{v}。"),
    ("keepsake3", ROOMS,
     ["{n}把纪念章放在哪里？", "{n}的纪念章放在什么地方？"], "{n}把纪念章放在{v}。"),
    ("lunch3", LUNCH,
     ["{n}午饭吃的是什么？", "{n}中午吃了什么？"], "{n}午饭吃的是{v}。"),
    ("pet3", PETS,
     ["{n}养了什么宠物？", "{n}家养的是什么动物？"], "{n}养的宠物是{v}。"),
]


def load_filler(paths: list[Path], vocab: set[str]) -> list[str]:
    sentences = []
    for path in paths:
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                text = obj.get("content") or obj.get("text") or ""
                if not text:
                    for m in obj.get("messages", []):
                        if m.get("role") == "assistant":
                            text = m["content"]
                            break
            except json.JSONDecodeError:
                text = line
            for sent in re.split(r"(?<=[。！？])", text):
                sent = sent.strip()
                if 8 <= len(sent) <= 80 and set(sent) <= vocab:
                    sentences.append(sent)
    if not sentences:
        raise SystemExit("no usable filler sentences")
    return sentences


def build_doc(filler, rng, target):
    body, size = [], 0
    while size < target:
        sent = rng.choice(filler)
        body.append(sent)
        size += len(sent)
    return "".join(body)[:target]


def insert(text: str, needle: str, rng: random.Random) -> str:
    pos = rng.randint(5, max(5, len(text) - len(needle) - 5))
    return text[:pos] + needle + text[pos:]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--filler", action="append", required=True)
    ap.add_argument("--vocab", required=True, help="plain-text vocabulary file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--rows", type=int, default=5000)
    ap.add_argument("--lengths", default="512,1024,2048,4096,7000")
    ap.add_argument("--seed", type=int, default=20261221)
    ap.add_argument("--probe", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    out_name = "long-context-v3.probe.jsonl" if args.probe else "long-context-v3.train.jsonl"
    if (out / out_name).exists():
        raise SystemExit(f"refusing to overwrite {out / out_name}")
    out.mkdir(parents=True, exist_ok=True)

    vocab = set(Path(args.vocab).read_text(encoding="utf-8", newline="")) | {" ", "\n"}
    filler = load_filler([Path(p) for p in args.filler], vocab)
    rng = random.Random(args.seed)
    names = PROBE_NAMES if args.probe else NAMES
    lengths = [int(x) for x in args.lengths.split(",")]
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows, seen, by_len = [], set(), collections.Counter()

    for length in lengths:
        for _ in range(args.rows // len(lengths)):
            idx = rng.randrange(len(FAMILIES))
            family, values, questions, template = FAMILIES[idx]
            person = rng.choice(names)
            value = rng.choice(values)
            needle = template.format(n=person, v=value)
            question = rng.choice(questions).format(n=person)
            doc = build_doc(filler, rng, max(length, len(needle) + 40))
            if rng.random() < .5:
                # Two-needle discrimination: another person's fact is present
                # too. Insert the distractor first so the needle stays intact.
                other = rng.choice([n for n in names if n != person])
                _f2, values2, _q2, template2 = FAMILIES[(idx + 1) % len(FAMILIES)]
                distractor = template2.format(n=other, v=rng.choice(values2))
                doc = insert(doc, distractor, rng)
                family_out = family + "-two"
            else:
                family_out = family
            doc = insert(doc, needle, rng)
            user = f"资料：{doc} 问题：{question}"
            answer = value
            if not set(user + answer) <= vocab:
                continue
            digest = hashlib.sha256(user.encode()).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            rows.append({
                "schema": SCHEMA, "id": f"long-context-v3-{len(rows):05d}",
                "capability": "reading", "category": f"p0-long-context-{family_out}",
                "subject": "reading", "format": "needle",
                "messages": [{"role": "user", "content": user},
                             {"role": "assistant", "content": f"答案：{answer}。"}],
                "answer_spans": [],
                "split": "probe" if args.probe else "train",
                "source_origin_class": "synthetic", "quality_status": "needle-built-v3",
                "training_ready": not args.probe, "deployment": False,
                "metadata": {"family": family_out, "target_chars": length,
                             "doc_chars": len(doc)},
                "provenance": {"generator": "scripts/build_long_context_v3.py",
                               "generator_sha256": sha, "seed": args.seed},
            })
            by_len[length] += 1

    path = out / out_name
    with open(path, "x", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest = {"schema": "long-context-v3", "probe": args.probe, "rows": len(rows),
                "by_length": dict(by_len), "filler": args.filler,
                "files": {out_name: {"rows": len(rows),
                                 "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}},
                "generator_sha256": sha, "deployment": False}
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "by_length": dict(by_len)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
