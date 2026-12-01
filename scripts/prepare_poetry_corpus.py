#!/usr/bin/env python3
"""Build a simplified-Chinese poetry recitation corpus from chinese-poetry.

Sources: 全唐诗 (poet.tang.*.json), 宋词 (ci.song.*.json), 元曲 (yuanqu.json).
Traditional text is converted with OpenCC's TSPhrases + TSCharacters tables.
Outputs a frozen package with train/dev/holdout split by poem and a poetry
vocabulary that is the union of the existing 4,159-char vocab and every char
used by the selected poems.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/poetry/v1"
BASE_VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
SEED = 20261201
PER_SOURCE = 300
CJK = re.compile(r"^[一-鿿，。！？；：、“”‘’《》…·]+$")
PUNCT = set("，。！？；：、“”‘’《》…·")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_t2s(opencc_dir: Path):
    phrases: dict[str, str] = {}
    chars: dict[str, str] = {}
    for name, target in (("TSPhrases.txt", phrases), ("TSCharacters.txt", chars)):
        path = opencc_dir / name
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("#") or not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            vals = parts[1].split()
            if vals:
                target[parts[0]] = vals[0]
    ordered = sorted(phrases, key=len, reverse=True)
    return ordered, phrases, chars


def simplify(text: str, ordered: list[str], phrases: dict[str, str], chars: dict[str, str]) -> str:
    for key in ordered:
        if key in text:
            text = text.replace(key, phrases[key])
    return "".join(chars.get(ch, ch) for ch in text)


def parse(path: Path, kind: str):
    data = json.loads(path.read_text(encoding="utf-8"))
    for item in data:
        paragraphs = item.get("paragraphs") or []
        lines = [p.strip() for p in paragraphs if p.strip()]
        if not lines:
            continue
        if kind == "tang":
            yield item.get("title", ""), item.get("author", ""), lines
        elif kind == "ci":
            yield item.get("rhythmic", ""), item.get("author", ""), lines
        else:
            yield item.get("title", ""), item.get("author", ""), lines


def normalize(lines: list[str]) -> list[str]:
    out = []
    for line in lines:
        line = line.strip().strip("　 ")
        if not line:
            continue
        if not CJK.match(line):
            return []
        out.append(line)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--poetry-root", required=True)
    ap.add_argument("--opencc-dir", required=True)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    root = Path(args.poetry_root)
    out = Path(args.out)
    if out.exists():
        raise FileExistsError(f"preserving frozen package: {out}")
    ordered, phrases, chars = load_t2s(Path(args.opencc_dir))

    sources = {
        "tang": sorted((root / "全唐诗").glob("poet.tang.*.json")),
        "ci": sorted((root / "宋词").glob("ci.song.*.json")),
        "yuanqu": [root / "元曲/yuanqu.json"],
    }
    base_vocab = set(BASE_VOCAB.read_text(encoding="utf-8"))
    base_vocab.discard("﻿")
    rng = random.Random(SEED)

    selected: dict[str, list[dict]] = {}
    all_chars: set[str] = set()
    for kind, files in sources.items():
        pool: dict[str, str] = {}
        for path in files:
            for title, author, lines in parse(path, kind):
                title = simplify(title, ordered, phrases, chars)
                author = simplify(author, ordered, phrases, chars)
                lines = normalize([simplify(x, ordered, phrases, chars) for x in lines])
                if not (2 <= len(lines) <= 8):
                    continue
                text = "".join(lines)
                if not (8 <= len(text) <= 120):
                    continue
                if not title or not author:
                    continue
                all_chars.update(text)
                all_chars.update(title)
                all_chars.update(author)
                pool.setdefault(text, title + "|" + author + "|" + "|".join(lines))
        items = list(pool.values())
        rng.shuffle(items)
        chosen = items[:PER_SOURCE]
        selected[kind] = []
        for entry in chosen:
            title, author, *lines = entry.split("|")
            text = "".join(lines)
            all_chars |= set(text)
            selected[kind].append({"title": title, "author": author, "lines": lines, "text": text})
        print(kind, "pool", len(items), "selected", len(chosen))

    poetry_vocab = sorted(base_vocab | all_chars)
    vocab_path = out / "vocabulary-poetry.txt"
    out.mkdir(parents=True)
    vocab_path.write_text("".join(poetry_vocab), encoding="utf-8")

    rows: dict[str, list[dict]] = {"train": [], "dev": [], "holdout": []}
    for kind, items in selected.items():
        for index, item in enumerate(items):
            bucket = "train" if index < int(len(items) * 0.8) else ("dev" if index < int(len(items) * 0.9) else "holdout")
            lines = item["lines"]
            rec = f"背诵《{item['title']}》{item['author']}：" + "".join(lines)
            rows[bucket].append({
                "id": f"poetry-{kind}-{index:03d}-recite", "task": "poetry", "difficulty": "basic",
                "answer": item["text"], "question": f"背诵《{item['title']}》{item['author']}：",
                "group": f"poetry-{kind}-{index:03d}", "scene_group": f"poetry-{kind}-{index:03d}",
                "messages": [{"role": "user", "content": f"背诵《{item['title']}》{item['author']}："},
                             {"role": "assistant", "content": item["text"]}],
            })
            if len(lines) >= 2:
                cut = len(lines) // 2
                prompt = "".join(lines[:cut]).rstrip("，。！？；：")
                answer = "".join(lines[cut:])
                rows[bucket].append({
                    "id": f"poetry-{kind}-{index:03d}-continue", "task": "poetry", "difficulty": "basic",
                    "answer": answer, "question": f"《{item['title']}》{prompt}，接下去：",
                    "group": f"poetry-{kind}-{index:03d}", "scene_group": f"poetry-{kind}-{index:03d}",
                    "messages": [{"role": "user", "content": f"《{item['title']}》{prompt}，接下去："},
                                 {"role": "assistant", "content": answer}],
                })

    files = {}
    for bucket, bucket_rows in rows.items():
        path = out / f"{bucket}.jsonl"
        raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in bucket_rows).encode()
        path.write_bytes(raw)
        files[f"{bucket}.jsonl"] = sha(raw)
        print(bucket, len(bucket_rows))

    manifest = {
        "schema": "poetry-v1",
        "status": "frozen-before-training",
        "sources": {
            "repo": "https://github.com/chinese-poetry/chinese-poetry",
            "license": "MIT (repository); classical texts are public domain",
            "dirs": ["全唐诗/poet.tang.*.json", "宋词/ci.song.*.json", "元曲/yuanqu.json"],
            "conversion": "OpenCC TSPhrases + TSCharacters (Apache-2.0)",
        },
        "seed": SEED,
        "per_source": PER_SOURCE,
        "selected": {kind: len(items) for kind, items in selected.items()},
        "base_vocab_chars": len(base_vocab),
        "poetry_vocab_chars": len(poetry_vocab),
        "added_chars": len(set(poetry_vocab) - base_vocab),
        "rows": {bucket: len(bucket_rows) for bucket, bucket_rows in rows.items()},
        "file_hashes": files,
        "vocabulary": "vocabulary-poetry.txt",
        "split_rule": "shuffle once with seed, then 80/10/10 by poem; all tasks of one poem stay in one split",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("selected", "base_vocab_chars", "poetry_vocab_chars", "added_chars", "rows")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
