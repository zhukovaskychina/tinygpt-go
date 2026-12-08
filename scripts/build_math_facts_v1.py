#!/usr/bin/env python3
"""Build the missing elementary fact tables (0-9 mul/add/sub).

The v1/extra corpora start at two-digit operands, so 7x8 never appears and the
model cannot answer it in any phrasing. This corpus covers every table fact in
several phrasings and both views.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"

PHRASINGS = {
    "mul": ["请计算{a}乘{b}。", "{a}乘{b}等于多少？", "{a}乘{b}是多少？",
            "帮我算一下{a}乘{b}。", "{a}乘以{b}是多少？", "{a}×{b}=？"],
    "add": ["请计算{a}加{b}。", "{a}加{b}等于多少？", "{a}加{b}是多少？",
            "帮我算一下{a}加{b}。", "{a}和{b}加起来是多少？", "{a}+{b}=？"],
    "sub": ["请计算{a}减{b}。", "{a}减{b}等于多少？", "{a}减{b}是多少？",
            "帮我算一下{a}减{b}。", "从{a}里减去{b}是多少？", "{a}-{b}=？"],
}
VERBS = {"mul": "乘", "add": "加", "sub": "减"}

CN = "零一二三四五六七八九"


def cn_num(n: int) -> str:
    if n < 10:
        return CN[n]
    if n == 10:
        return "十"
    tens, ones = divmod(n, 10)
    head = "" if tens == 1 else CN[tens]
    return head + "十" + (CN[ones] if ones else "")


def kou_jue(a: int, b: int) -> str:
    """Traditional multiplication rhyme, smaller factor first."""
    x, y = (a, b) if a <= b else (b, a)
    if x == 1 and y == 1:
        return "一一得一"
    if x == 1:
        return f"一{CN[y]}得{CN[y]}"
    product = x * y
    return f"{CN[x]}{CN[y]}{'得' if product < 10 else ''}{cn_num(product)}"


def row(category, q, content, answer, idx, sha, family):
    start = content.rindex("答案：") + 3
    return {"schema": SCHEMA, "id": f"{category}-{idx:06d}", "capability": "math",
            "category": category, "subject": "mathematics", "format": family,
            "messages": [{"role": "user", "content": q},
                         {"role": "assistant", "content": content}],
            "answer_spans": [{"message_index": 1, "start": start,
                              "end": start + len(answer)}],
            "split": "train", "source_origin_class": "new",
            "quality_status": "programmatic-verified-facts-v1",
            "training_ready": True, "deployment": False,
            "metadata": {"family": family},
            "provenance": {"generator": "scripts/build_math_facts_v1.py",
                           "generator_sha256": sha, "split": "train"}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--vocab", type=Path, required=True)
    args = ap.parse_args()

    if any(args.out.glob("*.jsonl")):
        raise FileExistsError(f"refusing to overwrite {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)
    vocab = set(args.vocab.read_text(encoding="utf-8"))
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    rows = []
    for op in ("mul", "add", "sub"):
        for a in range(0, 10):
            for b in range(0, 10):
                if op == "sub" and a < b:
                    continue
                value = a * b if op == "mul" else (a + b if op == "add" else a - b)
                answer = str(value)
                for q in PHRASINGS[op]:
                    question = q.format(a=a, b=b)
                    proof = f"推导：{a}{VERBS[op]}{b}等于{answer}；答案：{answer}。"
                    direct = f"答案：{answer}。"
                    rows.append(row(f"p0-math-facts-{op}", question, proof, answer,
                                    len(rows), sha, "proof"))
                    rows.append(row(f"p0-math-facts-{op}", question, direct, answer,
                                    len(rows), sha, "direct"))

    for a in range(1, 10):
        for b in range(a, 10):
            rhyme = kou_jue(a, b)
            x, y = (a, b) if a <= b else (b, a)
            questions = [
                f"{a}乘{b}的口诀是什么？",
                f"{CN[x]}{CN[y]}多少？",
                f"背一下{a}乘{b}的口诀。",
                f"{CN[x]}{CN[y]}是几？",
            ]
            for question in questions:
                content = f"答案：{rhyme}。"
                rows.append(row("p0-math-facts-koujue", question, content, rhyme,
                                len(rows), sha, "direct"))

    seen, bad = set(), []
    for r in rows:
        q, c = r["messages"][0]["content"], r["messages"][1]["content"]
        if "\n" in q + c:
            bad.append(("newline", r["id"]))
        if not set(q + c) <= vocab:
            bad.append(("oov", r["id"]))
        seen.add((q, c, r["format"]))
    if bad:
        raise SystemExit(f"invalid rows: {bad[:5]}")

    path = args.out / "facts.train.jsonl"
    with open(path, "x", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest = {"schema": "math-facts-v1", "rows": len(rows),
                "unique_question_view": len(seen),
                "files": {"facts.train.jsonl": {
                    "rows": len(rows),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}},
                "generator_sha256": sha, "deployment": False, "training_ready": True}
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "unique": len(seen)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
