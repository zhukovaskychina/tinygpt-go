#!/usr/bin/env python3
"""Build proof + direct corpora for the hard math families (v2).

Families covered, matching the frozen p0 templates byte-for-byte:
  mul-3x2, div-3d, fraction-large, geometry-large, parallelogram-large, word-book
Auxiliary families teach the sub-skills used inside those proofs:
  mul-2x1, mul-3x1, mul-4x1, add-large

Every answer is recomputed from the question text. Proof rows end with the
same ``答案：X。`` answer marker as direct rows, so the answer span is explicit.

Rows follow ``tinygpt-course-row-v1``. Frozen p0 train/dev questions are
excluded so the new corpus adds no duplicates of the evaluation set.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"
POS = ["个", "十", "百", "千", "万", "十万", "百万", "千万", "亿"]
SEED = 20261207


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


# ---------------------------------------------------------------- arithmetic

def chain_add(a: int, b: int) -> str:
    """Column addition with carries, least-significant digit first."""
    n = max(len(str(a)), len(str(b)))
    da = [int(x) for x in reversed(str(a).ljust(n, "0"))]
    db = [int(x) for x in reversed(str(b).ljust(n, "0"))]
    carry = 0
    parts = []
    for i in range(n):
        cin = carry
        s = da[i] + db[i] + cin
        carry = s // 10
        pos = POS[i]
        if db[i] == 0 and cin == 0:
            phrase = f"{pos}位{da[i]}不变"
        elif cin:
            phrase = f"{pos}位{da[i]}加{db[i]}加{cin}等于{s}"
        else:
            phrase = f"{pos}位{da[i]}加{db[i]}等于{s}"
        if i < n - 1 and carry:
            phrase += f"，写{s % 10}进{carry}"
        parts.append(phrase)
    return f"{a}加{b}：" + "；".join(parts) + f"；得{a + b}"


def chain_digit_mul(a: int, d: int) -> str:
    """a × single digit d, with the carry shown at each place."""
    digits = [int(c) for c in reversed(str(a))]
    carry = 0
    parts = []
    for i, dig in enumerate(digits):
        cin = carry
        prod = dig * d + cin
        carry = prod // 10
        pos = POS[i]
        if i == len(digits) - 1:
            if cin:
                phrase = f"{pos}位{dig}乘{d}加{cin}等于{prod}"
            else:
                phrase = f"{pos}位{dig}乘{d}等于{prod}"
        else:
            if cin:
                phrase = f"{pos}位{dig}乘{d}加{cin}等于{prod}，写{prod % 10}"
            else:
                phrase = f"{pos}位{dig}乘{d}等于{prod}，写{prod % 10}"
            if carry:
                phrase += f"进{carry}"
        parts.append(phrase)
    return f"{a}乘{d}：" + "；".join(parts) + f"；所以{a}乘{d}等于{a * d}"


def chain_mul(a: int, b: int) -> str:
    """Place-value decomposition of b, then sum the partial products."""
    terms = []
    for place, ch in enumerate(reversed(str(b))):
        digit = int(ch)
        if digit == 0:
            continue
        factor = digit * 10 ** place
        terms.append((factor, a * factor))
    terms.sort(reverse=True)
    stated = "，".join(f"{a}乘{factor}等于{product}" for factor, product in terms)
    if len(terms) == 1:
        total = terms[0][1]
        return f"{a}乘{b}：{stated}；得{total}"
    acc = terms[0][1]
    sums = []
    for _, product in terms[1:]:
        nxt = acc + product
        sums.append(f"{acc}加{product}等于{nxt}")
        acc = nxt
    assert acc == a * b
    return f"{a}乘{b}：{stated}；" + "，".join(sums) + f"；得{acc}"


def chain_div(a: int, d: int) -> str:
    """Long division, one decimal place at a time."""
    assert a % d == 0
    rem = 0
    parts = []
    for i, ch in enumerate(str(a)):
        cur = rem * 10 + int(ch)
        q, rem = cur // d, cur % d
        if i == 0:
            if q == 0:
                phrase = f"{cur}不够除以{d}，商0余{rem}" if rem else f"{cur}不够除以{d}，商0"
            else:
                phrase = f"{cur}除以{d}商{q}余{rem}"
        else:
            phrase = f"落下{ch}得{cur}，{cur}除以{d}商{q}余{rem}"
        parts.append(phrase)
    return f"{a}除以{d}：" + "；".join(parts) + f"；商是{a // d}"


def fraction_answer(num: int, den: int) -> str:
    g = math.gcd(num, den)
    num, den = num // g, den // g
    return str(num) if den == 1 else f"{den}分之{num}"


def chain_fraction(d: int, n1: int, n2: int, op: str) -> tuple[str, str]:
    word = "加" if op == "+" else "减"
    total = n1 + n2 if op == "+" else n1 - n2
    g = math.gcd(total, d)
    red_n, red_d = total // g, d // g
    answer = fraction_answer(total, d)
    chain = f"{d}分之{n1}{word}{d}分之{n2}：分母相同，分子相{word}，{n1}{word}{n2}等于{total}，得{d}分之{total}"
    if g > 1:
        chain += f"；{total}和{d}的最大公因数是{g}，分子分母同除以{g}，得{answer}"
    else:
        chain += f"；{total}和{d}的最大公因数是1，不能约分"
    return chain, answer


# ---------------------------------------------------------------- questions

def q_mul(a: int, b: int) -> str:
    return f"请计算{a}乘{b}。"


def q_div(a: int, d: int) -> str:
    return f"请计算{a}除以{d}。"


def q_fraction(d: int, n1: int, n2: int, op: str) -> str:
    word = "加" if op == "+" else "减"
    return f"请计算{d}分之{n1}{word}{d}分之{n2}。"


def q_geometry(l: int, w: int) -> str:
    return f"长方形长{l}宽{w}，面积是多少？"


def q_parallelogram(b: int, h: int) -> str:
    return f"平行四边形底{b}高{h}，面积是多少？"


def q_word_book(price: int, count: int) -> str:
    return f"小明有一本{price}元的书，买了{count}本，一共多少元？"


# ---------------------------------------------------------------- row build

def make_row(category: str, question: str, proof: str, answer: str, derivation: str,
             index: int, fmt: str, aux: bool, generator_sha: str) -> dict:
    if fmt == "proof":
        content = proof
    else:
        content = f"答案：{answer}。"
    start = content.rindex("答案：") + 3
    end = start + len(answer)
    if content[start:end] != answer:
        raise ValueError(f"answer marker mismatch: {category} {question}")
    return {
        "schema": SCHEMA,
        "id": f"{category}-{index:06d}-{'p' if fmt == 'proof' else 'd'}",
        "capability": "math",
        "category": category,
        "subject": "mathematics",
        "format": fmt,
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": content},
        ],
        "answer_spans": [{"message_index": 1, "start": start, "end": end}],
        "split": "train",
        "source_origin_class": "new",
        "quality_status": "programmatic-verified-proof-v2",
        "training_ready": True,
        "deployment": False,
        "metadata": {"family": category.removeprefix("p0-math-"), "p0_split": "train",
                     "derivation": derivation, "aux": aux},
        "provenance": {"generator": "scripts/build_math_proof_v2.py",
                       "generator_sha256": generator_sha, "seed": SEED,
                       "eval_level": category.removeprefix("p0-math-"), "split": "train"},
    }


# ---------------------------------------------------------------- sampling

def sample_unique(space_desc: str, target: int, draw, rng: random.Random) -> list:
    seen = set()
    while len(seen) < target:
        seen.add(draw(rng))
    return sorted(seen)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data/math-proof-v2/v1"))
    ap.add_argument("--vocab", type=Path, default=Path("data/math-proof-v2/v1/vocab-v11.txt"))
    ap.add_argument("--exclude", type=Path,
                    default=Path("data/math-proof-v2/v1/exclude-p0-questions.json"))
    ap.add_argument("--checkpoint-sha", default="2597f6c05bd992eda86d20fac92cf1c44a3641e4d573fecf6d0cabbf7d14192e")
    ap.add_argument("--p0-train-sha", default="2a4c49ca651fee4fcdc05af8d9418fc1052d48fd1d63c330ea8b5473d3ba29a2")
    ap.add_argument("--p0-dev-sha", default="4017e89df4c9f3b5f9b993a2d7e44cd9f69740f3acb559000df624f01ad1be50")
    ap.add_argument("--mul-3x3", type=int, default=10000)
    ap.add_argument("--mul-4x1", type=int, default=20000)
    ap.add_argument("--fraction-add", type=int, default=70000)
    ap.add_argument("--fraction-sub", type=int, default=20000)
    ap.add_argument("--geometry", type=int, default=80000)
    ap.add_argument("--parallelogram", type=int, default=80000)
    ap.add_argument("--word-book", type=int, default=70000)
    ap.add_argument("--add-large", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()

    out = args.out
    if any(out.glob("*.jsonl")):
        raise FileExistsError(f"refusing to overwrite existing corpus in {out}")
    out.mkdir(parents=True, exist_ok=True)

    vocab = set(args.vocab.read_text(encoding="utf-8"))
    excluded = json.loads(args.exclude.read_text(encoding="utf-8"))
    exclude_by_family = {}
    for split in ("train", "dev"):
        for fam, questions in excluded[split].items():
            exclude_by_family.setdefault(fam, set()).update(questions)

    rng = random.Random(args.seed)
    generator_sha = sha_file(Path(__file__))

    family_specs = []

    # mul-3x2: every ordered pair, minus frozen train/dev questions.
    pairs = [(a, b) for a in range(100, 1000) for b in range(10, 100)]
    pairs = [(a, b) for a, b in pairs if q_mul(a, b) not in exclude_by_family.get("mul-3x2", set())]
    family_specs.append(("p0-math-mul-3x2", pairs, "mul-partial", False))

    # mul-2x2: every ordered pair.
    pairs = [(a, b) for a in range(10, 100) for b in range(10, 100)]
    family_specs.append(("p0-math-mul-2x2", pairs, "mul-partial", True))

    # mul-3x3: sampled.
    pairs = sample_unique("3x3", args.mul_3x3,
                          lambda r: (r.randint(100, 999), r.randint(100, 999)), rng)
    family_specs.append(("p0-math-mul-3x3", pairs, "mul-partial", True))

    # mul-kx1 auxiliaries.
    family_specs.append(("p0-math-mul-2x1", [(a, d) for a in range(10, 100) for d in range(2, 10)],
                         "digit-carry", True))
    family_specs.append(("p0-math-mul-3x1", [(a, d) for a in range(100, 1000) for d in range(2, 10)],
                         "digit-carry", True))
    pairs = sample_unique("4x1", args.mul_4x1,
                          lambda r: (r.randint(1000, 9999), r.randint(2, 9)), rng)
    family_specs.append(("p0-math-mul-4x1", pairs, "digit-carry", True))

    # add-large auxiliary for the 7-8 digit sums inside area/word proofs.
    def draw_add(r: random.Random):
        if r.random() < 0.5:
            return (r.randint(1_000_000, 9_999_999), r.randint(1_000_000, 9_999_999))
        return (r.randint(1_000_000, 9_999_999), r.randint(10_000, 999_999))

    pairs = sample_unique("add-large", args.add_large, draw_add, rng)
    family_specs.append(("p0-math-add-large", pairs, "column-add", True))

    # div-3d: every exactly divisible pair in the original range.
    pairs = [(a, d) for a in range(100, 10000) for d in range(2, 10) if a % d == 0]
    pairs = [(a, d) for a, d in pairs if q_div(a, d) not in exclude_by_family.get("div-3d", set())]
    family_specs.append(("p0-math-div-3d", pairs, "long-division", False))

    # fraction-large: add and subtract, same denominator, reduced answer.
    add_pairs = sample_unique(
        "fraction-add", args.fraction_add,
        lambda r: (r.randint(21, 99), r.randint(1, 296), r.randint(1, 296)), rng)
    add_pairs = [(d, n1, n2) for d, n1, n2 in add_pairs
                 if q_fraction(d, n1, n2, "+") not in exclude_by_family.get("fraction-large", set())]
    sub_pairs = sample_unique(
        "fraction-sub", args.fraction_sub,
        lambda r: (r.randint(21, 99), r.randint(2, 296), r.randint(1, 295)), rng)
    sub_pairs = [(d, n1, n2) for d, n1, n2 in sub_pairs if n1 > n2]
    family_specs.append(("p0-math-fraction-large", add_pairs, "fraction-add", False))
    family_specs.append(("p0-math-fraction-sub", sub_pairs, "fraction-sub", True))

    # geometry / parallelogram: 4-digit sides.
    pairs = sample_unique("geometry", args.geometry,
                          lambda r: (r.randint(1000, 9999), r.randint(1000, 9999)), rng)
    pairs = [(l, w) for l, w in pairs
             if q_geometry(l, w) not in exclude_by_family.get("geometry-large", set())]
    family_specs.append(("p0-math-geometry-large", pairs, "area-rectangle", False))

    pairs = sample_unique("parallelogram", args.parallelogram,
                          lambda r: (r.randint(1000, 9999), r.randint(1000, 9999)), rng)
    pairs = [(b, h) for b, h in pairs
             if q_parallelogram(b, h) not in exclude_by_family.get("parallelogram-large", set())]
    family_specs.append(("p0-math-parallelogram-large", pairs, "area-parallelogram", False))

    # word-book: price 10..999, count 2..99.
    pairs = sample_unique("word-book", args.word_book,
                          lambda r: (r.randint(10, 999), r.randint(2, 99)), rng)
    pairs = [(p, c) for p, c in pairs
             if q_word_book(p, c) not in exclude_by_family.get("word-book", set())]
    family_specs.append(("p0-math-word-book", pairs, "unit-price", False))

    proof_rows, direct_rows = [], []
    family_counts = {}
    oov = set()

    def emit(category, question, proof, answer, derivation, aux):
        nonlocal proof_rows, direct_rows
        idx = family_counts[category]["n"]
        family_counts[category]["n"] += 1
        p = make_row(category, question, proof, answer, derivation, idx, "proof", aux, generator_sha)
        d = make_row(category, question, proof, answer, derivation, idx, "direct", aux, generator_sha)
        for row in (p, d):
            if "\n" in row["messages"][0]["content"] or "\n" in row["messages"][1]["content"]:
                raise ValueError(f"newline in row {row['id']}")
            oov.update(set(row["messages"][0]["content"] + row["messages"][1]["content"]) - vocab)
        proof_rows.append(p)
        direct_rows.append(d)

    for category, pairs, derivation, aux in family_specs:
        family_counts[category] = {"n": 0}
        seen_questions = set()
        for pair in pairs:
            if category == "p0-math-mul-3x2":
                a, b = pair
                question, answer = q_mul(a, b), str(a * b)
                chain = chain_mul(a, b)
            elif category.startswith("p0-math-mul-") and derivation == "mul-partial":
                a, b = pair
                question, answer = q_mul(a, b), str(a * b)
                chain = chain_mul(a, b)
            elif derivation == "digit-carry":
                a, d = pair
                question, answer = q_mul(a, d), str(a * d)
                chain = chain_digit_mul(a, d)
            elif derivation == "column-add":
                a, b = pair
                question, answer = f"请计算{a}加{b}。", str(a + b)
                chain = chain_add(a, b)
            elif category == "p0-math-div-3d":
                a, d = pair
                question, answer = q_div(a, d), str(a // d)
                chain = chain_div(a, d)
            elif category == "p0-math-fraction-large":
                d, n1, n2 = pair
                question = q_fraction(d, n1, n2, "+")
                chain, answer = chain_fraction(d, n1, n2, "+")
            elif category == "p0-math-fraction-sub":
                d, n1, n2 = pair
                question = q_fraction(d, n1, n2, "-")
                chain, answer = chain_fraction(d, n1, n2, "-")
            elif category == "p0-math-geometry-large":
                l, w = pair
                question, answer = q_geometry(l, w), str(l * w)
                chain = "长方形面积等于长乘宽；" + chain_mul(l, w)
            elif category == "p0-math-parallelogram-large":
                b, h = pair
                question, answer = q_parallelogram(b, h), str(b * h)
                chain = "平行四边形面积等于底乘高；" + chain_mul(b, h)
            elif category == "p0-math-word-book":
                price, count = pair
                question, answer = q_word_book(price, count), str(price * count)
                chain = "总价等于单价乘数量；" + chain_mul(price, count)
            else:
                raise ValueError(f"unhandled family {category}")
            if question in seen_questions:
                raise ValueError(f"duplicate question in {category}: {question}")
            seen_questions.add(question)
            emit(category, question, f"推导：{chain}；答案：{answer}。", answer, derivation, aux)

    if oov:
        raise ValueError(f"out-of-vocabulary characters: {sorted(oov)}")

    proof_path, direct_path = out / "proof.train.jsonl", out / "direct.train.jsonl"
    with open(proof_path, "x", encoding="utf-8", newline="\n") as fh:
        for row in proof_rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    with open(direct_path, "x", encoding="utf-8", newline="\n") as fh:
        for row in direct_rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    proof_bytes = proof_path.read_bytes()
    direct_bytes = direct_path.read_bytes()
    manifest = {
        "schema": "math-proof-v2",
        "status": "frozen",
        "seed": args.seed,
        "checkpoint": {"path": "p0-pilot-run11.json", "sha256": args.checkpoint_sha},
        "vocab_sha256": sha_file(args.vocab),
        "exclude_questions_sha256": sha_file(args.exclude),
        "source_p0": {"math.train.jsonl": args.p0_train_sha, "math.dev.jsonl": args.p0_dev_sha},
        "generator_sha256": generator_sha,
        "families": {
            cat: {"rows": family_counts[cat]["n"],
                  "proof_rows": family_counts[cat]["n"],
                  "direct_rows": family_counts[cat]["n"]}
            for cat in family_counts
        },
        "totals": {"pairs": len(proof_rows), "proof_rows": len(proof_rows),
                   "direct_rows": len(direct_rows)},
        "files": {
            "proof.train.jsonl": {"rows": len(proof_rows), "sha256": sha_bytes(proof_bytes)},
            "direct.train.jsonl": {"rows": len(direct_rows), "sha256": sha_bytes(direct_bytes)},
        },
        "excluded_frozen_questions": {
            fam: len(questions) for fam, questions in exclude_by_family.items()
        },
        "notes": [
            "Six hard families use the frozen p0 question templates byte-for-byte.",
            "Aux families teach partial products, carries, long division and 7-8 digit sums.",
            "Every answer is recomputed from the question text; answer spans point at the 答案 marker.",
            "Frozen p0 train and dev questions are excluded from the new corpus.",
            "Proof and direct views ask the same questions: one proof exposure and one direct exposure.",
        ],
        "deployment": False,
        "training_ready": True,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(manifest["totals"], ensure_ascii=False))
    for cat, info in family_counts.items():
        print(f"{cat:36s} {info['n']}")


if __name__ == "__main__":
    main()
