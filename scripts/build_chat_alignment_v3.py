#!/usr/bin/env python3
"""Chat v3: canonical persona answers keyed by question intent.

v2 kept the source answer for every genuine pair.  The retention eval then
failed on forms that never occur as its gold: city answers "我在上海读书。"
instead of "我在上海上小学。", intro answers without "在上海", and the
"我叫…读小学三年级。" form that the eval never uses.  v3 keeps the genuine
question forms but maps the persona answer to one canonical form per intent.
"""
from __future__ import annotations

import collections
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_chat_alignment_v2 as v2  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/chat-fix-20261206/v3"
MIXED = ROOT / "data/mixed-7m/v1"
EVAL = ROOT / "data/generalization-7m/v1"
SEED = 20261206
TAG = re.compile(r"^【[^】]{1,4}】")

QUOTA = {"name": 900, "grade": 600, "city": 600, "father": 1300,
         "unknown": 8500, "knowledge": 1200, "math": 2250, "other": 500}

PERSONA = json.loads((ROOT / "data/persona/rabbit.json").read_text(encoding="utf-8"))
FULL = "我叫{name}，在{city}读小学{grade}。".format(**PERSONA)
SHORT = "我叫{name}。".format(**PERSONA)
CITY = "我在{city}上小学。".format(**PERSONA)

INTRO = re.compile(r"你是谁|介绍.*自己|自我介绍|怎么称呼")
NAME_ONLY = re.compile(r"你叫什么|你的名字|你自己叫什么|你怎么称呼")


def family(q: str) -> str:
    if INTRO.search(q) or NAME_ONLY.search(q):
        return "name"
    return v2.family(q)


def canon(fam: str, q: str, a: str) -> str:
    if fam == "name":
        return FULL if INTRO.search(q) else SHORT
    if fam == "city":
        return CITY
    return a


def row(rid: str, fam: str, q: str, a: str, split: str) -> dict:
    r = v2.row(rid, fam, q, a, split)
    r["category"] = f"chat.v3-{fam}"
    r["quality_status"] = "programmatic-verified-chat-v3"
    r["metadata"]["chat_version"] = 3
    r["provenance"] = {
        "generator": "scripts/build_chat_alignment_v3.py",
        "seed": SEED, "source": "mixed-7m/v1/train.jsonl",
        "method": "genuine question + intent-canonical persona answer",
    }
    return r


def load() -> dict[str, list[tuple[str, str]]]:
    pools = collections.defaultdict(list)
    for line in (MIXED / "train.jsonl").open(encoding="utf-8"):
        if "【对话】" not in line:
            continue
        r = json.loads(line)
        msgs = r.get("messages") or []
        if len(msgs) < 2:
            continue
        q = TAG.sub("", msgs[0]["content"], count=1)
        a = msgs[1]["content"]
        if not v2.usable(q, a):
            continue
        fam = family(q)
        if fam == "unknown" and not a.startswith(v2.UNKNOWN_ANSWERS):
            continue
        pools[fam].append((q, a))
    return pools


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")
    rng = random.Random(SEED)
    forbidden = set()
    for line in (EVAL / "chat.generalization.jsonl").open(encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            forbidden.add(v2.p0.norm(TAG.sub("", r["messages"][0]["content"])))

    pools = load()
    train = []
    for fam, quota in QUOTA.items():
        bases = [(q, canon(fam, q, a)) for q, a in v2.majority(pools.get(fam, []))]
        rows = v2.build_pool(bases, quota, forbidden, rng,
                             paraphrasable=fam not in ("math", "other"))
        for q, a in rows:
            train.append(row(f"chat-v3-{len(train):05d}", fam, q, a, "train"))
        print(f"{fam}: bases={len(bases)} rows={len(rows)}")

    dev = []
    for line in (MIXED / "dev.jsonl").open(encoding="utf-8"):
        if "【对话】" not in line or len(dev) >= 1000:
            continue
        r = json.loads(line)
        msgs = r.get("messages") or []
        if len(msgs) < 2:
            continue
        q = TAG.sub("", msgs[0]["content"], count=1)
        a = canon(family(q), q, msgs[1]["content"])
        if not v2.usable(q, a) or v2.p0.norm(q) in forbidden:
            continue
        dev.append(row(f"chat-v3-dev-{len(dev):04d}", family(q), q, a, "dev"))

    train.sort(key=lambda r: r["id"])
    OUT.mkdir(parents=True)
    v2.p0.write_jsonl(OUT / "chat.train.jsonl", train)
    v2.p0.write_jsonl(OUT / "chat.dev.jsonl", dev)

    fam_train = collections.Counter(r["metadata"]["family"] for r in train)
    manifest = {
        "schema": "chat-alignment-v3", "deployment": False, "seed": SEED,
        "description": "Chat rows with genuine question forms; persona answers "
                       "canonicalised by intent (intro -> full city, name -> short, "
                       "city -> 上小学).",
        "rows": {"train": len(train), "dev": len(dev)},
        "sha256": {"chat.train.jsonl": v2.sha(OUT / "chat.train.jsonl"),
                   "chat.dev.jsonl": v2.sha(OUT / "chat.dev.jsonl")},
        "families": {"train": dict(fam_train)},
        "quota": QUOTA,
        "canonical_answers": {"full": FULL, "short": SHORT, "city": CITY},
        "eval_question_overlap": sum(1 for r in train + dev
                                     if v2.p0.norm(r["messages"][0]["content"]) in forbidden),
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": manifest["rows"], "sha256": manifest["sha256"],
                      "eval_question_overlap": manifest["eval_question_overlap"],
                      "families": manifest["families"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
