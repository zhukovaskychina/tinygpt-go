#!/usr/bin/env python3
"""把 CMRC 2018 转成项目对话格式，并按现有词表过滤。

CMRC 2018 全文使用 5,966 个字符，其中 2,218 个（37%）不在 `data/vocab/unified-v1`
的 4,159 词表里。本脚本只保留"上下文 + 问题 + 答案"完全可被现有词表表示的样本，
作为阶段 5（中文阅读理解）的第一版语料；被排除的部分需要扩词表或字节回退才能使用。

输出格式：user = 短文 + 问题，assistant = 抽取式答案（裸文本，用 -answer-format raw 判分）。
"""

import argparse
import hashlib
import json
from pathlib import Path

PROMPT = "请阅读短文并回答问题。短文：{}问题：{}"


def load_questions(path):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = []
    for section in payload.get("data", []):
        for paragraph in section.get("paragraphs", []):
            context = paragraph["context"]
            for qa in paragraph.get("qas", []):
                answers = qa.get("answers") or []
                if not answers:
                    continue
                rows.append((context, qa["question"], answers[0]["text"], qa["id"]))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-dir", default="data/external/cmrc2018")
    ap.add_argument("--vocab", default="data/vocab/unified-v1/vocabulary.txt")
    ap.add_argument("--out", default="data/cmrc-filtered/v1")
    args = ap.parse_args()

    vocab = set(Path(args.vocab).read_text(encoding="utf-8"))
    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    manifest = {"vocab": args.vocab, "splits": {}}

    for split in ("train", "dev"):
        source = Path(args.source_dir) / f"cmrc2018_{split}.json"
        rows_total = load_questions(source)
        kept = []
        for context, question, answer, qa_id in rows_total:
            text = context + question + answer
            if not set(text) <= vocab:
                continue
            kept.append({
                "id": f"cmrc-{qa_id}",
                "category": "reading",
                "messages": [
                    {"role": "user", "content": PROMPT.format(context, question)},
                    {"role": "assistant", "content": answer},
                ],
            })
        path = root / f"{split}.jsonl"
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            for row in kept:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        manifest["splits"][path.name] = {
            "rows": len(kept),
            "source_rows": len(rows_total),
            "kept_ratio": round(len(kept) / len(rows_total), 4) if rows_total else 0,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        print(path, len(kept), "/", len(rows_total))

    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
