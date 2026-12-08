#!/usr/bin/env python3
"""Filter the public ReIceCream/zuowen essay corpus into course rows.

No teacher model is involved: the corpus is used as-is, filtered with the same
thresholds the essay rubric measures (length, sentence endings, character
variety), and paired with either an extracted title, a salient-topic title, or
a free-topic prompt. Paragraph breaks are collapsed to single spaces; the shard
files keep the originals and every row records its source ID and newline count.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"
SOURCE_URL = "https://huggingface.co/datasets/ReIceCream/zuowen"
LICENSE = "CC-BY-NC-4.0"

# Salient topics: the noun alone is a legitimate essay title (《妈妈》《春天》).
TOPICS = [
    "妈妈", "爸爸", "爷爷", "奶奶", "外婆", "外公", "老师", "同学", "朋友", "姐姐",
    "弟弟", "妹妹", "哥哥", "童年", "家乡", "故乡", "校园", "春天", "夏天", "秋天",
    "冬天", "春节", "中秋", "读书", "书", "音乐", "体育", "旅行", "梦想", "成长",
    "母爱", "父爱", "友情", "生命", "时间", "幸福", "快乐", "感动", "感谢", "感恩",
    "坚持", "勇气", "希望", "阳光", "雨", "雪", "风", "月亮", "星星", "大海",
    "森林", "小动物", "小猫", "小狗", "花", "树", "桥", "路", "食堂", "教室",
]
SENT_END = "。！？"
BAD_MARKERS = ("http", "www.", "作文网", "字数：", "字数（", "字数(", "【", "】",
               "编辑：", "责任编辑", "（完）")
TITLE_PREFIX = re.compile(r"^(?:题目|标题)\s*[：:]\s*(.+)$")
TITLE_BOOK = re.compile(r"^《([^》]{1,20})》\s*$")
# Variant glyphs that the 5,188-char training vocabulary lacks.
PUNCT_MAP = {"―": "—", "﹏": "～", "～": "~", "‧": "·", "・": "·",
             "﹑": "、", "．": "。", "％": "%", "＆": "&"}


def normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t　]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def unify_punct(text: str, vocab: set[str]) -> str:
    for src, dst in PUNCT_MAP.items():
        if dst in vocab:
            text = text.replace(src, dst)
    return text


def to_single_line(text: str) -> str:
    return re.sub(r"\s*\n\s*", " ", text).strip()


def extract_title(lines: list[str]) -> str:
    if not lines:
        return ""
    first = lines[0].strip()
    m = TITLE_PREFIX.match(first)
    if m:
        return m.group(1).strip(" 《》")
    m = TITLE_BOOK.match(first)
    if m:
        return m.group(1).strip()
    if len(first) <= 14 and not any(ch in first for ch in "。，！？；：、,.!?;:"):
        return first
    return ""


def topic_title(text: str) -> str:
    # Only when one topic dominates and opens the essay; broader keyword hits
    # produced titles that contradicted the body (《雪》 for a playground piece).
    counts = sorted(((text.count(t), t) for t in TOPICS), reverse=True)
    best_n, best = counts[0]
    second_n = counts[1][0] if len(counts) > 1 else 0
    if best_n >= 4 and best_n >= 2 * second_n and best in text[:80]:
        return best
    return ""


def row(row_id, prompt, content, title_kind, src_id, newlines, sha, family):
    return {
        "schema": SCHEMA, "id": row_id, "capability": "essay",
        "category": "essay.public-v1", "subject": "essay",
        "format": title_kind,
        "messages": [{"role": "user", "content": prompt},
                     {"role": "assistant", "content": content}],
        "answer_spans": [], "split": "train",
        "source_origin_class": "external",
        "quality_status": "programmatic-filtered-public-essay-v1",
        "training_ready": True, "deployment": False,
        "metadata": {"family": title_kind, "source": "zuowen-hf",
                     "source_id": src_id, "collapsed_newlines": newlines,
                     "license": LICENSE},
        "provenance": {"generator": "scripts/build_essay_public_v1.py",
                       "generator_sha256": sha, "source_url": SOURCE_URL},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shards", type=Path, required=True)
    ap.add_argument("--checkpoint", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--eval", type=Path, required=True)
    ap.add_argument("--existing", action="append", default=[])
    ap.add_argument("--min-chars", type=int, default=300)
    ap.add_argument("--max-chars", type=int, default=900)
    ap.add_argument("--min-sentences", type=int, default=5)
    ap.add_argument("--min-unique", type=int, default=80)
    ap.add_argument("--limit", type=int, default=60000)
    args = ap.parse_args()

    if (args.out / "essay.public.train.jsonl").exists():
        raise SystemExit(f"refusing to overwrite {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)

    vocab = set(json.load(open(args.checkpoint, encoding="utf-8"))["vocabulary"])
    vocab |= {" ", "\n"}

    blocked = set()
    for path in [args.eval, *args.existing]:
        for line in open(path, encoding="utf-8"):
            if not line.strip():
                continue
            r = json.loads(line)
            body = r["messages"][-1]["content"]
            blocked.add(hashlib.sha256(normalize(body).encode()).hexdigest())
            blocked.add(normalize(body)[:60])

    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    stats = collections.Counter()
    reasons = collections.Counter()
    rows, seen = [], set()
    ledger = []

    shard_files = sorted(args.shards.glob("*.jsonl"))
    for shard in shard_files:
        for line in open(shard, encoding="utf-8"):
            stats["raw"] += 1
            rec = json.loads(line)
            src_id, raw = rec.get("ID"), rec.get("content") or ""
            if not isinstance(raw, str) or not raw:
                reasons["empty"] += 1
                continue
            text = unify_punct(normalize(raw), vocab)
            lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
            body = to_single_line(text)
            n = len(body)
            if n < args.min_chars:
                reasons["too_short"] += 1
                continue
            if n > args.max_chars:
                reasons["too_long"] += 1
                continue
            if any(marker in body for marker in BAD_MARKERS):
                reasons["marker"] += 1
                continue
            if sum(body.count(ch) for ch in SENT_END) < args.min_sentences:
                reasons["few_sentences"] += 1
                continue
            if len(set(body)) < args.min_unique:
                reasons["low_variety"] += 1
                continue
            if not set(body) <= vocab:
                reasons["oov"] += 1
                continue
            digest = hashlib.sha256(body.encode()).hexdigest()
            if digest in blocked or body[:60] in blocked:
                reasons["eval_or_train_overlap"] += 1
                continue
            if digest in seen:
                reasons["duplicate"] += 1
                continue
            seen.add(digest)
            stats["kept"] += 1

            title = extract_title(lines)
            if title and len(lines) > 1:
                without_heading = to_single_line(" ".join(lines[1:]))
                if len(without_heading) >= args.min_chars:
                    body = without_heading
            if title:
                kind = "title"
                prompt = f"请以《{title}》为题写一篇作文。"
            else:
                topic = topic_title(body)
                if topic:
                    kind = "topic"
                    prompt = f"请以《{topic}》为题写一篇作文。"
                else:
                    kind = "free"
                    prompt = "请写一篇作文，题目自拟。"
            newlines = text.count("\n")
            rid = f"essay-public-{len(rows):06d}"
            rows.append(row(rid, prompt, body, kind, src_id, newlines, sha, kind))
            ledger.append({"id": rid, "source_id": src_id,
                           "sha256": digest, "collapsed_newlines": newlines,
                           "shard": shard.name})
            if len(rows) >= args.limit:
                break
        if len(rows) >= args.limit:
            break

    out_path = args.out / "essay.public.train.jsonl"
    with open(out_path, "x", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(args.out / "paragraph-ledger.jsonl", "x", encoding="utf-8", newline="\n") as fh:
        for item in ledger:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")

    lengths = [len(r["messages"][1]["content"]) for r in rows]
    forms = collections.Counter(r["format"] for r in rows)
    manifest = {
        "schema": "essay-public-v1", "deployment": False, "training_ready": True,
        "source": SOURCE_URL, "license": LICENSE,
        "filters": {"min_chars": args.min_chars, "max_chars": args.max_chars,
                    "min_sentences": args.min_sentences,
                    "min_unique": args.min_unique,
                    "chinese_vocab_only": True},
        "raw_shards": len(shard_files), "counts": dict(stats),
        "reasons": dict(reasons), "forms": dict(forms),
        "chars": {"min": min(lengths), "median": sorted(lengths)[len(lengths) // 2],
                  "max": max(lengths)},
        "files": {
            "essay.public.train.jsonl": {
                "rows": len(rows),
                "sha256": hashlib.sha256(out_path.read_bytes()).hexdigest()},
            "paragraph-ledger.jsonl": {
                "rows": len(ledger),
                "sha256": hashlib.sha256((args.out / "paragraph-ledger.jsonl").read_bytes()).hexdigest()},
        },
        "generator_sha256": sha,
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "forms": dict(forms),
                      "counts": dict(stats), "reasons": dict(reasons)},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
