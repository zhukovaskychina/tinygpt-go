#!/usr/bin/env python3
"""Merge a task vector (a skill learned in isolation) back into a clean base.

Task arithmetic:  θ = base + α·(task − task_init)
Linear interpolation: θ = (1−α)·base + α·task

No new parameters (the output is the same architecture/size as the base) and
no new data. Used to test whether a copy-trained checkpoint's skill can be
folded into the clean Stage P base without the six-ability collapse that
continued mixed training caused.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch_gpt as tg  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--task", required=True)
    ap.add_argument("--task-init", required=True)
    ap.add_argument("--alpha", type=float, required=True)
    ap.add_argument("--mode", choices=("task", "interp"), default="task")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    cfg_b, vocab_b, flat_b = tg.read_checkpoint(args.base)
    cfg_t, vocab_t, flat_t = tg.read_checkpoint(args.task)
    _, vocab_i, flat_i = tg.read_checkpoint(args.task_init)
    if vocab_b != vocab_t or vocab_b != vocab_i:
        raise SystemExit("vocabularies differ; cannot merge")
    if not (len(flat_b) == len(flat_t) == len(flat_i)):
        raise SystemExit(f"weight sizes differ: {len(flat_b)} {len(flat_t)} {len(flat_i)}")

    if args.mode == "task":
        merged = [b + args.alpha * (t - i) for b, t, i in zip(flat_b, flat_t, flat_i)]
    else:
        merged = [(1.0 - args.alpha) * b + args.alpha * t for b, t in zip(flat_b, flat_t)]

    delta = max(abs(m - b) for m, b in zip(merged, flat_b))
    tg.write_checkpoint(args.out, cfg_b, vocab_b, merged)
    print(f"mode={args.mode} alpha={args.alpha} out={args.out} "
          f"weights={len(merged)} max_abs_delta={delta:.6f}")


if __name__ == "__main__":
    main()
