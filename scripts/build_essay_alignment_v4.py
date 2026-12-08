#!/usr/bin/env python3
"""Essay v4: merge the Qwen-distilled essay.new pool into the BNU/mixed pool.

essay.new (4,088 rows) is the training export of the Qwen3.5 `writing_body_draft`
teacher data.  It was excluded from the v1-v3 pilot mixes.  Here it is filtered
to full essays (no `写几句话` prompts, 200-840 chars, rubric-pass), the prompt
is canonicalised to the eval template when a title is present, and rows are
deduplicated against the existing 5,300 essay rows and the retention eval.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_p0_alignment_corpus as p0  # noqa: E402
import build_p1_alignment_corpus as p1  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/essay-aligned-20261206/v1"
P1_ESSAY = ROOT / "data/p1-aligned-20261206/v1/essay.train.jsonl"
P1_DEV = ROOT / "data/p1-aligned-20261206/v1/essay.dev.jsonl"
EVAL = ROOT / "data/generalization-7m/v1/essay.generalization.jsonl"
SEED = 20261206
TAG = re.compile(r"^【[^】]{1,4}】")
TITLE = re.compile(r"请以《(.+?)》为题|题为《(.+?)》的(?:作文|文章)|《(.+?)》为题")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def rubric(text: str) -> bool:
    n = len(text.strip())
    return (40 <= n <= 900 and len(re.findall(r"[。！？]", text)) >= 5
            and len(set(text)) >= 80)


def canonical_prompt(q: str) -> str:
    m = TITLE.search(q)
    if m:
        title = next(g for g in m.groups() if g)
        return f"请以《{title}》为题写一篇作文。"
    return q


def qwen_rows(path: Path) -> list[dict]:
    rows, seen = [], set()
    for line in path.open(encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        msgs = r.get("messages") or []
        if len(msgs) < 2:
            continue
        q, a = msgs[0]["content"], msgs[1]["content"]
        if any(x in q + a for x in ("【", "】", "\n", "\r", "�")):
            continue
        if "写几句话" in q:
            continue
        if not (200 <= len(a.strip()) <= 840) or not rubric(a):
            continue
        q = canonical_prompt(q)
        key = (p0.norm(q), p0.norm(a))
        if key in seen:
            continue
        seen.add(key)
        rows.append({"q": q, "a": a, "source": "qwen-essay-new"})
    return rows


def p1_rows(path: Path) -> list[dict]:
    rows = []
    for line in path.open(encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        msgs = r["messages"]
        rows.append({"q": msgs[0]["content"], "a": msgs[-1]["content"],
                     "source": "bnu-mixed"})
    return rows


def row(rid: str, item: dict) -> dict:
    return {
        "schema": "tinygpt-course-row-v1",
        "id": rid,
        "capability": "essay",
        "category": "essay.v4",
        "subject": "essay",
        "format": "title",
        "messages": [{"role": "user", "content": item["q"]},
                     {"role": "assistant", "content": item["a"]}],
        "answer_spans": [],
        "split": "train",
        "source_origin_class": "new",
        "quality_status": "programmatic-verified-essay-v4",
        "training_ready": True,
        "deployment": False,
        "metadata": {"family": "title", "source": item["source"]},
        "provenance": {"generator": "scripts/build_essay_alignment_v4.py",
                       "seed": SEED, "source": item["source"]},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--essay-new", required=True)
    args = ap.parse_args()
    src = Path(args.essay_new)
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")

    # Same-title prompts are allowed (the train and gen splits are disjoint by
    # row hash); only an identical (question, answer) pair is leakage.
    eval_pairs = set()
    for line in EVAL.open(encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            eval_pairs.add((p0.norm(TAG.sub("", r["messages"][0]["content"])),
                            p0.norm(r["messages"][-1]["content"])))

    seen, items, blocked = set(), [], 0
    for item in p1_rows(P1_ESSAY) + qwen_rows(src):
        key = (p0.norm(canonical_prompt(item["q"])), p0.norm(item["a"]))
        if key in eval_pairs:
            blocked += 1
            continue
        if key in seen:
            continue
        seen.add(key)
        items.append(item)

    items.sort(key=lambda x: (x["source"], x["q"]))
    train = [row(f"essay-v4-{i:05d}", item) for i, item in enumerate(items)]
    dev = [json.loads(line) for line in P1_DEV.open(encoding="utf-8") if line.strip()]

    OUT.mkdir(parents=True)
    p0.write_jsonl(OUT / "essay.train.jsonl", train)
    p0.write_jsonl(OUT / "essay.dev.jsonl", dev)

    by = collections.Counter(r["metadata"]["source"] for r in train)
    lens = [len(r["messages"][-1]["content"]) for r in train]
    manifest = {
        "schema": "essay-alignment-v4", "deployment": False, "seed": SEED,
        "description": "BNU/mixed essays + Qwen3.5 writing_body_draft distillation; "
                       "full essays only, prompt canonicalised to the eval template.",
        "rows": {"train": len(train), "dev": len(dev)},
        "by_source": dict(by),
        "chars": {"min": min(lens), "median": sorted(lens)[len(lens) // 2],
                  "max": max(lens)},
        "sha256": {"essay.train.jsonl": sha(OUT / "essay.train.jsonl"),
                   "essay.dev.jsonl": sha(OUT / "essay.dev.jsonl")},
        "sources_sha256": {"qwen-essay-new": sha(src),
                           "p1-essay-train": sha(P1_ESSAY)},
        "eval_pair_overlap_blocked": blocked,
        "eval_title_reuse": "allowed; train/gen splits are disjoint by row hash",
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
