#!/usr/bin/env python3
"""Pure copy diagnostic: can the model copy a random string at all?

Train lengths 4 and 6, probe 4/6/8/10 so the report separates "learned the
copy operation" from "memorized the training codes" and "generalizes length".
Codes are lowercase+digit strings in the 5,190-char vocabulary; probe codes are
disjoint from train codes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import string
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"
ALNUM = string.ascii_lowercase + string.digits
VOCAB_PATH = "out/delivery-v12-math-proof-20261207/vocabulary-5190.txt"
TEMPLATES = [
    "请原样抄写下面的编号：{c}。",
    "把下面的编号抄写一遍：{c}。",
    "抄写编号：{c}。",
    "编号是 {c}，请原样写出来。",
]


def load_vocab(path: str) -> set[str]:
    return set(Path(path).read_text(encoding="utf-8")) - {"\n"}


def code(rng: random.Random, n: int, pool: str) -> str:
    return "".join(rng.choice(pool) for _ in range(n))


def make_row(rng: random.Random, split: str, n: int, seen: set[str],
             forbidden: set[str], pool: str) -> dict:
    while True:
        c = code(rng, n, pool)
        if c not in seen and c not in forbidden:
            seen.add(c)
            break
    user = rng.choice(TEMPLATES).format(c=c)
    answer = f"答案：{c}。"
    return {
        "schema": SCHEMA,
        "id": "",
        "capability": "reading",
        "subject": "copy",
        "category": f"pure-copy-len{n}",
        "format": "direct",
        "messages": [{"role": "user", "content": user},
                     {"role": "assistant", "content": answer}],
        "answer_spans": [{"message_index": 1, "start": 0, "end": len(answer)}],
        "split": split,
        "source_document_id": "pure-copy-diagnostic-v1",
        "fact_id": "",
        "source_origin_class": "new",
        "quality_status": "programmatic-verified-pure-copy",
        "training_ready": False,
        "deployment": False,
        "metadata": {"family": f"len_{n}", "copied_values": [c]},
        "provenance": {"generator": "scripts/build_pure_copy.py"},
    }


def generate(split: str, counts: dict[int, int], rng: random.Random,
             vocab: set[str], forbidden: set[str], pool: str) -> list[dict]:
    rows, seen = [], set()
    idx = 0
    for n, count in counts.items():
        for _ in range(count):
            row = make_row(rng, split, n, seen, forbidden, pool)
            c = row["metadata"]["copied_values"][0]
            text = row["messages"][0]["content"] + row["messages"][1]["content"]
            missing = {ch for ch in text if ch not in vocab}
            assert not missing, ("oov", "".join(sorted(missing)))
            assert c in row["messages"][1]["content"]
            row["id"] = f"pure-copy-{split}-{idx:06d}"
            rows.append(row)
            idx += 1
    rng.shuffle(rows)
    return rows


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--train-rows", type=int, default=20000)
    ap.add_argument("--train-lengths", default="4,6")
    ap.add_argument("--probe-lengths", default="4,6,8,10")
    ap.add_argument("--probe-per-len", type=int, default=500)
    ap.add_argument("--seed", type=int, default=20261221)
    ap.add_argument("--charset", choices=["alnum", "cjk"], default="alnum")
    ap.add_argument("--vocab", default=VOCAB_PATH)
    args = ap.parse_args()

    vocab = load_vocab(args.vocab)
    pool = ALNUM if args.charset == "alnum" else "".join(sorted(c for c in vocab if "一" <= c <= "鿿"))
    rng = random.Random(args.seed)
    train_lens = [int(x) for x in args.train_lengths.split(",") if x]
    probe_lens = [int(x) for x in args.probe_lengths.split(",") if x]
    per_len = args.train_rows // len(train_lens)
    train_counts = {n: per_len for n in train_lens}
    train = generate("train", train_counts, rng, vocab, set(), pool)
    train_codes = {r["metadata"]["copied_values"][0] for r in train}
    probe_counts = {n: args.probe_per_len for n in probe_lens}
    probe = generate("probe", probe_counts, rng, vocab, train_codes, pool)

    out = Path(args.out)
    (out / "train").mkdir(parents=True, exist_ok=True)
    (out / "probe").mkdir(parents=True, exist_ok=True)
    train_path = out / "train" / "pure-copy.train.jsonl"
    probe_path = out / "probe" / "pure-copy.probe.jsonl"
    for path, rows in ((train_path, train), (probe_path, probe)):
        with path.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    manifest = {
        "schema": SCHEMA,
        "train": {"path": str(train_path), "rows": len(train),
                  "sha256": sha256_file(train_path), "lengths": train_counts},
        "probe": {"path": str(probe_path), "rows": len(probe),
                  "sha256": sha256_file(probe_path), "lengths": probe_counts},
        "code_overlap": 0,
        "seed": args.seed,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
