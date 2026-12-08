#!/usr/bin/env python3
"""Expand the elementary-unit course to 1k unique rule rows.

Train quantities satisfy 2 <= normalized_quantity < 6; transfer quantities
6..15 stay in the separate number-transfer holdout. Mixed units are exact
Fractions. Every row is checked with the Task 2 verifier.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_units_prototype as proto
from build_units_prototype import FACTS, UNITS, factor, row, verify as verify_one
from paraphrase_bank import canonicalize, paraphrase

TAG = re.compile(r"^【[^】]{1,10}】")
UNIT_NAMES = sorted(UNITS, key=len, reverse=True)
UNIT_ALT = "|".join(map(re.escape, UNIT_NAMES))
SIMPLE = re.compile(
    rf"^(\d+)({UNIT_ALT})(?:等于多少|有多少|是多少|换算成|换成)({UNIT_ALT})[？?]?$")
MIXED = re.compile(
    rf"^(\d+)({UNIT_ALT})(\d+)({UNIT_ALT})"
    rf"(?:等于多少|有多少|是多少|换算成|换成)({UNIT_ALT})[？?]?$")
MIXED_FAMILIES = (
    ("千米", "米", "米", 1000), ("米", "厘米", "厘米", 100),
    ("分米", "厘米", "厘米", 10), ("厘米", "毫米", "毫米", 10),
    ("吨", "千克", "千克", 1000), ("千克", "克", "克", 1000),
    ("周", "天", "天", 7), ("天", "小时", "小时", 24),
    ("小时", "分钟", "分钟", 60), ("分钟", "秒", "秒", 60),
    ("元", "角", "角", 10), ("角", "分", "分", 10),
    ("平方米", "平方分米", "平方分米", 100),
    ("平方分米", "平方厘米", "平方厘米", 100),
    ("立方米", "立方分米", "立方分米", 1000),
    ("升", "毫升", "毫升", 1000),
    ("立方分米", "立方厘米", "立方厘米", 1000),
)
DEFAULT_CHECKPOINT = "out/elementary-20m/run1-full.json"


def strip_tag(text: str) -> str:
    return TAG.sub("", text.strip(), count=1)


def normalize_question(text: str) -> str:
    return canonicalize(strip_tag(text), "units")


def parse_question(question: str):
    q = normalize_question(question)
    m = SIMPLE.match(q)
    if m:
        return "simple", int(m.group(1)), m.group(2), m.group(3)
    m = MIXED.match(q)
    if m:
        return "mixed", int(m.group(1)), m.group(2), int(m.group(3)), m.group(4), m.group(5)
    return None


def unit_scale(question: str) -> Fraction:
    parsed = parse_question(question)
    if not parsed or parsed[0] != "simple":
        raise ValueError("unit_scale is defined for simple conversions")
    _, value, frm, to = parsed
    if UNITS[frm][0] != UNITS[to][0]:
        raise ValueError("cross-family scale")
    return Fraction(UNITS[frm][1], UNITS[to][1])


def normalized_quantity(question: str) -> Fraction:
    parsed = parse_question(question)
    if not parsed:
        raise ValueError(f"unsupported question: {question}")
    if parsed[0] == "simple":
        _, value, frm, to = parsed
        f, t = UNITS[frm][1], UNITS[to][1]
        if UNITS[frm][0] != UNITS[to][0]:
            raise ValueError("cross-family quantity")
        return Fraction(value * f, max(f, t))
    _, a, whole, b, part, target = parsed
    if UNITS[whole][0] != UNITS[part][0] or UNITS[whole][0] != UNITS[target][0]:
        raise ValueError("cross-family mixed")
    large = whole if UNITS[whole][1] >= UNITS[part][1] else part
    return Fraction(a * UNITS[whole][1] + b * UNITS[part][1], UNITS[large][1])


def target_quantity(question: str) -> Fraction:
    parsed = parse_question(question)
    if not parsed:
        raise ValueError(f"unsupported question: {question}")
    if parsed[0] == "simple":
        _, value, frm, to = parsed
        return Fraction(value * UNITS[frm][1], UNITS[to][1])
    _, a, whole, b, part, target = parsed
    return Fraction(a * UNITS[whole][1] + b * UNITS[part][1], UNITS[target][1])


def semantic_key(question: str):
    """Equivalent surface forms with the same target and result collapse."""
    parsed = parse_question(question)
    if not parsed:
        raise ValueError(f"unsupported question: {question}")
    if parsed[0] == "simple":
        _, _, frm, to = parsed
        return (UNITS[frm][0], to, target_quantity(question))
    _, _, whole, _, part, target = parsed
    if UNITS[whole][0] != UNITS[part][0] or UNITS[whole][0] != UNITS[target][0]:
        raise ValueError("cross-family mixed")
    return (UNITS[whole][0], target, target_quantity(question))


def verify(rows: list[dict]) -> None:
    seen = set()
    for r in rows:
        key = semantic_key(r["messages"][0]["content"])
        if key in seen:
            raise SystemExit(f"duplicate semantic key: {r['id']}")
        seen.add(key)
    verify_one(rows)


def build_rule_rows(target: int, exclude_keys: set | None = None,
                    history_keys: set | None = None,
                    history_complete: bool = True,
                    paraphrase_surface: bool = True) -> list[dict]:
    exclude_keys = exclude_keys or set()
    history_keys = history_keys or set()
    rows, keys = [], set()
    variant_rng = random.Random(20261202)

    def add(candidate: dict) -> bool:
        if paraphrase_surface and variant_rng.random() < 0.5:
            question = candidate["messages"][0]["content"]
            varied, _ = paraphrase(question, "units", variant_rng, mode="train", max_rules=2)
            if varied != question:
                candidate["messages"][0]["content"] = varied
        key = semantic_key(candidate["messages"][0]["content"])
        if key in keys or key in exclude_keys:
            return False
        verify([candidate])
        keys.add(key)
        if key in history_keys:
            candidate["exposure"] = "seen_in_init"
        elif history_complete:
            candidate["exposure"] = "unseen_in_init"
        else:
            candidate["exposure"] = "unknown_exposure"
        rows.append(candidate)
        return True

    for big, small in FACTS:
        f = factor(big, small)
        family = f"{UNITS[big][0]}:{big}-{small}"
        for value in (2, 3, 4, 5):
            add(row("apply", "direct", family,
                    f"{value}{big}等于多少{small}？",
                    f"答案：{value * f}{small}。", value * f, big, small))
            if len(rows) >= target:
                return rows
            value2 = value * f
            add(row("apply", "direct", family,
                    f"{value2}{small}等于多少{big}？",
                    f"答案：{value}{big}。", value, small, big))
            if len(rows) >= target:
                return rows
    def mixed_candidates(whole, part, target_unit, scale):
        for a in (2, 3, 4, 5):
            for b in range(1, scale):
                result = a * scale + b
                q = a + Fraction(b, scale)
                if not (2 <= q < 6):
                    continue
                yield row("mixed", "mixed", f"{UNITS[whole][0]}:{whole}-{part}",
                          f"{a}{whole}{b}{part}等于多少{target_unit}？",
                          f"{a}{whole}={a * scale}{target_unit}，{a * scale}+{b}={result}{target_unit}；答案：{result}{target_unit}。",
                          result, whole, target_unit)

    generators = [mixed_candidates(*family) for family in MIXED_FAMILIES]
    while len(rows) < target:
        progressed = False
        for generator in generators:
            for candidate in generator:
                if add(candidate):
                    progressed = True
                    break
            if len(rows) >= target:
                return rows
        if not progressed:
            break
    return rows


def build_rows(target: int = 1000, **kwargs) -> list[dict]:
    return build_rule_rows(target, **kwargs)


def scan_history(paths: list[Path]) -> tuple[set, dict]:
    keys, meta = set(), {}
    for path in paths:
        if not path.exists():
            continue
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            for line in fh:
                digest.update(line)
                if not line.strip():
                    continue
                row_ = json.loads(line)
                user = next((m.get("content", "") for m in row_.get("messages", [])
                             if m.get("role") == "user"), "")
                try:
                    keys.add(semantic_key(user))
                except (ValueError, KeyError):
                    pass
        meta[str(path)] = {"sha256": digest.hexdigest(), "bytes": path.stat().st_size}
    return keys, meta


def load_eval_keys(paths: list[Path]) -> tuple[set, dict]:
    keys, meta = set(), {}
    for path in paths:
        if not path.exists():
            continue
        raw = path.read_bytes()
        meta[str(path)] = {"sha256": hashlib.sha256(raw).hexdigest(), "rows": 0,
                           "parsed": 0, "unparsed": 0}
        for line in raw.decode("utf-8").splitlines():
            if not line.strip():
                continue
            row_ = json.loads(line)
            user = next((m.get("content", "") for m in row_.get("messages", [])
                         if m.get("role") == "user"), "")
            meta[str(path)]["rows"] += 1
            try:
                keys.add(semantic_key(user))
                meta[str(path)]["parsed"] += 1
            except (ValueError, KeyError):
                meta[str(path)]["unparsed"] += 1
    return keys, meta


def build_facts() -> list[dict]:
    return [r for r in proto.build_rows() if r["kind"] == "fact"]


def oov_chars(rows: list[dict], vocabulary: set[str]) -> str:
    missing = set()
    for r in rows:
        for message in r["messages"]:
            missing.update(ch for ch in message["content"] if ch not in vocabulary)
    return "".join(sorted(missing))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/units-elementary-1k-v1")
    ap.add_argument("--target", type=int, default=1000)
    ap.add_argument("--no-history", action="store_true")
    ap.add_argument("--no-paraphrase", action="store_true")
    ap.add_argument("--checkpoint", default=DEFAULT_CHECKPOINT)
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"exists: {out}")

    eval_paths = [
        Path("data/units-elementary-proto-v3/dev.jsonl"),
        Path("data/units-elementary-proto-v3/paraphrase_holdout.jsonl"),
        Path("data/units-elementary-proto-v3/paraphrase_holdout_canonical.jsonl"),
        Path("data/units-elementary-proto-v3/number_transfer_holdout.jsonl"),
        Path("data/composition-probes-v1/units.jsonl"),
    ]
    exclude, eval_meta = load_eval_keys(eval_paths)
    expected_history = [
        Path("data/mixed-7m/v1/train.jsonl"),
        Path("data/multihop-six-replay/v1/replay.jsonl"),
    ]
    history, history_meta = (set(), {}) if args.no_history else scan_history(expected_history)
    history_complete = (not args.no_history) and all(p.exists() for p in expected_history)
    rows = build_rule_rows(args.target, exclude, history, history_complete,
                           paraphrase_surface=not args.no_paraphrase)
    verify(rows)
    facts = build_facts()
    verify_one(facts)

    if len(rows) < args.target:
        raise SystemExit(f"only built {len(rows)} unique rule rows")

    checkpoint = json.loads(Path(args.checkpoint).read_text(encoding="utf-8"))
    vocabulary = set(checkpoint["vocabulary"])
    oov = oov_chars(rows + facts, vocabulary)
    if oov:
        raise SystemExit(f"OOV against {args.checkpoint}: {oov}")

    out.mkdir(parents=True)
    def write(name, items):
        digest = hashlib.sha256()
        with (out / name).open("wb") as fh:
            for item in items:
                raw = (json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                fh.write(raw)
                digest.update(raw)
        return digest.hexdigest()

    train_sha = write("train.jsonl", rows)
    facts_sha = write("facts.jsonl", facts)
    exposure = Counter(r["exposure"] for r in rows)
    eval_exposure = {}
    for path in eval_paths:
        if not path.exists():
            continue
        keys, _ = load_eval_keys([path])
        if history_complete:
            seen, unknown = len(keys & history), 0
        else:
            seen, unknown = len(keys & history), len(keys - history)
        eval_exposure[str(path)] = {
            "keys": len(keys), "seen_in_init": seen,
            "unknown_exposure": unknown,
            "unseen_in_init": len(keys) - seen - unknown,
        }
    schema = {1000: "units-elementary-1k-v1",
              10000: "units-elementary-10k-v1"}.get(args.target,
                                                    f"units-elementary-{args.target}-v1")
    manifest = {
        "schema": schema,
        "status": "frozen-before-training",
        "target_rule_rows": args.target,
        "rule_rows": len(rows),
        "fact_rows": len(facts),
        "unique_rule_keys": len({semantic_key(r["messages"][0]["content"]) for r in rows}),
        "quantity_range": [str(min(normalized_quantity(r["messages"][0]["content"]) for r in rows)),
                           str(max(normalized_quantity(r["messages"][0]["content"]) for r in rows))],
        "families": dict(sorted(Counter(r["family"].split(":")[0] for r in rows).items())),
        "kinds": dict(sorted(Counter(r["kind"] for r in rows).items())),
        "exposure": dict(exposure),
        "eval_overlap_keys": len(exclude & {semantic_key(r["messages"][0]["content"]) for r in rows}),
        "eval_sources": eval_meta,
        "eval_exposure": eval_exposure,
        "history_complete": history_complete,
        "history_sources": history_meta,
        "oov_chars": oov,
        "vocab_checkpoint": args.checkpoint,
        "vocabulary_size": len(vocabulary),
        "file_hashes": {"train.jsonl": train_sha, "facts.jsonl": facts_sha},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    (out / "exposure-audit.json").write_text(
        json.dumps({"rule_exposure": dict(exposure), "eval_exposure": eval_exposure,
                    "history_complete": history_complete,
                    "history_sources": history_meta}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
