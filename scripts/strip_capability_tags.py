#!/usr/bin/env python3
"""Derive a tag-free training file from a tagged corpus.

The tagged file's dedup keys already ignore capability tags, so stripping tags
does not change row identity or eval-overlap guarantees. A new manifest records
the derivation and the eval protocol that must be used with it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

TAGS = ("【解题】", "【推理】", "【对话】", "【作文】", "【工具】", "【推导】", "【阅读】", "【常识】")


def strip_tags(text: str) -> str:
    changed = True
    while changed:
        changed = False
        for tag in TAGS:
            if text.startswith(tag):
                text = text[len(tag):]
                changed = True
    return text


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="tagged train.jsonl")
    ap.add_argument("--out", required=True, help="new output directory")
    args = ap.parse_args()
    src = Path(args.src)
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    if not src.is_file():
        raise SystemExit(f"missing: {src}")
    out.mkdir(parents=True)
    h = hashlib.sha256()
    rows = 0
    tagged_left = 0
    with (out / "train.jsonl").open("wb") as fh:
        for line in src.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            for message in row.get("messages", []):
                message["content"] = strip_tags(message.get("content", ""))
                if any(message["content"].startswith(t) for t in TAGS):
                    tagged_left += 1
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw)
            h.update(raw)
            rows += 1
    if tagged_left:
        raise SystemExit(f"tags remain: {tagged_left}")
    src_manifest = json.loads((src.parent / "manifest.json").read_text(encoding="utf-8"))
    manifest = dict(src_manifest)
    manifest["schema"] = "twohour-balanced-notags-v1"
    manifest["status"] = "frozen-before-training"
    manifest["design"] = dict(src_manifest.get("design", {}))
    manifest["design"]["tags"] = "none; every capability tag stripped, including the official 【推理】 prefix"
    manifest["derived_from"] = {
        "train": str(src),
        "train_sha256": sha(src.read_bytes()),
        "manifest": str(src.parent / "manifest.json"),
    }
    manifest["eval_protocol"] = (
        "six-ability eval without --keep-tag; official open-rewire eval with --strip-tag "
        "so the model sees the same untagged prompts it was trained on"
    )
    manifest["file_hashes"] = dict(manifest.get("file_hashes", {}))
    manifest["file_hashes"]["train.jsonl"] = h.hexdigest()
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps({"rows": rows, "train_sha256": h.hexdigest(),
                      "composition": manifest.get("composition", {}),
                      "eval_protocol": manifest["eval_protocol"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
