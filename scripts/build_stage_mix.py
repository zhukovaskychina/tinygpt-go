#!/usr/bin/env python3
"""Build proof-stage and direct-stage training mixes with old-ability replay.

Stage A: all proof rows + 40% replay (stratified by the v9 category weights).
Stage B: all direct rows + 10% proof rows + 40% replay.
"""
from __future__ import annotations

import argparse
import collections
import json
import random
from pathlib import Path

REPLAY_WEIGHTS = {
    "math.p0": 17, "reasoning.p0": 15, "tools.p0": 9, "cot.p1": 7,
    "essay.p1": 7, "chat.p1": 6, "chat.mt": 15, "dialogue.old": 2,
    "dialogue.new": 2, "essay.old": 3, "cot.old": 4, "knowledge.new": 7,
    "poetry.new": 2, "reading.new": 2, "user_state.new": 2,
}


def load(path):
    return [line for line in open(path, encoding="utf-8") if line.strip()]


def sample_replay(path, target, seed):
    buckets = collections.defaultdict(list)
    for line in load(path):
        buckets[json.loads(line).get("category", "default")].append(line)
    missing = set(REPLAY_WEIGHTS) - set(buckets)
    if missing:
        raise SystemExit(f"replay mix missing categories: {sorted(missing)}")
    total_w = sum(REPLAY_WEIGHTS.values())
    rng = random.Random(seed)
    out = []
    for cat, weight in REPLAY_WEIGHTS.items():
        n = round(target * weight / total_w)
        pool = buckets[cat]
        if n <= len(pool):
            out.extend(rng.sample(pool, n))
        else:
            out.extend(pool)
            out.extend(rng.choices(pool, k=n - len(pool)))
    return out


def sample_proof(path, target, seed, focus=None):
    buckets = collections.defaultdict(list)
    for line in load(path):
        buckets[json.loads(line)["category"]].append(line)
    cats = sorted(focus) if focus else sorted(buckets)
    total = sum(len(buckets[c]) for c in cats)
    rng = random.Random(seed)
    out = []
    for cat in cats:
        n = round(target * len(buckets[cat]) / total)
        pool = buckets[cat]
        out.extend(rng.sample(pool, min(n, len(pool))))
    return out


def write(out_path, rows, seed):
    rng = random.Random(seed)
    rng.shuffle(rows)
    with open(out_path, "x", encoding="utf-8", newline="\n") as fh:
        fh.writelines(rows)
    print(f"{out_path} rows={len(rows)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--proof", required=True)
    ap.add_argument("--direct", default="")
    ap.add_argument("--replay", required=True)
    ap.add_argument("--stage", choices=["A", "B", "D", "E", "F", "G", "H", "I", "J", "L", "M", "P"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--extra-proof", default="")
    ap.add_argument("--extra-rows", type=int, default=0)
    ap.add_argument("--facts", default="")
    ap.add_argument("--essay-rows", type=int, default=0)
    ap.add_argument("--seed", type=int, default=20261207)
    args = ap.parse_args()

    if args.stage in {"B", "D", "F", "J", "M"} and not args.direct:
        raise SystemExit(f"stage {args.stage} requires --direct")
    proof = load(args.proof)
    if args.stage == "A":
        replay_target = round(len(proof) * 0.4 / 0.6)
        rows = proof + sample_replay(args.replay, replay_target, args.seed)
    elif args.stage == "B":
        direct = load(args.direct)
        proof_rows = sample_proof(args.proof, round(len(direct) * 0.2), args.seed + 1)
        replay_target = round(len(direct) * 0.8)
        rows = direct + proof_rows + sample_replay(args.replay, replay_target, args.seed + 2)
    elif args.stage == "D":
        # Direct-heavy stage for depth internalization: 60/10/30.
        # Proof sampling focuses on the serial-carry families.
        focus = {
            "p0-math-geometry-large", "p0-math-parallelogram-large",
            "p0-math-mul-3x2", "p0-math-mul-4x1", "p0-math-add-large",
        }
        direct = load(args.direct)
        proof_rows = sample_proof(args.proof, round(len(direct) / 6), args.seed + 4, focus)
        replay_target = round(len(direct) * 0.5)
        rows = direct + proof_rows + sample_replay(args.replay, replay_target, args.seed + 5)
    elif args.stage == "E":
        # Stage E: every proof row of the serial-carry families + 40% replay.
        focus = {
            "p0-math-geometry-large", "p0-math-parallelogram-large",
            "p0-math-mul-3x2", "p0-math-mul-4x1", "p0-math-add-large",
        }
        proof_rows = [line for line in load(args.proof)
                      if json.loads(line)["category"] in focus]
        replay_target = round(len(proof_rows) * 0.4 / 0.6)
        rows = proof_rows + sample_replay(args.replay, replay_target, args.seed + 6)
    elif args.stage == "F":
        # Stage F: repair. Proof and direct interleaved (no direct-only drift),
        # six hard families, 40% old-ability replay.
        focus = {
            "p0-math-geometry-large", "p0-math-parallelogram-large",
            "p0-math-mul-3x2", "p0-math-word-book", "p0-math-div-3d",
            "p0-math-fraction-large",
        }
        proof_rows = sample_proof(args.proof, 108000, args.seed + 7, focus)
        direct_rows = sample_proof(args.direct, 180000, args.seed + 8, focus)
        replay_target = round((len(proof_rows) + len(direct_rows)) * 0.4 / 0.6)
        rows = proof_rows + direct_rows + sample_replay(args.replay, replay_target, args.seed + 9)
    elif args.stage == "G":
        # Stage G: new unique carry-heavy proof rows + 40% replay.
        # `--proof` points at the extra corpus so no row repeats a v1 row.
        proof_rows = load(args.proof)
        replay_target = round(len(proof_rows) * 0.4 / 0.6)
        rows = proof_rows + sample_replay(args.replay, replay_target, args.seed + 10)
    elif args.stage == "I":
        # Stage I (depth 24): new geometry/parallelogram proof rows + the
        # fact tables + 40% replay. `--proof` points at the extra-v2 corpus.
        proof_rows = load(args.proof)
        facts = load(args.facts) if args.facts else []
        base = len(proof_rows) + len(facts)
        replay_target = round(base * 0.4 / 0.6)
        rows = proof_rows + facts + sample_replay(args.replay, replay_target, args.seed + 13)
    elif args.stage == "L":
        # Stage L: long-context rows (--proof holds the combined v1+v2+v3 corpus)
        # plus optional planning rows (--extra-proof) and 40% old-ability replay
        # so short-context abilities are not lost.
        long_rows = load(args.proof)
        extra = []
        if args.extra_proof and args.extra_rows:
            extra = sample_proof(args.extra_proof, args.extra_rows, args.seed + 18)
        base = len(long_rows) + len(extra)
        replay_target = round(base * 0.4 / 0.6)
        rows = long_rows + extra + sample_replay(args.replay, replay_target, args.seed + 16)
    elif args.stage == "P":
        # Stage P: search-distilled planning trajectories (--proof) plus 40%
        # old-ability replay, so multi-step tool use is added on top of M.
        plan_rows = load(args.proof)
        replay_target = round(len(plan_rows) * 0.4 / 0.6)
        rows = plan_rows + sample_replay(args.replay, replay_target, args.seed + 19)
    elif args.stage == "M":
        # Stage M: MCP protocol rows (--proof) + user-specified output formats
        # (--direct) + 40% old-ability replay, so protocol/format following is
        # added without dropping any of the six abilities.
        mcp_rows = load(args.proof)
        format_rows = load(args.direct)
        base = len(mcp_rows) + len(format_rows)
        replay_target = round(base * 0.4 / 0.6)
        rows = mcp_rows + format_rows + sample_replay(args.replay, replay_target, args.seed + 17)
    elif args.stage == "J":
        # Stage J: public essay corpus (--proof) + titled essays (--direct) +
        # 40% old-ability replay, so essay capacity is trained last with the
        # termination/eos loss weights without dropping other abilities.
        public = load(args.proof)
        if args.essay_rows and len(public) > args.essay_rows:
            rng = random.Random(args.seed + 14)
            public = rng.sample(public, args.essay_rows)
        titled = load(args.direct) if args.direct else []
        base = len(public) + len(titled)
        replay_target = round(base * 0.4 / 0.6)
        rows = public + titled + sample_replay(args.replay, replay_target, args.seed + 15)
    else:
        # Stage H: tools course + a proof-format slice (so the model keeps
        # answering math with steps) + 40% replay. `--proof` points at the
        # tools course so no p0 tools row is re-exposed.
        tools_rows = load(args.proof)
        proof_slice = []
        if args.extra_proof and args.extra_rows:
            proof_slice = sample_proof(args.extra_proof, args.extra_rows, args.seed + 12)
        facts = load(args.facts) if args.facts else []
        base = len(tools_rows) + len(proof_slice) + len(facts)
        replay_target = round(base * 0.4 / 0.6)
        rows = (tools_rows + proof_slice + facts
                + sample_replay(args.replay, replay_target, args.seed + 11))
    write(args.out, rows, args.seed + 3)


if __name__ == "__main__":
    main()
