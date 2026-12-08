#!/usr/bin/env python3
"""Build needle-in-document rows for long-context training and probing.

A fact sentence is placed at a random position inside filler prose assembled
from existing essays, and the question asks for that fact. This forces the
model to retrieve from an arbitrary distance instead of relying on recency.
All text is single-line and restricted to the checkpoint vocabulary.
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

NAMES = ["小明", "小红", "李华", "王芳", "张伟", "刘洋", "陈静", "赵磊",
         "孙悦", "周航", "吴敏", "郑凯"]
PROBE_NAMES = ["林晓", "何雨", "高扬", "马宁", "徐婷", "朱峰", "胡月", "罗川"]

BIRTHDAYS = ["3月14日", "7月9日", "11月2日", "5月21日", "9月30日", "1月17日",
             "4月8日", "6月25日", "8月11日", "10月4日", "12月19日", "2月28日"]
CITIES = ["青石街", "柳树巷", "松林路", "白杨路", "河畔小区", "南门胡同"]
ROOMS = ["二号抽屉", "蓝色盒子", "书架第二层", "衣柜左边", "窗台下面", "门后的袋子里"]

FAMILIES = [
    ("birthday", "生日", BIRTHDAYS,
     ["{n}的生日是哪一天？", "{n}什么时候过生日？", "请回答：{n}的生日。"],
     "{n}的生日是{v}。"),
    ("address", "住址", [c + str(i) + "号" for c in CITIES for i in (3, 8, 12, 17, 23, 46)],
     ["{n}家住在哪里？", "{n}家的地址是什么？", "请回答：{n}住在什么地方。"],
     "{n}家住在{v}。"),
    ("keepsake", "纪念章", ROOMS,
     ["{n}把纪念章放在哪里？", "纪念章在{?}哪里？", "请回答：{n}的纪念章放在什么地方。"],
     "{n}把纪念章放在{v}。"),
]


def load_filler(paths: list[Path], vocab: set[str]) -> list[str]:
    sentences = []
    for path in paths:
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            if line.startswith("{"):
                obj = json.loads(line)
                text = obj.get("content") or obj.get("text") or ""
            elif "正文：" in line:
                text = line.split("正文：", 1)[1]
            else:
                text = line
            for sent in re.split(r"(?<=[。！？])", text):
                sent = sent.strip()
                if 8 <= len(sent) <= 80 and set(sent) <= vocab:
                    sentences.append(sent)
    if not sentences:
        raise SystemExit("no usable filler sentences")
    return sentences


def build_doc(filler: list[str], rng: random.Random, target: int, needle: str) -> tuple[str, int]:
    body = []
    size = 0
    while size < target:
        sent = rng.choice(filler)
        body.append(sent)
        size += len(sent)
    text = "".join(body)[:max(target, len(needle) + 20)]
    pos = rng.randint(5, max(5, len(text) - len(needle) - 5))
    return text[:pos] + needle + text[pos:], pos


def add_distractor(text: str, needle_pos: int, needle_len: int, distractor: str,
                   rng: random.Random) -> str:
    # Never split the needle: the answer must stay retrievable verbatim.
    end = len(text) - len(distractor)
    lo, hi = needle_pos - len(distractor) - 1, needle_pos + needle_len + 1
    choices = []
    if lo > 0:
        choices.append(rng.randint(0, min(lo, end)))
    if hi < end:
        choices.append(rng.randint(max(0, hi), end))
    if not choices:
        return text
    at = rng.choice(choices)
    return text[:at] + distractor + text[at:]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--filler", action="append", required=True)
    ap.add_argument("--checkpoint", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--rows", type=int, default=600)
    # 7,800 plus the question/answer/prefix stays under the 8,192-token context;
    # the trainer truncates from the end and would otherwise drop the answer.
    ap.add_argument("--lengths", default="512,1024,2048,4096,7800")
    ap.add_argument("--seed", type=int, default=20261215)
    ap.add_argument("--probe", action="store_true",
                    help="held-out names/values for measuring, not training")
    args = ap.parse_args()

    if (args.out / "long-context.train.jsonl").exists() or \
            (args.out / "long-context.probe.jsonl").exists():
        raise SystemExit(f"refusing to overwrite {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)

    vocab = set(json.load(open(args.checkpoint, encoding="utf-8"))["vocabulary"]) | {" ", "\n"}
    filler = load_filler([Path(p) for p in args.filler], vocab)
    rng = random.Random(args.seed)
    names = PROBE_NAMES if args.probe else NAMES
    lengths = [int(x) for x in args.lengths.split(",")]
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows, seen, by_len = [], set(), collections.Counter()

    for length in lengths:
        for _ in range(args.rows):
            family, label, values, questions, template = rng.choice(FAMILIES)
            name = rng.choice(names)
            value = rng.choice(values)
            needle = template.format(n=name, v=value)
            question = rng.choice(questions).replace("{?}", "").format(n=name)
            # A same-type distractor keeps the question from being answerable
            # by matching the only number in the document.
            other = rng.choice([n for n in names if n != name])
            distractor = template.format(n=other, v=rng.choice(values))
            doc, needle_pos = build_doc(filler, rng, length, needle)
            doc = add_distractor(doc, needle_pos, len(needle), distractor, rng)
            doc = re.sub(r"\s+", " ", doc)
            user = f"资料：{doc} 问题：{question}"
            answer = value
            if not set(user + answer) <= vocab:
                continue
            digest = hashlib.sha256(user.encode()).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            rid = f"long-context-{len(rows):05d}"
            rows.append({
                "schema": SCHEMA, "id": rid, "capability": "reading",
                "category": f"p0-long-context-{family}", "subject": "reading",
                "format": "needle",
                "messages": [{"role": "user", "content": user},
                             {"role": "assistant", "content": f"答案：{answer}。"}],
                "answer_spans": [],
                "split": "probe" if args.probe else "train",
                "source_origin_class": "synthetic", "quality_status": "needle-built-v1",
                "training_ready": not args.probe, "deployment": False,
                "metadata": {"family": family, "target_chars": length,
                             "doc_chars": len(doc)},
                "provenance": {"generator": "scripts/build_long_context_v1.py",
                               "generator_sha256": sha, "seed": args.seed},
            })
            by_len[length] += 1

    name = "long-context.probe.jsonl" if args.probe else "long-context.train.jsonl"
    out = args.out / name
    with open(out, "x", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest = {"schema": "long-context-v1", "probe": args.probe,
                "rows": len(rows), "by_length": dict(by_len), "filler": args.filler,
                "files": {name: {"rows": len(rows),
                                 "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}},
                "generator_sha256": sha, "deployment": False}
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "by_length": dict(by_len)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
