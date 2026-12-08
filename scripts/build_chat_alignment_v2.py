#!/usr/bin/env python3
"""Rebuild the chat pool so every question form keeps its source answer.

v1 synthesised persona/unknown rows by pairing a random question with a random
answer from the same family.  The retention chat eval is exact-match, so that
taught the model to pick any valid paraphrase instead of the one the question
form expects.  v2 only uses genuine (question, answer) pairs from the
mixed-7m train split; extra rows are made by varying the question lead/tail
while holding the answer fixed.
"""
from __future__ import annotations

import collections
import hashlib
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_p0_alignment_corpus as p0  # noqa: E402
import build_p1_alignment_corpus as p1  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/chat-fix-20261206/v1"
MIXED = ROOT / "data/mixed-7m/v1"
EVAL = ROOT / "data/generalization-7m/v1"
SEED = 20261206
TAG = re.compile(r"^【[^】]{1,4}】")

# Persona/knowledge question forms are a small closed set in the source, so the
# pool is capped by their paraphrase capacity; unknown gets the rest.
QUOTA = {"name": 950, "grade": 620, "city": 590, "father": 1300,
         "unknown": 9600, "knowledge": 1050, "math": 2250, "other": 500}

LEADS = ["", "小兔，", "告诉我一下，", "我想知道", "能不能告诉我，", "请问",
         "请问一下，", "能告诉我"]
TAILS = ["？", "呀？", "呢？", "啊？", "，可以说说吗？"]
IMPERATIVE = ("请", "算", "用", "帮", "给", "告诉", "介绍", "解释", "推导", "教")
UNKNOWN_ANSWERS = ("我还不会用这个算题", "这个我没学过", "这题我还不会算",
                   "我还不会这个", "这个我还没学过", "这个词我不太懂",
                   "我还不会自己算")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def family(text: str) -> str:
    if any(w in text for w in ("微积分", "导数", "不定积分", "微分方程", "线性代数",
                               "矩阵", "特征向量", "相对论", "级数")):
        return "unknown"
    if any(w in text for w in ("红楼梦", "作者", "三角形", "内角", "直角",
                               "积分", "换什么")):
        return "knowledge"
    if "你" in text and any(w in text for w in ("几年级", "年级")):
        return "grade"
    if "你" in text and any(w in text for w in ("城市", "住在哪", "哪里住",
                                                "学校在", "哪座城市", "住在哪里")):
        return "city"
    if "你" in text and any(w in text for w in ("爸爸", "父亲", "爹", "老爸")):
        return "father"
    if re.search(r"(你叫什么|你是谁|你的名字|怎么称呼|介绍一下你|介绍你自己|"
                 r"自我介绍|你自己叫什么|你怎么称呼)", text):
        return "name"
    if re.search(r"\d", text) and any(w in text for w in ("加", "减", "乘", "除",
                                                          "等于", "+", "算")):
        return "math"
    return "other"


def usable(q: str, a: str) -> bool:
    text = q + a
    return (bool(q.strip()) and bool(a.strip()) and len(a) <= 200
            and not any(ch in text for ch in ("【", "】", "\n", "\r", "�")))


def load_pairs() -> dict[str, list[tuple[str, str]]]:
    pools = collections.defaultdict(list)
    for line in (MIXED / "train.jsonl").open(encoding="utf-8"):
        if "【对话】" not in line:
            continue
        r = json.loads(line)
        msgs = r.get("messages") or []
        if len(msgs) < 2 or msgs[0]["role"] != "user" or msgs[1]["role"] != "assistant":
            continue
        q = TAG.sub("", msgs[0]["content"], count=1)
        a = msgs[1]["content"]
        if not usable(q, a):
            continue
        fam = family(q)
        if fam == "unknown" and not a.startswith(UNKNOWN_ANSWERS):
            continue
        pools[fam].append((q, a))
    return pools


def majority(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Keep one answer per normalised question (the most frequent one)."""
    counts = collections.defaultdict(collections.Counter)
    for q, a in pairs:
        counts[p0.norm(q)][a] += 1
    seen = set()
    out = []
    for q, a in pairs:
        key = p0.norm(q)
        if key in seen:
            continue
        seen.add(key)
        out.append((q, counts[key].most_common(1)[0][0]))
    return out


TAIL_PHRASE = re.compile(r"(，|,)?(可以说说吗|可以讲讲吗|好不好|好吗|行吗)$")


def question_forms(q: str) -> list[str]:
    lead = next((l for l in LEADS[1:] if q.startswith(l)), "")
    core = q[len(lead):] if lead else q
    core = core.rstrip("？?。！!，, ")
    core = TAIL_PHRASE.sub("", core)
    core = core.rstrip("？?。！!，, 呀呢吗啊吧")
    leads = [lead] if core.startswith(IMPERATIVE) else LEADS
    return [f"{l}{core}{t}" for l in leads for t in TAILS]


def build_pool(bases: list[tuple[str, str]], quota: int,
               forbidden: set[str], rng: random.Random,
               paraphrasable: bool) -> list[tuple[str, str]]:
    cand, seen = [], set()
    for q, a in bases:
        forms = question_forms(q) if paraphrasable else [q]
        for form in forms:
            key = (p0.norm(form), p0.norm(a))
            if key in seen or key[0] in forbidden:
                continue
            seen.add(key)
            cand.append((form, a))
    rng.shuffle(cand)
    if len(cand) < quota:
        print(f"  capacity {len(cand)} < quota {quota}; using all")
    return cand[:quota]


def row(rid: str, fam: str, q: str, a: str, split: str) -> dict:
    return {
        "schema": "tinygpt-course-row-v1",
        "id": rid,
        "capability": "chat",
        "category": f"chat.v2-{fam}",
        "subject": "chat",
        "format": fam,
        "messages": [{"role": "user", "content": q},
                     {"role": "assistant", "content": a}],
        "answer_spans": [{"message_index": 1, "start": 0, "end": len(a)}],
        "split": split,
        "source_origin_class": "new",
        "quality_status": "programmatic-verified-chat-v2",
        "training_ready": True,
        "deployment": False,
        "metadata": {"family": fam, "chat_version": 2},
        "provenance": {"generator": "scripts/build_chat_alignment_v2.py",
                       "seed": SEED, "source": "mixed-7m/v1/train.jsonl",
                       "method": "genuine pair + answer-preserving question paraphrase"},
    }


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")
    rng = random.Random(SEED)
    forbidden = set()
    for line in (EVAL / "chat.generalization.jsonl").open(encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            forbidden.add(p0.norm(TAG.sub("", r["messages"][0]["content"])))

    pools = load_pairs()
    train = []
    for fam, quota in QUOTA.items():
        bases = majority(pools.get(fam, []))
        rows = build_pool(bases, quota, forbidden, rng,
                          paraphrasable=fam not in ("math", "other"))
        for q, a in rows:
            train.append(row(f"chat-v2-{len(train):05d}", fam, q, a, "train"))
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
        a = msgs[1]["content"]
        if not usable(q, a) or p0.norm(q) in forbidden:
            continue
        dev.append(row(f"chat-v2-dev-{len(dev):04d}", family(q), q, a, "dev"))

    train.sort(key=lambda r: r["id"])
    OUT.mkdir(parents=True)
    p0.write_jsonl(OUT / "chat.train.jsonl", train)
    p0.write_jsonl(OUT / "chat.dev.jsonl", dev)

    fam_train = collections.Counter(r["metadata"]["family"] for r in train)
    fam_dev = collections.Counter(r["metadata"]["family"] for r in dev)
    manifest = {
        "schema": "chat-alignment-v2", "deployment": False, "seed": SEED,
        "description": "Chat rows with genuine question-answer pairing; "
                       "extra coverage comes from answer-preserving lead/tail paraphrases.",
        "rows": {"train": len(train), "dev": len(dev)},
        "sha256": {"chat.train.jsonl": sha(OUT / "chat.train.jsonl"),
                   "chat.dev.jsonl": sha(OUT / "chat.dev.jsonl")},
        "families": {"train": dict(fam_train), "dev": dict(fam_dev)},
        "quota": QUOTA,
        "eval_question_overlap": sum(1 for r in train + dev
                                     if p0.norm(r["messages"][0]["content"]) in forbidden),
        "sources_sha256": {"mixed-7m/v1/train.jsonl": sha(MIXED / "train.jsonl"),
                           "mixed-7m/v1/dev.jsonl": sha(MIXED / "dev.jsonl"),
                           "generalization-7m/v1/chat.generalization.jsonl":
                               sha(EVAL / "chat.generalization.jsonl")},
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": manifest["rows"], "sha256": manifest["sha256"],
                      "eval_question_overlap": manifest["eval_question_overlap"],
                      "families": manifest["families"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
