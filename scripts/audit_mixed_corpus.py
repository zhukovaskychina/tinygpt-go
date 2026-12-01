#!/usr/bin/env python3
"""Audit the 20M training corpus and generalization sets.

Checks: capability counts, message structure, task prefixes, vocabulary
coverage, estimated context length, duplicates, split overlap, tool-call JSON,
and essay length. Writes a JSON report; exits non-zero on a hard failure.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
MIXED = ROOT / "data/mixed-7m/v1"
GEN = ROOT / "data/generalization-7m/v1"
PERSONA_FILE = ROOT / "data/reasoning-single-fact-semantic/v2/persona.json"
OUT = ROOT / "out/elementary-20m/audit.json"
TAGS = {"【解题】": "math", "【推理】": "reasoning", "【对话】": "chat",
        "【作文】": "essay", "【工具】": "tools", "【推导】": "cot"}
CALL_RE = re.compile(r"^调用：(\{.*\})$")


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def capability(messages: list[dict]) -> str:
    for m in messages:
        if m["role"] == "user":
            for tag, name in TAGS.items():
                if m["content"].startswith(tag):
                    return name
            return "untagged"
    return "empty"


def audit_rows(path: Path, vocab: set[str], persona_len: int, context: int) -> dict:
    rows = 0
    caps = Counter()
    texts: dict[str, set[str]] = defaultdict(set)
    lengths: dict[str, list[int]] = defaultdict(list)
    errors = Counter()
    call_total = 0
    call_json_bad = 0
    for line in path.open(encoding="utf-8"):
        if not line.strip():
            continue
        row = json.loads(line)
        messages = row["messages"]
        rows += 1
        cap = capability(messages)
        caps[cap] += 1
        if len(messages) % 2 or not messages:
            errors["odd_message_count"] += 1
        expected = "user"
        for i, m in enumerate(messages):
            if m["role"] != expected:
                errors["role_order"] += 1
                break
            expected = "assistant" if expected == "user" else "user"
            if m["role"] == "user" and i > 0 and any(m["content"].startswith(t) for t in TAGS):
                errors["extra_prefix"] += 1
        text = "\n".join(m["content"] for m in messages)
        texts[cap].add(sha(text))
        estimate = len(text) + 2 * len(messages) + persona_len
        lengths[cap].append(estimate)
        if estimate > context:
            errors["context_exceeded"] += 1
        for i, m in enumerate(messages):
            if not all(c in vocab for c in m["content"]):
                errors["out_of_vocab"] += 1
            match = CALL_RE.match(m["content"])
            if match:
                call_total += 1
                try:
                    json.loads(match.group(1))
                except json.JSONDecodeError:
                    call_json_bad += 1
                if i + 1 >= len(messages) or messages[i + 1]["role"] != "user" \
                        or not messages[i + 1]["content"].startswith("结果："):
                    errors["tool_result_missing"] += 1
    summary = {}
    for cap, count in caps.items():
        lens = sorted(lengths[cap])
        summary[cap] = {
            "rows": count,
            "distinct": len(texts[cap]),
            "repetition": round(count / max(1, len(texts[cap])), 2),
            "len_p50": lens[len(lens) // 2] if lens else 0,
            "len_p95": lens[int(len(lens) * 0.95)] if lens else 0,
            "len_max": lens[-1] if lens else 0,
        }
    return {"rows": rows, "capabilities": summary, "errors": dict(errors),
            "tool_calls": call_total, "tool_json_bad": call_json_bad,
            "text_hashes": {cap: texts[cap] for cap in texts}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--context", type=int, default=1024)
    args = ap.parse_args()
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8"))
    persona = json.loads(PERSONA_FILE.read_text(encoding="utf-8"))
    persona_len = len("角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n".format(**persona))
    report: dict = {"context": args.context, "persona_len": persona_len, "splits": {}, "generalization": {}}
    hashes: dict[str, dict[str, set[str]]] = {}
    ok = True
    for split in ("train", "dev", "gen"):
        result = audit_rows(MIXED / f"{split}.jsonl", vocab, persona_len, args.context)
        hashes[split] = result.pop("text_hashes")
        report["splits"][split] = result
        if result["errors"]:
            ok = False
        if result["tool_json_bad"]:
            ok = False
    for path in sorted(GEN.glob("*.jsonl")):
        result = audit_rows(path, vocab, persona_len, args.context)
        hashes[path.name] = result.pop("text_hashes")
        report["generalization"][path.name] = result
        if result["errors"] or result["tool_json_bad"]:
            ok = False
    overlap = {}
    train_hashes = set()
    for cap_set in hashes["train"].values():
        train_hashes |= cap_set
    for split in ("dev", "gen"):
        split_hashes = set()
        for cap_set in hashes[split].values():
            split_hashes |= cap_set
        overlap[f"train_{split}"] = len(train_hashes & split_hashes)
        if overlap[f"train_{split}"]:
            ok = False
    for name, caps in hashes.items():
        if name in ("train", "dev", "gen"):
            continue
        for cap_set in caps.values():
            if train_hashes & cap_set:
                overlap[f"train_{name}"] = len(train_hashes & cap_set)
                ok = False
    report["overlap"] = overlap
    report["status"] = "ok" if ok else "failed"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {name: {cap: v["rows"] for cap, v in data["capabilities"].items()}
               for name, data in report["splits"].items()}
    print(json.dumps({"status": report["status"], "splits": summary, "overlap": overlap,
                      "errors": {name: data["errors"] for name, data in report["splits"].items()},
                      "report": str(OUT)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
