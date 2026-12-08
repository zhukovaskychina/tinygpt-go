#!/usr/bin/env python3
"""Mix copy-v1 rows with old-ability replay for the copy stage.

Replay is a fixed 40% share (AGENTS.md: forgetting is controlled by replay
ratio, not by adding parameters). Rows keep their original schema; the trainer
only needs messages/answer_spans.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--copy", required=True)
    ap.add_argument("--replay", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rows", type=int, default=60000)
    ap.add_argument("--copy-share", type=float, default=0.6)
    ap.add_argument("--seed", type=int, default=20261221)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    copy_rows = read_rows(Path(args.copy))
    replay_rows = read_rows(Path(args.replay))
    n_copy = int(args.rows * args.copy_share)
    n_replay = args.rows - n_copy
    if len(copy_rows) < n_copy or len(replay_rows) < n_replay:
        raise SystemExit(f"not enough rows: copy={len(copy_rows)} replay={len(replay_rows)}")
    chosen = rng.sample(copy_rows, n_copy) + rng.sample(replay_rows, n_replay)
    rng.shuffle(chosen)
    with Path(args.out).open("w", encoding="utf-8") as fh:
        for row in chosen:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"out={args.out} rows={len(chosen)} copy={n_copy} replay={n_replay}")


if __name__ == "__main__":
    main()
