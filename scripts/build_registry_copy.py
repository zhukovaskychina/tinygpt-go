#!/usr/bin/env python3
"""Registry copy probe: one tool, no distractors, no intent selection.

The question names exactly one action and the registry holds exactly one tool,
so the only way to answer is to copy the tool name and the argument values from
the prompt into ``调用：{...}``. This isolates "copy inside a JSON call" from
"choose among tools"; the full copy-v1 failure mixed both.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_copy_v1 as b  # noqa: E402


def build_row(rng: random.Random, pools: b.Pools, tag: str) -> dict:
    target = rng.choice(b.INTENTS)
    name = pools.tool()
    tools = [{"name": name, "description": target["desc"],
              "inputSchema": b.schema_for(target)}]
    vals = b.values_for(target, pools)
    user = "工具列表：" + b.compact({"tools": tools}) + "；问题：" + \
        target["q"].format(**{k: str(v) for k, v in vals.items()})
    answer = "调用：" + b.compact({"name": name, "arguments": vals})
    row = b.course_row(tag, "select", user, answer)
    row["id"] = ""
    row["metadata"]["copied_name"] = name
    row["metadata"]["copied_values"] = [str(v) for v in vals.values()]
    return row


def verify(row: dict, vocab: set[str]) -> None:
    user = row["messages"][0]["content"]
    answer = row["messages"][-1]["content"]
    assert "\n" not in user and "\n" not in answer
    missing = {c for c in user + answer if c not in vocab}
    assert not missing, ("oov", "".join(sorted(missing)))
    call = json.loads(answer[len("调用："):])
    assert call["name"] == row["metadata"]["copied_name"]
    registry = json.loads(user[len("工具列表："):user.index("；问题：")])
    assert call["name"] in {t["name"] for t in registry["tools"]}
    assert len(registry["tools"]) == 1
    for val in row["metadata"]["copied_values"]:
        assert str(val) in user and str(val) in answer


def generate(split: str, count: int, rng: random.Random, pools: b.Pools,
             vocab: set[str]) -> list[dict]:
    rows, seen = [], set()
    while len(rows) < count:
        row = build_row(rng, pools, split)
        verify(row, vocab)
        key = row["messages"][0]["content"] + row["messages"][1]["content"]
        if key in seen:
            continue
        seen.add(key)
        row["id"] = f"registry-copy-{split}-{len(rows):06d}"
        rows.append(row)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--train", type=int, default=20000)
    ap.add_argument("--probe", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261222)
    ap.add_argument("--vocab", default=b.VOCAB_PATH)
    args = ap.parse_args()

    vocab = b.load_vocab(args.vocab)
    train_rng = random.Random(args.seed)
    probe_rng = random.Random(args.seed + 1)
    train_pools = b.Pools(vocab, train_rng)
    train = generate("train", args.train, train_rng, train_pools, vocab)
    probe_pools = b.Pools(vocab, probe_rng, forbidden=train_pools.tool_names | train_pools.people)
    probe = generate("probe", args.probe, probe_rng, probe_pools, vocab)

    out = Path(args.out)
    (out / "train").mkdir(parents=True, exist_ok=True)
    (out / "probe").mkdir(parents=True, exist_ok=True)
    train_path = out / "train" / "registry-copy.train.jsonl"
    probe_path = out / "probe" / "registry-copy.probe.jsonl"
    for path, rows in ((train_path, train), (probe_path, probe)):
        with path.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    manifest = {
        "train": {"path": str(train_path), "rows": len(train),
                  "sha256": b.sha256_file(train_path)},
        "probe": {"path": str(probe_path), "rows": len(probe),
                  "sha256": b.sha256_file(probe_path)},
        "name_pool_overlap": len(train_pools.tool_names & probe_pools.tool_names),
        "seed": args.seed,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
