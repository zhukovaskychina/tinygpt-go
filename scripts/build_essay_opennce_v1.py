#!/usr/bin/env python3
"""Fetch OpenNCEE-Chinese-Essay (593 gaokao-style model essays) into course rows.

Each row carries a system prompt, a material-based user prompt, and an essay
that opens with a bolded title. We keep the title as the prompt and the essay as
the answer, matching the project's title-conditioned essay format.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"
SOURCE_URL = "https://huggingface.co/datasets/BabelTowerProject/OpenNCEE-Chinese-Essay"
LICENSE = "CC-BY-NC-4.0"
API = "https://datasets-server.huggingface.co/rows"


def fetch_rows(retries: int = 5) -> list[dict]:
    rows, offset = [], 0
    while True:
        query = urllib.parse.urlencode({"dataset": "BabelTowerProject/OpenNCEE-Chinese-Essay",
                                        "config": "default", "split": "train",
                                        "offset": offset, "length": 100})
        delay = 3.0
        for attempt in range(retries):
            try:
                with urllib.request.urlopen(f"{API}?{query}", timeout=45) as resp:
                    page = json.load(resp)
                break
            except urllib.error.HTTPError as exc:
                if attempt == retries - 1:
                    raise SystemExit(f"offset {offset}: HTTP {exc.code}")
                time.sleep(delay)
                delay *= 2
        batch = [r["row"] for r in page["rows"]]
        rows.extend(batch)
        offset += len(batch)
        if len(batch) < 100:
            return rows


def split_title(text: str) -> tuple[str, str]:
    text = text.strip()
    m = re.match(r"^\*\*(.{2,30}?)\*\*\s*", text)
    if m:
        return m.group(1).strip(), text[m.end():].strip()
    first, _, rest = text.partition("\n")
    first = first.strip()
    if 2 <= len(first) <= 20 and not re.search(r"[。！？，；]", first):
        return first, rest.strip()
    return "", text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--checkpoint", type=Path, required=True)
    args = ap.parse_args()
    if (args.out / "essay.opennce.train.jsonl").exists():
        raise SystemExit(f"refusing to overwrite {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)

    vocab = set(json.load(open(args.checkpoint, encoding="utf-8"))["vocabulary"]) | {" ", "\n"}
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows, seen, reasons = [], set(), {}
    for rec in fetch_rows():
        messages = rec.get("messages") or []
        if len(messages) < 3:
            reasons["bad_shape"] = reasons.get("bad_shape", 0) + 1
            continue
        title, body = split_title(messages[-1]["content"])
        body = re.sub(r"\s+", " ", body.replace("**", "")).strip()
        if not title:
            reasons["no_title"] = reasons.get("no_title", 0) + 1
            continue
        if not (300 <= len(body) <= 1600):
            reasons["length"] = reasons.get("length", 0) + 1
            continue
        if sum(body.count(ch) for ch in "。！？") < 5:
            reasons["few_sentences"] = reasons.get("few_sentences", 0) + 1
            continue
        if not set(body + title) <= vocab:
            reasons["oov"] = reasons.get("oov", 0) + 1
            continue
        digest = hashlib.sha256(body.encode()).hexdigest()
        if digest in seen:
            reasons["duplicate"] = reasons.get("duplicate", 0) + 1
            continue
        seen.add(digest)
        rid = f"essay-opennce-{len(rows):04d}"
        rows.append({
            "schema": SCHEMA, "id": rid, "capability": "essay",
            "category": "essay.opennce-v1", "subject": "essay", "format": "title",
            "messages": [{"role": "user", "content": f"请以《{title}》为题写一篇作文。"},
                         {"role": "assistant", "content": body}],
            "answer_spans": [], "split": "train", "source_origin_class": "external",
            "quality_status": "gaokao-model-essay-v1", "training_ready": True,
            "deployment": False,
            "metadata": {"family": "title", "source": "opennce", "license": LICENSE},
            "provenance": {"generator": "scripts/build_essay_opennce_v1.py",
                           "generator_sha256": sha, "source_url": SOURCE_URL},
        })

    out = args.out / "essay.opennce.train.jsonl"
    with open(out, "x", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest = {"schema": "essay-opennce-v1", "deployment": False,
                "training_ready": True, "source": SOURCE_URL, "license": LICENSE,
                "rows": len(rows), "reasons": reasons,
                "files": {"essay.opennce.train.jsonl": {
                    "rows": len(rows),
                    "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}},
                "generator_sha256": sha}
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "reasons": reasons}, ensure_ascii=False))


if __name__ == "__main__":
    main()
