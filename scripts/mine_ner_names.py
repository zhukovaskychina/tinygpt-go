#!/usr/bin/env python3
"""Count usable two-character entity names in externally downloaded NER corpora.

Reads JSONL {text, entity_list:[{entity, entity_type}]} files. Keeps only
two-character CJK entity strings whose characters are all in the 649-char
checkpoint vocabulary and none in the prompt/parser blocklist.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"
BLOCK = set("请根据已知信息回答。答案：比大吗是否无法确定在，；？0123456789 "
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz《》�")
NON_ENTITY_TYPES = {"DATE", "TIME", "NUMBER", "PERCENT", "MONEY", "RANK", "QUANTITY",
                    "ORDINAL", "CARDINAL", "DURATION", "MISC"}


def is_cjk(ch: str) -> bool:
    return "一" <= ch <= "鿿"


def usable(name: str, vocab: set[str]) -> bool:
    return (len(name) == 2 and is_cjk(name[0]) and is_cjk(name[1])
            and set(name) <= vocab and not (set(name) & BLOCK))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+", help="path=source_label pairs or plain paths")
    args = parser.parse_args()
    vocab = set(json.loads(INIT.read_text(encoding="utf-8-sig"))["vocabulary"])
    by_source: dict[str, dict] = {}
    global_names: Counter = Counter()
    per_type: dict[str, Counter] = defaultdict(Counter)
    for spec in args.files:
        path_str, _, label = spec.partition("=")
        path = Path(path_str)
        label = label or path.stem
        stats = {"rows": 0, "entities": 0, "usable_entities": 0, "names": set()}
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            stats["rows"] += 1
            for ent in row.get("entity_list") or []:
                name = ent.get("entity") or ""
                etype = ent.get("entity_type") or "UNKNOWN"
                stats["entities"] += 1
                per_type[label][etype] += 1
                if etype.upper() in NON_ENTITY_TYPES:
                    continue
                if usable(name, vocab):
                    stats["usable_entities"] += 1
                    stats["names"].add(name)
                    global_names[name] += 1
        by_source[label] = {"rows": stats["rows"], "entities": stats["entities"],
                            "usable_entities": stats["usable_entities"],
                            "distinct_usable_names": len(stats["names"])}
    print(json.dumps(by_source, ensure_ascii=False, indent=2))
    print("combined distinct usable names:", len(global_names))
    print("top types:", {src: dict(c.most_common(8)) for src, c in per_type.items()})
    print("sample:", sorted(global_names)[:60])


if __name__ == "__main__":
    main()
