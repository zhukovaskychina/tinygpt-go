#!/usr/bin/env python3
"""Build a replay-balanced corpus sized for a ~2h single-GPU run.

Fixes from docs/logs/2026-12-02-corpus-coverage-review.md:
  - source whitelist; only train splits, BELLE v2 selected/train only
  - global exact dedup after stripping capability tags
  - no quota duplication: every source is capped at its unique rows
  - CMRC / commonsense / china-basic enter the main corpus
  - official-shape keeps its 96% 2-hop + 4% 3-hop mix
  - manifest records source ledger, unique counts, and eval overlap

Output: data/twohour-balanced-v1/train.jsonl + manifest.json
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/twohour-balanced-v1"
VOCAB = set((ROOT / "data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))
SEED = 20261216
MAX_CHARS = 900
TAGS = ("【解题】", "【推理】", "【对话】", "【作文】", "【工具】", "【推导】", "【阅读】", "【常识】")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def strip_tag(text: str) -> str:
    for tag in TAGS:
        if text.startswith(tag):
            return text[len(tag):]
    return text


def key_of(row: dict) -> str:
    parts = [m.get("role", "") + "\0" + strip_tag(m.get("content", "")).strip()
             for m in row.get("messages", [])]
    return sha("\0\0".join(parts).encode())


def text_of(row: dict) -> str:
    return "".join(m.get("content", "") for m in row.get("messages", []))


def valid(row: dict) -> bool:
    text = text_of(row)
    return bool(text) and len(text) <= MAX_CHARS and all(c in VOCAB for c in text)


def add_tag(row: dict, tag: str) -> dict:
    out = dict(row)
    out["messages"] = [dict(m) for m in row["messages"]]
    if not tag:
        return out
    for message in out["messages"]:
        if message.get("role") == "user":
            if not any(message["content"].startswith(t) for t in TAGS):
                message["content"] = tag + message["content"]
            break
    return out


_BNU_EVAL = None


def bnu_eval_set() -> set[str]:
    global _BNU_EVAL
    if _BNU_EVAL is None:
        path = ROOT / "data/essays/bnu_eval.txt"
        bodies = set()
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            if "正文：" in line:
                line = line.split("正文：", 1)[1].strip()
            bodies.add(line)
        _BNU_EVAL = bodies
    return _BNU_EVAL


def convert(row: dict, name: str) -> dict | None:
    if name == "essay":
        title = (row.get("title") or "").strip()
        content = (row.get("content") or "").strip()
        if not title or not content or content in bnu_eval_set():
            return None
        return {"id": "essay-" + sha(json.dumps(row, ensure_ascii=False).encode())[:16],
                "messages": [{"role": "user", "content": f"请以《{title}》为题写一篇作文。"},
                             {"role": "assistant", "content": content}]}
    if name == "china-basic":
        question = (row.get("question") or "").strip()
        answer = (row.get("answer") or "").strip()
        if not question or not answer:
            return None
        return {"id": row.get("id", ""), "messages": [{"role": "user", "content": question},
                                                      {"role": "assistant", "content": answer}]}
    if "messages" not in row:
        return None
    return row


SPECS = [
    # name, capability, tag, quota, split, paths
    ("official", "reasoning", "【推理】", 450_000, "train",
     ["data/official-shape-big/v1/train.jsonl"]),
    ("babi", "reasoning", "【推理】", 40_000, "train",
     ["data/babi-zh-stage12/v2-large/curriculum/*.train.direct.jsonl"]),
    ("reasoning-v4", "reasoning", "【推理】", 30_000, "train",
     ["data/reasoning-v4/train.jsonl",
      "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"]),
    ("transitive", "reasoning", "【推理】", 30_000, "train",
     ["data/transitive-7m/v1/train.jsonl"]),
    ("math", "math", "【解题】", 150_000, "train",
     ["data/brute-force/v1/*/train.direct.jsonl"]),
    ("tools-brute", "tools", "【工具】", 60_000, "train",
     ["data/brute-force/v1/tools/train.direct.jsonl"]),
    ("tools-chain", "tools", "【工具】", 30_000, "train",
     ["data/toolchain-7m/v1/train.jsonl"]),
    ("tools-chain3", "tools", "【工具】", 20_000, "train",
     ["data/toolchain3-7m/v1/train.jsonl"]),
    ("tools-cond", "tools", "【工具】", 10_000, "train",
     ["data/toolchain-cond-7m/v1/train.jsonl"]),
    ("persona", "chat", "【对话】", 10_000, "train",
     ["data/persona/train-v3.jsonl", "data/persona/core-replay.jsonl",
      "data/persona/math-replay.jsonl"]),
    ("multiturn", "chat", "【对话】", 60_000, "train",
     ["data/multiturn-7m/v1/train.jsonl"]),
    ("multiturn-long", "chat", "【对话】", 25_000, "train",
     ["data/multiturn-long-7m/v1/train.jsonl"]),
    ("belle", "chat", "【对话】", 5_000, "train",
     ["data/belle-dialogue/v2/selected/train.jsonl"]),
    ("cot", "cot", "【推导】", 60_000, "train",
     ["data/cot-7m/v1/train.jsonl"]),
    ("essay", "essay", "【作文】", None, "train",
     ["data/essays/bnu.jsonl"]),
    ("cmrc", "reading", "", None, "train",
     ["data/cmrc-filtered/v1/train.jsonl"]),
    ("commonsense", "commonsense", "", None, "train",
     ["data/commonsense/v1/train.jsonl"]),
    ("china-basic", "commonsense", "", None, "train",
     ["data/china-basic-qa-30/basic_knowledge_30.jsonl"]),
]

EVAL_FILES = [
    "data/generalization-7m/v1/*.generalization.jsonl",
    "data/official-twohop-cases-sample.jsonl",
    "data/reasoning-diagnostics/open-degree-rewire-v1/cases.jsonl",
    "data/official-shape-big/v1/probe-seen.jsonl",
    "data/official-shape-big/v1/probe-holdout.jsonl",
    "data/direction-dag-big/v1/probe-seen.jsonl",
    "data/direction-dag-big/v1/probe-holdout.jsonl",
]


def expand(patterns: list[str]) -> list[Path]:
    paths: list[Path] = []
    for pattern in patterns:
        matches = sorted(glob.glob(str(ROOT / pattern)))
        paths.extend(Path(p) for p in matches)
    return paths


def load_spec(spec) -> tuple[list[tuple[dict, str]], dict]:
    name, capability, tag, quota, split, patterns = spec
    paths = expand(patterns)
    if name == "math":
        # The brute-force glob also matches the tools family; keep it out of math.
        paths = [p for p in paths if p.parent.name != "tools"]
    if name == "babi":
        # size-step1/2 is the X球 shortcut course; do not reintroduce it.
        paths = [p for p in paths if "size-step1" not in p.name and "size-step2" not in p.name]
    if not paths:
        raise SystemExit(f"no files for {name}: {patterns}")
    kept: list[tuple[dict, str]] = []
    seen: set[str] = set()
    rows_read = rows_valid = unique_seen = 0
    rng = random.Random(SEED ^ int(sha(name.encode())[:8], 16))
    source_sha = []
    for path in paths:
        raw_bytes = path.read_bytes()
        source_sha.append({"path": str(path.relative_to(ROOT)), "sha256": sha(raw_bytes),
                           "bytes": len(raw_bytes)})
        for line in raw_bytes.decode("utf-8-sig").splitlines():
            if not line.strip():
                continue
            rows_read += 1
            row = convert(json.loads(line), name)
            if row is None or not valid(row):
                continue
            rows_valid += 1
            digest = key_of(row)
            if digest in seen:
                continue
            seen.add(digest)
            unique_seen += 1
            row = add_tag(row, tag)
            row["capability"] = capability
            if quota is None:
                kept.append((row, digest))
            elif len(kept) < quota:
                kept.append((row, digest))
            else:
                j = rng.randrange(unique_seen)
                if j < quota:
                    kept[j] = (row, digest)
    stats = {"capability": capability, "split": split, "quota": quota,
             "rows_read": rows_read, "rows_valid": rows_valid,
             "unique_valid": len(seen), "kept": len(kept),
             "files": source_sha}
    return kept, stats


def load_eval_keys() -> tuple[set[str], dict[str, int]]:
    keys: set[str] = set()
    counts: dict[str, int] = {}
    for pattern in EVAL_FILES:
        for path in expand([pattern]):
            n = 0
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                if "messages" in row:
                    keys.add(key_of(row))
                    n += 1
            counts[str(path.relative_to(ROOT))] = n
    return keys, counts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    out = Path(ap.parse_args().out)
    if out.exists():
        raise SystemExit(f"exists: {out}")
    eval_keys, eval_counts = load_eval_keys()
    source_stats = {}
    all_rows: list[tuple[dict, str]] = []
    seen_global: set[str] = set()
    global_dups = 0
    for spec in SPECS:
        kept, stats = load_spec(spec)
        source_stats[spec[0]] = stats
        for row, digest in kept:
            if digest in seen_global:
                global_dups += 1
                continue
            seen_global.add(digest)
            all_rows.append((row, digest))
    eval_overlap = sum(1 for _, digest in all_rows if digest in eval_keys)
    all_rows = [(row, digest) for row, digest in all_rows if digest not in eval_keys]
    all_rows.sort(key=lambda item: item[1])

    capability = Counter(row["capability"] for row, _ in all_rows)
    official_rows = source_stats["official"]["kept"]
    weak_rows = capability.get("reading", 0) + capability.get("commonsense", 0)
    replay_rows = len(all_rows) - official_rows - weak_rows
    new_rows = official_rows

    out.mkdir(parents=True)
    h = hashlib.sha256()
    with (out / "train.jsonl").open("wb") as fh:
        for row, _ in all_rows:
            raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw)
            h.update(raw)

    train_keys = set()
    with (out / "train.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                train_keys.add(key_of(json.loads(line)))
    if len(train_keys) != len(all_rows):
        raise SystemExit(f"duplicate keys after write: {len(all_rows) - len(train_keys)}")
    leak = train_keys & eval_keys
    if leak:
        raise SystemExit(f"eval overlap after write: {len(leak)}")

    manifest = {
        "schema": "twohour-balanced-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "design": {
            "purpose": "~2h single-GPU replay-balanced run; not a blind benchmark",
            "replay": "all six capabilities come from train pools only",
            "official_reasoning": "official-shape-big v2 train; 96% 2-hop / 4% 3-hop retained",
            "dedup": "global exact dedup on (role, content) after stripping capability tags",
            "no_quota_duplication": "each source is capped at its unique valid rows",
            "belle": "v2 selected/train.jsonl only; dev/source-holdout excluded",
            "essay": "BNU content deduplicated; no 8x row duplication",
            "weak": "CMRC filtered + commonsense + china-basic included once",
            "tags": "six capability rows keep their tags; CMRC/commonsense/china-basic stay untagged",
        },
        "rows": len(all_rows),
        "composition": dict(sorted(capability.items())),
        "replay_rows": replay_rows,
        "new_reasoning_rows": new_rows,
        "weak_rows": weak_rows,
        "replay_ratio": round(replay_rows / len(all_rows), 4) if all_rows else 0,
        "sources": source_stats,
        "dedup": {"global_duplicates_removed": global_dups,
                  "eval_overlap_removed": eval_overlap},
        "overlap_with_eval": {name: 0 for name in eval_counts},
        "eval_reference_rows": eval_counts,
        "file_hashes": {"train.jsonl": h.hexdigest()},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in
                      ("rows", "composition", "replay_rows", "new_reasoning_rows",
                       "weak_rows", "replay_ratio", "dedup", "file_hashes")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
