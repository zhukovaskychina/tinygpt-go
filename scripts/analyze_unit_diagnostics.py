#!/usr/bin/env python3
"""Split unit-training diagnostics by task kind, exposure, form and answer field."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_prototype import UNITS
from paraphrase_bank import canonicalize

NUM = re.compile(r"(-?\d+(?:\.\d+)?)\s*([^\s，。；：、0-9]+)")
ANSWER_FIELD = re.compile(r"答案：([^。\n]*)")
PARAPHRASE_MARKERS = ("公里", "公斤", "公分", "块", "平米", "是多少", "合多少")


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def load_predictions(path: Path, contains: str = "") -> list[str]:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if " | " in line]
    if contains:
        lines = [line for line in lines if contains in line.split(" | ", 1)[0]]
    return [line.split(" | ", 1)[1] for line in lines]


def final_answer(text: str):
    """Return the one explicit final answer, or None if the field is ambiguous."""
    text = canonicalize(text.strip(), "units")
    matches = list(ANSWER_FIELD.finditer(text))
    if len(matches) != 1:
        return None
    segment = matches[0].group(1)
    after = text[matches[0].end():].strip()
    if after != "。":
        return None
    found = NUM.findall(segment)
    if len(found) != 1:
        return None
    value, unit = found[0]
    if unit not in UNITS:
        return None
    try:
        return Fraction(value), unit
    except ValueError:
        return None


def answer_prefix(text: str) -> str:
    text = canonicalize(text.strip(), "units")
    return re.sub(r"\s+", "", text.rsplit("答案：", 1)[0])


def answer_marker_period(text: str) -> bool:
    """Proxy: exactly one answer marker, a period, and no trailing text."""
    stripped = text.strip()
    matches = list(ANSWER_FIELD.finditer(canonicalize(stripped, "units")))
    return (len(matches) == 1
            and stripped.endswith("。")
            and canonicalize(stripped, "units")[matches[0].end():].strip() == "。")


def derivation_prefix_exact(pred: str, target: str) -> bool | None:
    """Proxy: normalized text before 答案： equals the gold prefix exactly."""
    if "答案：" not in target:
        return None
    target_prefix = answer_prefix(target)
    if not target_prefix:
        return None
    return answer_prefix(pred) == target_prefix


def direction(row: dict) -> str:
    frm, to = row.get("from_unit"), row.get("to_unit")
    if frm in UNITS and to in UNITS:
        a, b = UNITS[frm][1], UNITS[to][1]
        return "to_smaller" if b < a else "to_larger" if b > a else "same"
    return "unknown"


def unit_pair(row: dict) -> str:
    frm, to = row.get("from_unit"), row.get("to_unit")
    return f"{frm}->{to}" if frm and to else row.get("family", "unknown")


def question_form(text: str) -> str:
    return "paraphrase" if any(marker in text for marker in PARAPHRASE_MARKERS) else "canonical"


def split(rows: list[dict], preds: list[str], seen_counts: dict | None = None,
          source_index: int = 0) -> dict:
    if len(rows) != len(preds):
        raise ValueError(f"rows {len(rows)} != predictions {len(preds)}")
    meta_present = seen_counts is not None
    seen_counts = seen_counts or {}
    buckets = defaultdict(lambda: Counter(
        total=0, strict_full=0, numeric_unit_match=0, answer_marker_period=0,
        derivation_prefix_exact=0, derivation_prefix_scored=0, exposure=0))
    for index, (row, pred) in enumerate(zip(rows, preds)):
        target = row["messages"][-1]["content"]
        kind = row.get("kind", "unknown")
        form = question_form(row["messages"][0]["content"])
        family = row.get("family", "")
        pair = unit_pair(row)
        direction_name = direction(row)
        key = f"{source_index}:{index}"
        count = int(seen_counts.get(key, 0))
        exposure_status = ("unknown" if not meta_present
                           else "seen" if count else "unseen")
        keys = [("kind", kind), ("form", form), ("family", family),
                ("unit_pair", pair), ("direction", direction_name),
                ("exposure", exposure_status),
                ("kind_form", f"{kind}|{form}"),
                ("kind_direction", f"{kind}|{direction_name}"),
                ("kind_exposure", f"{kind}|{exposure_status}")]
        strict = re.sub(r"\s+", "", pred.strip()) == re.sub(r"\s+", "", target.strip())
        numeric = final_answer(pred) is not None and final_answer(pred) == final_answer(target)
        marker = answer_marker_period(pred)
        deriv = derivation_prefix_exact(pred, target)
        for bucket_key in keys:
            b = buckets[bucket_key]
            b["total"] += 1
            b["strict_full"] += int(strict)
            b["numeric_unit_match"] += int(numeric)
            b["answer_marker_period"] += int(marker)
            b["exposure"] += count
            if deriv is not None:
                b["derivation_prefix_scored"] += 1
                b["derivation_prefix_exact"] += int(deriv)
    return {f"{k[0]}:{k[1]}": dict(v) for k, v in sorted(buckets.items())}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", type=Path, required=True)
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--meta", type=Path)
    ap.add_argument("--raw-contains", default="")
    ap.add_argument("--source-index", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    rows, preds = load_rows(args.new), load_predictions(args.raw, args.raw_contains)
    meta = json.loads(args.meta.read_text(encoding="utf-8")) if args.meta else {}
    report = {
        "data": str(args.new),
        "data_sha256": sha256(args.new),
        "raw": str(args.raw),
        "raw_sha256": sha256(args.raw),
        "source_index": args.source_index,
        "rows": len(rows),
        "unique_seen_rows": len(meta.get("new_seen_counts", {})),
        "buckets": split(rows, preds, meta.get("new_seen_counts") if meta else None,
                         args.source_index),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
