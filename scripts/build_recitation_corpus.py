#!/usr/bin/env python3
"""Build fixed-selection recitation corpora for 唐诗三百首 / 楚辞 / 论语.

Outputs 1024- and 4K-context variants. Splits are by work (for 论语, by
chapter) so all tasks of one work stay in one split. Rows with characters
outside the existing poetry vocabulary are kept but marked, not silently lost.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

PUNCT = "。！？；，、："


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_table(path: Path) -> dict[str, str]:
    table = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            table[parts[0]] = parts[1].split()[0]
    return table


def convert(text: str, phrases: dict[str, str], chars: dict[str, str]) -> str:
    out, i = [], 0
    max_len = max((len(k) for k in phrases), default=0)
    while i < len(text):
        for size in range(min(max_len, len(text) - i), 0, -1):
            chunk = text[i:i + size]
            if chunk in phrases:
                out.append(phrases[chunk])
                i += size
                break
        else:
            ch = text[i]
            out.append(chars.get(ch, ch))
            i += 1
    return "".join(out)


def chunks(body: str, limit: int) -> list[str]:
    if len(body) <= limit:
        return [body]
    out, start = [], 0
    while start < len(body):
        end = min(len(body), start + limit)
        if end < len(body):
            cut = max(body.rfind(p, start, end) for p in PUNCT)
            if cut > start + limit // 2:
                end = cut + 1
        out.append(body[start:end])
        start = end
    return out


def load_works(args) -> list[dict]:
    phrases = load_table(Path(args.phrases))
    chars = load_table(Path(args.chars))
    works = []

    tang = json.loads(Path(args.tang).read_text(encoding="utf-8"))
    seen = set()
    for i, row in enumerate(tang):
        title = convert(row.get("title", ""), phrases, chars)
        author = convert(row.get("author", ""), phrases, chars)
        body = convert("".join(row.get("paragraphs", [])), phrases, chars)
        if not body or body in seen:
            continue
        seen.add(body)
        works.append({"source": "tang300", "work_id": row.get("id") or f"tang-{i}",
                      "title": title, "author": author, "body": body})

    chuci = json.loads(Path(args.chuci).read_text(encoding="utf-8"))
    for i, row in enumerate(chuci):
        title = convert(row.get("title", ""), phrases, chars)
        author = convert(row.get("author", ""), phrases, chars)
        body = convert("".join(row.get("content", [])), phrases, chars)
        if not body or body in seen:
            continue
        seen.add(body)
        works.append({"source": "chuci", "work_id": f"chuci-{i:03d}",
                      "title": title, "author": author, "body": body})

    lunyu = json.loads(Path(args.lunyu).read_text(encoding="utf-8"))
    for chapter in lunyu:
        chapter_name = convert(chapter.get("chapter", ""), phrases, chars)
        work_id = f"lunyu-{chapter_name}"
        for j, paragraph in enumerate(chapter.get("paragraphs", [])):
            body = convert(paragraph, phrases, chars)
            if not body or body in seen:
                continue
            seen.add(body)
            works.append({"source": "lunyu", "work_id": work_id,
                          "title": f"论语·{chapter_name}第{j + 1}则",
                          "author": "孔子及其弟子",
                          "body": body, "passage_index": j})
    counts = Counter((w["title"], w["author"]) for w in works)
    seen_title = Counter()
    for work in works:
        key = (work["title"], work["author"])
        if counts[key] > 1:
            seen_title[key] += 1
            work["title"] = f"{work['title']}（其{seen_title[key]}）"
    return works


def bucket(work_id: str) -> str:
    n = int(sha(work_id.encode())[:8], 16) % 10
    return "train" if n < 8 else ("dev" if n == 8 else "holdout")


def row(work: dict, task: str, user: str, assistant: str, poetry: set[str],
        segment: int = 0) -> dict:
    oov = "".join(sorted(set(assistant) - poetry))
    return {
        "id": f"{work['work_id']}-{task}-{segment}-{sha((user + assistant).encode())[:8]}",
        "task": task,
        "source": work["source"],
        "work_id": work["work_id"],
        "title": work["title"],
        "author": work["author"],
        "messages": [{"role": "user", "content": user},
                     {"role": "assistant", "content": assistant}],
        "assistant_chars": len(assistant),
        "oov_chars": oov,
    }


def build(works: list[dict], poetry: set[str], ctx: int) -> dict[str, list[dict]]:
    splits = defaultdict(list)
    for work in works:
        split = bucket(work["work_id"])
        body = work["body"]
        title, author = work["title"], work["author"]
        limit = 800 if ctx <= 1024 else 4000
        parts = chunks(body, limit)
        if len(body) <= limit:
            splits[split].append(row(work, "recitation", f"背诵《{title}》{author}：", body, poetry))
        else:
            for i, part in enumerate(parts):
                splits[split].append(row(work, "segment-recitation",
                                         f"《{title}》第{i + 1}段，背诵：", part, poetry, i))
        # Continuation: short works split at a punctuation near the middle.
        if len(body) <= limit and len(body) >= 40:
            cut = max(body.rfind(p, 0, len(body) // 2 + 1) for p in PUNCT)
            if cut < 0:
                cut = len(body) // 2
            splits[split].append(row(work, "continuation",
                                     f"《{title}》{body[:cut + 1]}，接下去：",
                                     body[cut + 1:], poetry))
        elif len(parts) > 1:
            for i in range(1, len(parts)):
                splits[split].append(row(work, "segment-continuation",
                                         f"《{title}》第{i}段：{parts[i - 1]}，接下去：",
                                         parts[i], poetry, i))
        if author:
            splits[split].append(row(work, "author", f"《{title}》的作者是谁？",
                                     f"{author}。", poetry))
    return splits


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tang", required=True)
    ap.add_argument("--chuci", required=True)
    ap.add_argument("--lunyu", required=True)
    ap.add_argument("--phrases", required=True)
    ap.add_argument("--chars", required=True)
    ap.add_argument("--unified", required=True)
    ap.add_argument("--poetry", required=True)
    ap.add_argument("--out", default="data/recitation-cn-classics-v1")
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")

    unified = set(Path(args.unified).read_text(encoding="utf-8"))
    poetry = set(Path(args.poetry).read_text(encoding="utf-8"))
    works = load_works(args)
    out.mkdir(parents=True)

    manifest = {"schema": "recitation-cn-classics-v1", "status": "frozen-before-training",
                "selection": {"tang300": "唐诗三百首.json", "chuci": "楚辞/chuci.json",
                              "lunyu": "论语/lunyu.json"},
                "sources": {}, "variants": {}}
    for name, path in (("tang300", args.tang), ("chuci", args.chuci), ("lunyu", args.lunyu)):
        raw = Path(path).read_bytes()
        manifest["sources"][name] = {"sha256": sha(raw), "bytes": len(raw)}

    vocab_required = set()
    for work in works:
        vocab_required |= set(work["body"])
    (out / "vocab-required.txt").write_text("".join(sorted(vocab_required)), encoding="utf-8")
    manifest["vocab"] = {
        "required_chars": len(vocab_required),
        "unified_chars": len(unified),
        "poetry_chars": len(poetry),
        "required_missing_unified": "".join(sorted(vocab_required - unified)),
        "required_missing_poetry": "".join(sorted(vocab_required - poetry)),
        "works_full_unified": sum(1 for w in works if not (set(w["body"]) - unified)),
        "works_full_poetry": sum(1 for w in works if not (set(w["body"]) - poetry)),
        "works": len(works),
    }

    for ctx in (1024, 4096):
        splits = build(works, poetry, ctx)
        variant = {"context": ctx, "splits": {}, "files": {}}
        for split in ("train", "dev", "holdout"):
            rows = splits.get(split, [])
            path = out / f"{split}-{ctx}.jsonl"
            h = hashlib.sha256()
            with path.open("wb") as fh:
                for r in rows:
                    raw = (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                    fh.write(raw)
                    h.update(raw)
            variant["splits"][split] = {"rows": len(rows),
                                        "tasks": dict(Counter(r["task"] for r in rows)),
                                        "max_chars": max((r["assistant_chars"] for r in rows), default=0),
                                        "over_limit": sum(1 for r in rows if r["assistant_chars"] > ctx)}
            variant["files"][path.name] = h.hexdigest()
        manifest["variants"][str(ctx)] = variant

    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
