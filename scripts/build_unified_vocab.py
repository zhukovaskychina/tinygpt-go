#!/usr/bin/env python3
"""从现有推理词表出发，构建覆盖项目全部中文语料的统一词表。

规则（固定，可复现）：
1. 保留源词表的原始顺序，旧字符 ID 不变——这是后续"扩词表但保留旧权重"的前提。
2. 依次追加可打印 ASCII 32..126 以及制表/回车/换行。
3. 追加四类语料里出现过的其余字符，按 Unicode 码点排序。
4. 不启用字节回退：当前语料已经全覆盖，回退只会增加 256 个无用 token。

输出是单行 UTF-8 文件，与 `-vocab` 期望的格式一致。
"""

import argparse
import hashlib
import json
from pathlib import Path

SOURCES = [
    "data/persona/train-v3.jsonl",
    "data/essays/bnu_train.txt",
    "data/essays/bnu_short.txt",
    "data/essays/original.txt",
    "data/elementary/train.txt",
    "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl",
]


def read_chars(path):
    text = Path(path).read_text(encoding="utf-8")
    out = set()
    if path.endswith(".jsonl"):
        for line in text.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            for msg in row.get("messages", []):
                out.update(msg["content"])
            if row.get("question"):
                out.update(row["question"])
    else:
        out.update(text)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-vocab", default="data/reasoning-expansion/v4-all-kinds-v2/vocabulary.txt")
    ap.add_argument("--out", default="data/vocab/unified-v1/vocabulary.txt")
    args = ap.parse_args()

    original = Path(args.source_vocab).read_text(encoding="utf-8")
    chars = list(dict.fromkeys(original))  # 保序去重
    seen = set(chars)

    for code in range(32, 127):
        r = chr(code)
        if r not in seen:
            chars.append(r)
            seen.add(r)
    for r in "\t\r\n":
        if r not in seen:
            chars.append(r)
            seen.add(r)

    per_source = {}
    extra = set()
    for path in SOURCES:
        if not Path(path).exists():
            continue
        found = read_chars(path)
        per_source[path] = len(found)
        extra |= found
    extra -= seen
    for r in sorted(extra):
        chars.append(r)
        seen.add(r)

    vocab = "".join(chars)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(vocab, encoding="utf-8", newline="\n")

    manifest = {
        "source_vocab": args.source_vocab,
        "source_chars": len(original),
        "added_ascii_and_controls": 98,
        "added_from_corpora": len(extra),
        "total_chars": len(chars),
        "vocab_size_with_specials": len(chars) + 2,
        "byte_fallback": False,
        "per_source_chars": per_source,
        "sha256": hashlib.sha256(out_path.read_bytes()).hexdigest(),
    }
    (out_path.parent / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
