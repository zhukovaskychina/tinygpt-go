#!/usr/bin/env python3
"""Build F-A control and F-B direction-balanced format arms without training."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units_format_ratio import direct_row
from build_units_prototype import FACTS
from build_units_trace_supervision import TRAIN_VALUES, build_trace


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_jsonl(path: Path, rows: list[dict]) -> str:
    digest = hashlib.sha256()
    with path.open("wb") as handle:
        for row in rows:
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            handle.write(raw)
            digest.update(raw)
    return digest.hexdigest()


def build_maps() -> tuple[dict[str, dict], dict[str, dict]]:
    trace = {row["messages"][0]["content"]: row for row in build_trace()}
    direct = {}
    for big, small in FACTS:
        for value in TRAIN_VALUES:
            for forward in (True, False):
                row = direct_row(big, small, value, forward)
                direct[row["messages"][0]["content"]] = row
    return trace, direct


def select_balanced(ratio_rows: list[dict], trace: dict[str, dict],
                    direct: dict[str, dict], seed: str) -> list[dict]:
    selected_rows = [row for row in ratio_rows if row["kind"] in ("apply-trace", "apply-direct")]
    groups = {}
    for row in selected_rows:
        question = row["messages"][0]["content"]
        source = trace.get(question) or direct.get(question)
        if source is None:
            raise ValueError(f"missing alternate format: {question}")
        key = (source["family"], source["from_unit"], source["to_unit"])
        groups.setdefault(key, []).append(question)
    chosen = set()
    for key, questions in groups.items():
        if len(questions) != 8:
            raise ValueError(f"{key}: expected 8 questions, got {len(questions)}")
        ordered = sorted(questions, key=lambda q: sha_text(f"{seed}|{key[0]}|{key[1]}|{key[2]}|{q}"))
        chosen.update(ordered[:4])
    out = []
    for row in ratio_rows:
        if row["kind"] not in ("apply-trace", "apply-direct"):
            out.append(row)
            continue
        question = row["messages"][0]["content"]
        out.append(trace[question] if question in chosen else direct[question])
    return out


def audit(rows: list[dict]) -> dict:
    selected = [row for row in rows if row["kind"] in ("apply-trace", "apply-direct")]
    by_direction = Counter()
    by_family = Counter()
    by_value = Counter()
    for row in selected:
        direction = f"{row['from_unit']}->{row['to_unit']}"
        by_direction[f"{direction}|{row['format']}"] += 1
        by_family[f"{row['family'].split(':')[0]}|{row['format']}"] += 1
        question = row["messages"][0]["content"]
        digits = "".join(ch for ch in question.split("等于")[0] if ch.isdigit())
        by_value[f"{digits}|{row['format']}"] += 1
    return {"rows": len(rows), "selected": len(selected),
            "trace": sum(row["kind"] == "apply-trace" for row in selected),
            "direct": sum(row["kind"] == "apply-direct" for row in selected),
            "by_direction": dict(sorted(by_direction.items())),
            "by_family": dict(sorted(by_family.items())),
            "by_value": dict(sorted(by_value.items()))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ratio", type=Path, required=True)
    ap.add_argument("--coarse", type=Path, required=True)
    ap.add_argument("--calc", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", default="20261203-F")
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    ratio_rows = [json.loads(line) for line in args.ratio.read_text(encoding="utf-8").splitlines()
                  if line.strip()]
    calc_rows = [json.loads(line) for line in args.calc.read_text(encoding="utf-8").splitlines()
                 if line.strip()]
    coarse_raw = args.coarse.read_bytes()
    trace, direct = build_maps()
    balanced = select_balanced(ratio_rows, trace, direct, args.seed)
    args.out.mkdir(parents=True)
    fa_sha = write_jsonl(args.out / "f-a.jsonl", [json.loads(line) for line in coarse_raw.decode("utf-8").splitlines() if line.strip()])
    fb_sha = write_jsonl(args.out / "f-b.jsonl", balanced + calc_rows)
    a_rows = [json.loads(line) for line in (args.out / "f-a.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    b_rows = [json.loads(line) for line in (args.out / "f-b.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    a_questions = [r["messages"][0]["content"] for r in a_rows]
    b_questions = [r["messages"][0]["content"] for r in b_rows]
    if Counter(a_questions) != Counter(b_questions):
        raise SystemExit("F-A/F-B question sets differ")
    ratio_a = [r for r in ratio_rows if r["kind"] in ("apply-trace", "apply-direct")]
    ratio_b = [r for r in balanced if r["kind"] in ("apply-trace", "apply-direct")]
    manifest = {
        "schema": "units-format-balance-v1",
        "seed": args.seed,
        "coarse_source": str(args.coarse),
        "coarse_sha256": hashlib.sha256(coarse_raw).hexdigest(),
        "ratio_source": str(args.ratio),
        "calc_source": str(args.calc),
        "calc_sha256": hashlib.sha256(args.calc.read_bytes()).hexdigest(),
        "question_set_sha256": sha_text("\n".join(sorted(a_questions))),
        "f-a": {"sha256": fa_sha, "total_rows": len(a_rows), "calc_rows": 240, **audit(ratio_a)},
        "f-b": {"sha256": fb_sha, "total_rows": len(b_rows), "calc_rows": 240, **audit(ratio_b)},
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
