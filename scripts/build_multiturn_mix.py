#!/usr/bin/env python3
"""Mix multiturn segments with old single-turn replay at an exact sample ratio.

Sources:
  multiturn  : data/multiturn-4to8/v1/train.jsonl (60%)
  six-ability: mixed-7m train.jsonl, classified by 【解题】/【推理】/【对话】/【作文】/【工具】/【推导】 (20%)
  reasoning  : official 2-hop DAG and 3-class direction DAG (20%)

The three length tiers (4 / 5-6 / 7-8 turns) each get a disjoint replay
partition.  Groups contain exactly two rows so group-aware sampling keeps the
60/40 row share.  The safety arm uses 30% multiturn / 70% replay.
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


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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
    """Write rows in groups of exactly two, preserving intact pair ids."""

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
        if g is not None and g == self.last_group:
            group = g
        else:
            group = f"mix-{self.counter:08d}"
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
            item["group"] = f"mix-{self.counter:08d}"
            self.fh.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
            self.n += 1
        self.fh.close()


def tier_of(turns):
    if turns == 4:
        return "A"
    if turns <= 6:
        return "B"
    return "C"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--multiturn", required=True)
    ap.add_argument("--mixed", required=True)
    ap.add_argument("--twophop", required=True)
    ap.add_argument("--threedag", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--ratio", type=float, default=0.4)
    ap.add_argument("--seed", type=int, default=20261202)
    ap.add_argument("--safety-multiturn", type=int, default=100000)
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    # pass 1: count multiturn tiers
    counts = collections.Counter()
    chars = collections.Counter()
    for row in iter_rows(args.multiturn):
        t = tier_of(int(row["turns"]))
        counts[t] += 1
        chars[t] += sum(len(m["content"]) for m in row["messages"])
    print("multiturn tiers", dict(counts), flush=True)
    replay_target = {t: int(round(counts[t] * args.ratio / (1 - args.ratio))) for t in counts}
    for t in replay_target:
        if replay_target[t] % 4:
            replay_target[t] += 4 - replay_target[t] % 4
    print("replay targets", replay_target, flush=True)

    # pass 2: stratified reservoirs, disjoint per tier
    mixed_res = {(cap, t): Reservoir(replay_target[t] // 12, f"{args.seed}:mixed:{cap}:{t}")
                 for cap in CAPS for t in ("A", "B", "C")}
    hop_res = {t: Reservoir(replay_target[t] // 4, f"{args.seed}:hop:{t}") for t in ("A", "B", "C")}
    dag_res = {(label, t): Reservoir(replay_target[t] // 12, f"{args.seed}:dag:{label}:{t}")
               for label in ("是", "否", "无法确定") for t in ("A", "B", "C")}
    seen_caps = collections.Counter()
    for row in iter_rows(args.mixed):
        text = row.get("messages", [{}])[0].get("content", "")
        cap = next((name for prefix, name in PREFIXES if text.startswith(prefix)), None)
        if cap is None:
            # older rows may carry the prefix only in `question`
            q = row.get("question", "")
            cap = next((name for prefix, name in PREFIXES if q.startswith(prefix)), None)
        if cap is None:
            continue
        seen_caps[cap] += 1
        for t in ("A", "B", "C"):
            mixed_res[(cap, t)].add({"messages": row["messages"], "source": f"replay-{cap}"})
    print("mixed abilities seen", dict(seen_caps), flush=True)

    for row in iter_rows(args.twophop):
        for t in ("A", "B", "C"):
            hop_res[t].add({"messages": row["messages"], "source": "replay-hop2"})
    for row in iter_rows(args.threedag):
        label = row.get("answer")
        if label not in ("是", "否", "无法确定"):
            continue
        for t in ("A", "B", "C"):
            dag_res[(label, t)].add({"messages": row["messages"], "source": "replay-dag3"})

    # pass 3: write tiers, multiturn first then replay
    writers = {t: PairWriter(out / f"tier-{t}.jsonl") for t in ("A", "B", "C")}
    source_rows = {t: collections.Counter() for t in writers}
    for row in iter_rows(args.multiturn):
        t = tier_of(int(row["turns"]))
        item = {"messages": row["messages"], "source": "mt", "category": row["category"],
                "pair_id": row.get("pair_id"), "group": row.get("group")}
        writers[t].add(item)
        source_rows[t]["mt"] += 1
    for t, writer in writers.items():
        for cap in CAPS:
            for item in mixed_res[(cap, t)].items:
                writer.add(item)
                source_rows[t][item["source"]] += 1
        for item in hop_res[t].items:
            writer.add(item)
            source_rows[t][item["source"]] += 1
        for label in ("是", "否", "无法确定"):
            for item in dag_res[(label, t)].items:
                writer.add(item)
                source_rows[t][item["source"]] += 1
        writer.close()
        print(t, "rows", writer.n, dict(source_rows[t]), flush=True)

    # safety arm: 30% multiturn / 70% replay, disjoint replay partition
    safety_mt = args.safety_multiturn
    safety_replay = int(round(safety_mt * 0.7 / 0.3))
    safety_replay += safety_replay % 4
    safety = PairWriter(out / "safety.jsonl")
    taken = 0
    for row in iter_rows(args.multiturn):
        if int(row["turns"]) != 4:
            continue
        if taken >= safety_mt:
            break
        safety.add({"messages": row["messages"], "source": "mt", "category": row["category"],
                    "pair_id": row.get("pair_id"), "group": row.get("group")})
        taken += 1
    sres = {
        "mixed": [Reservoir(safety_replay // 2 // 6, f"{args.seed}:safety:mixed:{c}") for c in CAPS],
        "hop": Reservoir(safety_replay // 4, f"{args.seed}:safety:hop"),
        "dag": [Reservoir(safety_replay // 4 // 3, f"{args.seed}:safety:dag:{i}") for i in range(3)],
    }
    for row in iter_rows(args.mixed):
        text = row.get("messages", [{}])[0].get("content", "")
        cap = next((name for prefix, name in PREFIXES if text.startswith(prefix)), None)
        if cap is None:
            continue
        sres["mixed"][CAPS.index(cap)].add({"messages": row["messages"], "source": f"replay-{cap}"})
    for row in iter_rows(args.twophop):
        sres["hop"].add({"messages": row["messages"], "source": "replay-hop2"})
    for row in iter_rows(args.threedag):
        label = row.get("answer")
        if label in ("是", "否", "无法确定"):
            sres["dag"][("是", "否", "无法确定").index(label)].add(
                {"messages": row["messages"], "source": "replay-dag3"})
    safety_counts = collections.Counter({"mt": taken})
    for reservoir in sres["mixed"]:
        for item in reservoir.items:
            safety.add(item)
            safety_counts[item["source"]] += 1
    for item in sres["hop"].items:
        safety.add(item)
        safety_counts[item["source"]] += 1
    for reservoir in sres["dag"]:
        for item in reservoir.items:
            safety.add(item)
            safety_counts[item["source"]] += 1
    safety.close()
    print("safety rows", safety.n, dict(safety_counts), flush=True)

    manifest = {
        "multiturn": args.multiturn,
        "mixed": args.mixed,
        "twophop": args.twophop,
        "threedag": args.threedag,
        "ratio_replay": args.ratio,
        "seed": args.seed,
        "tiers": {},
        "safety": {"rows": safety.n, "sources": dict(safety_counts)},
        "deployment": False,
    }
    for t in ("A", "B", "C"):
        path = out / f"tier-{t}.jsonl"
        total = sum(source_rows[t].values())
        manifest["tiers"][t] = {
            "rows": total,
            "sources": dict(source_rows[t]),
            "replay_share": round(1 - source_rows[t]["mt"] / total, 4) if total else None,
            "sha256": sha256_file(path),
        }
    path = out / "safety.jsonl"
    manifest["safety"]["sha256"] = sha256_file(path)
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(manifest["tiers"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
