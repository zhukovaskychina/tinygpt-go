#!/usr/bin/env python3
"""Build the five-capability mixed corpus for the 7.1M elementary model.

Capabilities and quotas (train rows):
  【解题】 math       600,000  (30k from each of 20 brute-force families)
  【推理】 reasoning  120,000  (bAbI-zh v2-large + reasoning-v4)
  【对话】 chat       200,000  (persona + BELLE, identity replay included)
  【作文】 essay       50,000  (BNU G01-G05, <=800 chars)
  【工具】 tools      300,000  (function-calling trajectories)

Every row is checked against the 4,161-char unified vocabulary and a 900-char
length cap. Task tags go on the first user message only. Dev rows come from the
sources' own dev files where they exist (math, reasoning, tools) and from a
hash split for chat/essay.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_FILE = ROOT / "data/vocab/unified-v1/vocabulary.txt"
OUT = ROOT / "data/mixed-7m/v1"
PREFIX = {"math": "【解题】", "reasoning": "【推理】", "chat": "【对话】",
          "essay": "【作文】", "tools": "【工具】", "cot": "【推导】"}
QUOTA = {"math": 600_000, "reasoning": 120_000, "chat": 200_000, "essay": 50_000,
         "tools": 300_000, "cot": 120_000}
DEV_QUOTA = {"math": 30_000, "reasoning": 6_000, "chat": 10_000, "essay": 2_500,
             "tools": 15_000, "cot": 5_000}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qhash(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def text_of(row: dict) -> str:
    return "".join(m.get("content", "") for m in row.get("messages", []))


def prefix_row(row: dict, tag: str) -> dict:
    messages = [dict(m) for m in row["messages"]]
    for message in messages:
        if message.get("role") == "user":
            if not message["content"].startswith(tag):
                message["content"] = tag + message["content"]
            break
    out = dict(row)
    out["messages"] = messages
    return out


def valid(row: dict, vocab: set[str], max_chars: int = 900) -> bool:
    text = text_of(row)
    if not text or len(text) > max_chars:
        return False
    return all(c in vocab for c in text)


def essay_rows(vocab: set[str], max_chars: int) -> tuple[list[dict], int]:
    rows, dropped = [], 0
    for line in (ROOT / "data/essays/bnu.jsonl").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        content, title = (r.get("content") or "").strip(), (r.get("title") or "").strip()
        if not content or len(content) > max_chars:
            dropped += 1
            continue
        row = {"id": f"essay-{sha(line.encode())[:16]}", "capability": "essay",
               "messages": [{"role": "user", "content": f"请以《{title}》为题写一篇作文。"},
                            {"role": "assistant", "content": content}]}
        if not valid(row, vocab, max_chars):
            dropped += 1
            continue
        row["capability"] = "essay"
        rows.append(row)
    return rows, dropped


def load_pool(name: str, vocab: set[str], max_chars: int) -> tuple[list[dict], list[dict], int]:
    """Return (train_candidates, dev_candidates, dropped)."""
    train: list[dict] = []
    dev: list[dict] = []
    dropped = 0
    if name == "math":
        families = sorted(p for p in glob.glob(str(ROOT / "data/brute-force/v1/*/train.direct.jsonl"))
                          if Path(p).parent.name != "tools")
        per_family = QUOTA["math"] // len(families)
        for path in families:
            rows = read_jsonl(Path(path))
            rng = random.Random(qhash(path) ^ 20261201)
            rng.shuffle(rows)
            kept = 0
            for row in rows:
                row = dict(row); row["capability"] = "math"
                if not valid(row, vocab, max_chars):
                    dropped += 1
                    continue
                train.append(row); kept += 1
                if kept >= per_family:
                    break
        for path in sorted(p for p in glob.glob(str(ROOT / "data/brute-force/v1/*/dev.direct.jsonl"))
                           if Path(p).parent.name != "tools"):
            rows = read_jsonl(Path(path))
            rng = random.Random(qhash(path) ^ 20261202)
            rng.shuffle(rows)
            for row in rows[: max(1, DEV_QUOTA["math"] // 20)]:
                row = dict(row); row["capability"] = "math"
                if valid(row, vocab, max_chars):
                    dev.append(row)
    elif name == "reasoning":
        for pair in (("data/babi-zh-stage12/v2-large/curriculum/*.train.direct.jsonl",
                      "data/babi-zh-stage12/v2-large/curriculum/*.dev.direct.jsonl"),
                     ("data/reasoning-v4/train.jsonl", "data/reasoning-v4/dev.jsonl"),
                     ("data/transitive-7m/v1/train.jsonl", "data/transitive-7m/v1/dev.jsonl")):
            for path in sorted(glob.glob(str(ROOT / pair[0]))):
                for row in read_jsonl(Path(path)):
                    row = dict(row); row["capability"] = "reasoning"
                    if valid(row, vocab, max_chars):
                        train.append(row)
            for path in sorted(glob.glob(str(ROOT / pair[1]))):
                for row in read_jsonl(Path(path)):
                    row = dict(row); row["capability"] = "reasoning"
                    if valid(row, vocab, max_chars):
                        dev.append(row)
    elif name == "chat":
        paths = sorted(glob.glob(str(ROOT / "data/persona/*.jsonl")))
        paths += sorted(glob.glob(str(ROOT / "data/belle-dialogue/**/*.jsonl"), recursive=True))
        paths += [str(ROOT / "data/multiturn-7m/v1/train.jsonl"),
                  str(ROOT / "data/multiturn-long-7m/v1/train.jsonl")]
        for path in paths:
            for row in read_jsonl(Path(path)):
                row = dict(row); row["capability"] = "chat"
                if valid(row, vocab, max_chars):
                    train.append(row)
    elif name == "essay":
        rows, dropped = essay_rows(vocab, max_chars)
        train = rows
    elif name == "cot":
        for split, target in (("train", train), ("dev", dev)):
            for row in read_jsonl(ROOT / f"data/cot-7m/v1/{split}.jsonl"):
                row = dict(row); row["capability"] = "cot"
                if valid(row, vocab, max_chars):
                    target.append(row)
    elif name == "tools":
        for split, target in (("train", train), ("dev", dev)):
            sources = [ROOT / f"data/brute-force/v1/tools/{split}.direct.jsonl",
                       ROOT / f"data/toolchain-7m/v1/{split}.jsonl",
                       ROOT / f"data/toolchain3-7m/v1/{split}.jsonl",
                       ROOT / f"data/toolchain-cond-7m/v1/{split}.jsonl"]
            for source in sources:
                for row in read_jsonl(source):
                    row = dict(row); row["capability"] = "tools"
                    if valid(row, vocab, max_chars):
                        target.append(row)
    return train, dev, dropped


def take(rows: list[dict], quota: int, rng: random.Random) -> list[dict]:
    if not rows:
        return []
    rng.shuffle(rows)
    if len(rows) >= quota:
        return rows[:quota]
    out = list(rows)
    while len(out) < quota:
        out.extend(rows[: min(len(rows), quota - len(out))])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261201)
    args = ap.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving existing mixed corpus: {OUT}")
    vocab = set(VOCAB_FILE.read_text(encoding="utf-8"))
    rng = random.Random(args.seed)
    OUT.mkdir(parents=True)

    report: dict[str, dict] = {}
    train_handles = (OUT / "train.jsonl").open("w", encoding="utf-8")
    dev_handles = (OUT / "dev.jsonl").open("w", encoding="utf-8")
    gen_handles = (OUT / "gen.jsonl").open("w", encoding="utf-8")
    for name in ("math", "reasoning", "chat", "essay", "tools", "cot"):
        train_pool, dev_pool, dropped = load_pool(name, vocab, 900)
        tag = PREFIX[name]
        gen_rows = []
        if name in ("chat", "essay"):
            # Three-way hash split: 5% generalization, 5% dev, 90% train.
            train_rows, dev_rows = [], []
            for row in train_pool:
                bucket = qhash(text_of(row)) % 20
                if bucket == 0:
                    gen_rows.append(row)
                elif bucket == 1:
                    dev_rows.append(row)
                else:
                    train_rows.append(row)
        else:
            train_rows, dev_rows = train_pool, dev_pool
        train_rows = take(train_rows, QUOTA[name], rng)
        random.Random(qhash(name) ^ 77).shuffle(dev_rows)
        dev_rows = dev_rows[: DEV_QUOTA[name]]
        for row in train_rows:
            train_handles.write(json.dumps(prefix_row(row, tag), ensure_ascii=False, separators=(",", ":")) + "\n")
        for row in dev_rows:
            dev_handles.write(json.dumps(prefix_row(row, tag), ensure_ascii=False, separators=(",", ":")) + "\n")
        for row in gen_rows:
            gen_handles.write(json.dumps(prefix_row(row, tag), ensure_ascii=False, separators=(",", ":")) + "\n")
        report[name] = {"prefix": tag, "train": len(train_rows), "dev": len(dev_rows), "gen": len(gen_rows),
                        "pool_train": len(train_pool), "pool_dev": len(dev_pool), "dropped": dropped}
    train_handles.close(); dev_handles.close(); gen_handles.close()

    files = {p.name: {"rows": sum(1 for _ in p.open(encoding="utf-8")), "sha256": sha(p.read_bytes())}
             for p in (OUT / "train.jsonl", OUT / "dev.jsonl", OUT / "gen.jsonl")}
    manifest = {
        "schema": "mixed-7m-v1", "status": "frozen-before-training", "seed": args.seed,
        "vocab_file": "data/vocab/unified-v1/vocabulary.txt",
        "vocab_chars": len(vocab), "capabilities": report, "files": files,
        "filters": "all chars must be in the unified vocabulary; total message chars <= 900",
        "task_prefix": "the tag is prepended to the first user message only",
        "notes": [
            "BELLE rows are only vocabulary/length filtered; child-tone curation is still pending",
            "math uses 30k rows from each of the 20 brute-force families",
            "essays are capped at 800 chars to fit context 1024 with the persona prefix",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"capabilities": report, "files": files}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
