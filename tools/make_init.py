#!/usr/bin/env python3
"""Build a random-init checkpoint in the Go/Torch shared JSON format.

Mirrors internal/model/gpt.go's NewGPT: every weight is N(0, 0.08), LayerNorm
gammas are 1 and betas are 0. Runs on the GPU box so the multi-GB JSON never
has to be transferred.
"""
from __future__ import annotations

import argparse

import torch

from torch_gpt import GPT, write_checkpoint


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vocab", default="data/vocab/unified-v1/vocabulary.txt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--dim", type=int, default=768)
    ap.add_argument("--layers", type=int, default=12)
    ap.add_argument("--heads", type=int, default=12)
    ap.add_argument("--context", type=int, default=1024)
    ap.add_argument("--gelu", action="store_true", default=True)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    # newline="" keeps a literal \r in the vocabulary; text mode would fold it
    # into \n and create a duplicate character the Go tokenizer rejects.
    vocab = open(args.vocab, encoding="utf-8", newline="").read().lstrip("﻿")
    cfg = {
        "vocab_size": len(vocab) + 2,
        "context": args.context,
        "dim": args.dim,
        "heads": args.heads,
        "layers": args.layers,
        "fused": True,
        "gelu": args.gelu,
    }
    torch.manual_seed(args.seed)
    model = GPT(cfg)
    with torch.no_grad():
        for name, param in model.named_parameters():
            if "gamma" in name:
                param.fill_(1.0)
            elif "beta" in name:
                param.zero_()
            else:
                param.normal_(0.0, 0.08)
    flat = model.flat()
    write_checkpoint(args.out, cfg, vocab, flat)
    print(f"saved={args.out} params={len(flat)} vocab={cfg['vocab_size']} "
          f"dim={args.dim} layers={args.layers} heads={args.heads} context={args.context} seed={args.seed}")


if __name__ == "__main__":
    main()
