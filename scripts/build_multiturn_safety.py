#!/usr/bin/env python3
"""Build a safety arm with a configurable six-ability vs reasoning replay share.

Example: --six-share 0 gives 30% multiturn + 70% reasoning-only replay.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
from pathlib import Path

PREFIXES = (("【解题】", "math"), ("【推理】", "reasoning"), ("【对话】", "chat"),
            ("【作文】", "essay"), ("【工具】", "tools"), ("【推导】", "cot"))
CAPS = tuple(name for _, name in PREFIXES)


def iter_rows(path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


class Reservoir:
    def __init__(self, k, seed):
        self.k = k
        self.items = []
        self.n = 0
        self.rng = random.Random(seed)

    def add(self, item):
        self.n += 1
        if len(self.items) < self.k:
            self.items.append(item)
        else:
            j = self.rng.randrange(self.n)
            if j < self.k:
                self.items[j] = item


class PairWriter:
    def __init__(self, path):
        self.fh = path.open("w", encoding="utf-8")
        self.last = None
        self.last_group = None
        self.n = 0
        self.counter = 0

    def add(self, row):
        g = row.get("group") or row.get("pair_id")
        if self.last is None:
            self.last, self.last_group = row, g
            return
        group = g if (g is not None and g == self.last_group) else f"safety-{self.counter:08d}"
        if group.startswith("safety-"):
            self.counter += 1
        for item in (self.last, row):
            item = dict(item)
            item["group"] = group
            self.fh.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
            self.n += 1
        self.last = None
        self.last_group = None

    def close(self):
        if self.last is not None:
            item = dict(self.last)
            item["group"] = f"safety-{self.counter:08d}"
            self.fh.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
            self.n += 1
        self.fh.close()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--multiturn", required=True)
    ap.add_argument("--mixed", required=True)
    ap.add_argument("--twophop", required=True)
    ap.add_argument("--threedag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mt-rows", type=int, default=50000)
    ap.add_argument("--six-share", type=float, default=0.0)
    ap.add_argument("--ratio", type=float, default=0.7)
    ap.add_argument("--seed", type=int, default=20261203)
    args = ap.parse_args()

    replay = int(round(args.mt_rows * args.ratio / (1 - args.ratio)))
    replay += replay % 4
    six_total = int(round(replay * args.six_share))
    reason_total = replay - six_total
    hop_target = reason_total // 2
    dag_target = reason_total - hop_target
    mixed_target = six_total // 6 if six_total else 0
    dag_per_class = dag_target // 3 if dag_target else 0
    print(f"mt={args.mt_rows} replay={replay} six={six_total} hop={hop_target} "
          f"dag={dag_target}", flush=True)

    out = Path(args.out)
    writer = PairWriter(out)
    taken = 0
    for row in iter_rows(args.multiturn):
        if int(row["turns"]) != 4:
            continue
        if taken >= args.mt_rows:
            break
        writer.add({"messages": row["messages"], "source": "mt", "category": row["category"],
                    "pair_id": row.get("pair_id"), "group": row.get("group")})
        taken += 1
    counts = collections.Counter({"mt": taken})

    if six_total:
        res = {cap: Reservoir(mixed_target, f"{args.seed}:mixed:{cap}") for cap in CAPS}
        for row in iter_rows(args.mixed):
            text = row.get("messages", [{}])[0].get("content", "")
            cap = next((name for prefix, name in PREFIXES if text.startswith(prefix)), None)
            if cap:
                res[cap].add({"messages": row["messages"], "source": f"replay-{cap}"})
        for cap in CAPS:
            for item in res[cap].items:
                writer.add(item)
                counts[item["source"]] += 1
    hop = Reservoir(hop_target, f"{args.seed}:hop")
    for row in iter_rows(args.twophop):
        hop.add({"messages": row["messages"], "source": "replay-hop2"})
    for item in hop.items:
        writer.add(item)
        counts[item["source"]] += 1
    dag = {label: Reservoir(dag_per_class, f"{args.seed}:dag:{label}")
           for label in ("是", "否", "无法确定")}
    for row in iter_rows(args.threedag):
        label = row.get("answer")
        if label in dag:
            dag[label].add({"messages": row["messages"], "source": "replay-dag3"})
    for label in ("是", "否", "无法确定"):
        for item in dag[label].items:
            writer.add(item)
            counts[item["source"]] += 1
    writer.close()
    manifest = {"out": str(out), "rows": writer.n, "sources": dict(counts),
                "mt_rows": args.mt_rows, "six_share": args.six_share,
                "replay_ratio": args.ratio, "seed": args.seed,
                "sha256": sha256(out), "deployment": False}
    (out.with_suffix(".manifest.json")).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
