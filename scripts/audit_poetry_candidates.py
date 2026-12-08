#!/usr/bin/env python3
"""Audit target recitation texts for OOV characters and sequence length.

Inputs are the chinese-poetry JSON files plus OpenCC phrase/character tables.
The audit converts traditional to simplified before comparing with the project
vocabularies, so the OOV counts reflect what a char-level model would see.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_table(path: Path) -> dict[str, str]:
    table = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        table[parts[0]] = parts[1].split()[0]
    return table


def convert(text: str, phrases: dict[str, str], chars: dict[str, str]) -> str:
    out = []
    i = 0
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


def works(path: Path, kind: str, phrases, chars) -> tuple[list[tuple[str, str]], dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = []
    meta = {}
    if kind == "tang300":
        for row in data:
            title = convert(row.get("title", ""), phrases, chars)
            author = convert(row.get("author", ""), phrases, chars)
            body = convert("".join(row.get("paragraphs", [])), phrases, chars)
            items.append((f"{title}｜{author}", body))
        meta["work_count"] = len(data)
        titles = [convert(r.get("title", ""), phrases, chars) for r in data]
        meta["unique_titles"] = len(set(titles))
        meta["duplicate_titles"] = len(titles) - len(set(titles))
    elif kind == "chuci":
        for row in data:
            title = convert(row.get("title", ""), phrases, chars)
            author = convert(row.get("author", ""), phrases, chars)
            body = convert("".join(row.get("content", [])), phrases, chars)
            items.append((f"{title}｜{author}", body))
        meta["work_count"] = len(data)
    elif kind == "lunyu":
        chapters = 0
        for row in data:
            chapter = convert(row.get("chapter", ""), phrases, chars)
            chapters += 1
            for paragraph in row.get("paragraphs", []):
                body = convert(paragraph, phrases, chars)
                items.append((chapter, body))
        meta["chapter_count"] = chapters
        meta["passage_count"] = len(items)
    else:
        raise SystemExit(f"unknown kind: {kind}")
    return items, meta


def audit(items, unified: set[str], poetry: set[str]) -> dict:
    lengths = [len(body) for _, body in items]
    lengths.sort()
    oov_u, oov_p = set(), set()
    full_u = full_p = 0
    for _, body in items:
        mu = set(body) - unified
        mp = set(body) - poetry
        oov_u |= mu
        oov_p |= mp
        if not mu:
            full_u += 1
        if not mp:
            full_p += 1

    def pct(index: int) -> int:
        if not lengths:
            return 0
        return lengths[min(len(lengths) - 1, int(index * len(lengths)))]

    return {
        "works": len(items),
        "chars_total": sum(lengths),
        "chars_avg": round(sum(lengths) / len(lengths), 1) if lengths else 0,
        "chars_max": lengths[-1] if lengths else 0,
        "chars_p50": pct(0.50),
        "chars_p95": pct(0.95),
        "chars_over_1024": sum(1 for n in lengths if n > 1024),
        "chars_over_4096": sum(1 for n in lengths if n > 4096),
        "full_in_unified": full_u,
        "full_in_poetry": full_p,
        "oov_unified_chars": len(oov_u),
        "oov_poetry_chars": len(oov_p),
        "oov_unified_sample": "".join(sorted(oov_u)[:60]),
        "oov_poetry_sample": "".join(sorted(oov_p)[:60]),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tang", required=True)
    ap.add_argument("--chuci", required=True)
    ap.add_argument("--lunyu", required=True)
    ap.add_argument("--phrases", required=True)
    ap.add_argument("--chars", required=True)
    ap.add_argument("--unified", required=True)
    ap.add_argument("--poetry", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    phrases = load_table(Path(args.phrases))
    chars = load_table(Path(args.chars))
    unified = set(Path(args.unified).read_text(encoding="utf-8"))
    poetry = set(Path(args.poetry).read_text(encoding="utf-8"))

    report = {}
    for kind, path in (("tang300", args.tang), ("chuci", args.chuci), ("lunyu", args.lunyu)):
        items, meta = works(Path(path), kind, phrases, chars)
        report[kind] = {"meta": meta, **audit(items, unified, poetry)}
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
