#!/usr/bin/env python3
"""Freeze the rename-invariance cases used to test rule vs memorisation.

Four 100-row sets:
- dev-size2-native      : mixed-7m dev size-step2, original entities
- dev-size2-renamed     : same rows, entity names bijectively replaced
- size2-new-entities    : size-complexity dev 2-fact rows, new entities
- size2-familiar-names  : same rows, entities replaced with training names
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEV = ROOT / "data/mixed-7m/v1/dev.jsonl"
SCX = ROOT / "data/reasoning-diagnostics/size-complexity-v1/dev.jsonl"
OUT = ROOT / "data/reasoning-diagnostics/rule-memorization-v1"
NEW = ["青球", "白球", "黑球", "红球", "绿球", "蓝球", "紫球", "灰球",
       "青盒", "白盒", "黑盒", "红盒", "绿盒", "蓝盒", "紫盒", "灰盒"]
FAMILIAR = ["甲球", "乙球", "丙球", "丁球", "戊球", "己球", "庚球", "辛球",
            "小甲球", "小乙球", "小丙球", "小丁球", "小戊球", "小己球", "小庚球", "小辛球"]
PREFIX = "【推理】"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def names_in(q: str) -> list[str]:
    found: list[str] = []
    for m in re.findall(r"([一-鿿]{2,3})比", q):
        if m not in found:
            found.append(m)
    for m in re.findall(r"比([一-鿿]{2,3})[大小]", q):
        if m not in found:
            found.append(m)
    return found


def rename(q: str, pool: list[str]) -> str:
    mapping = {name: pool[i % len(pool)] for i, name in enumerate(names_in(q))}
    for old in sorted(mapping, key=len, reverse=True):
        q = q.replace(old, mapping[old])
    return q


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")
    dev = [r for r in read_jsonl(DEV) if r.get("category") == "size-step2"][:100]
    scx = [r for r in read_jsonl(SCX) if r.get("template") == 2][:100]
    native = [{"id": r.get("id", f"dev-{i}"), "question": r["messages"][0]["content"],
               "answer": r["answer"], "source": "mixed-7m dev size-step2"} for i, r in enumerate(dev)]
    renamed = [{"id": c["id"], "question": rename(c["question"], NEW),
                "answer": c["answer"], "source": "same row, entities renamed to NEW pool"} for c in native]
    new_ent = [{"id": r["id"], "question": PREFIX + r["question"], "answer": r["answer"],
                "source": "size-complexity dev template=2"} for r in scx]
    familiar = [{"id": c["id"], "question": rename(c["question"], FAMILIAR),
                 "answer": c["answer"], "source": "same row, entities renamed to FAMILIAR pool"} for c in new_ent]

    OUT.mkdir(parents=True)
    files = {
        "dev-size2-native.jsonl": write_jsonl(OUT / "dev-size2-native.jsonl", native),
        "dev-size2-renamed.jsonl": write_jsonl(OUT / "dev-size2-renamed.jsonl", renamed),
        "size2-new-entities.jsonl": write_jsonl(OUT / "size2-new-entities.jsonl", new_ent),
        "size2-familiar-names.jsonl": write_jsonl(OUT / "size2-familiar-names.jsonl", familiar),
    }
    manifest = {
        "schema": "rule-memorization-v1",
        "status": "frozen-before-evaluation",
        "purpose": "rename invariance and held-out entity tests for rule vs memorisation",
        "source_sha256": {"mixed-7m/dev.jsonl": hashlib.sha256(DEV.read_bytes()).hexdigest(),
                          "size-complexity-v1/dev.jsonl": hashlib.sha256(SCX.read_bytes()).hexdigest()},
        "rows": {"dev-size2-native": len(native), "dev-size2-renamed": len(renamed),
                 "size2-new-entities": len(new_ent), "size2-familiar-names": len(familiar)},
        "rename_rules": {"dev-size2-renamed": NEW, "size2-familiar-names": FAMILIAR,
                         "order": "first appearance in the question, longest replacement first"},
        "prompt_format": "persona prefix + '问：' + case.question + '\\n' + '答：'",
        "decode": "greedy, max 32 tokens, newline stops, parse 是/否/无法确定 after 答案：",
        "file_hashes": files,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"files": files, "rows": manifest["rows"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
