#!/usr/bin/env python3
"""Dump PyTorch ALiBi logits for comparison with the Go Value path.

Input JSON comes from TestALiBiLogitsDump: {"ids": [...], "last": [...]}.
The output JSON holds the same shape so a diff can be computed offline.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

import torch_gpt as tg


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--go-json", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    payload = json.loads(Path(args.go_json).read_text(encoding="utf-8"))
    ids = payload["ids"]
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    cfg = dict(cfg, alibi=True)
    model = tg.GPT(cfg).to("cpu")
    model.load_flat(flat)
    model.eval()
    with torch.inference_mode():
        logits = model(torch.tensor([ids], dtype=torch.long))[0, -1].tolist()
    Path(args.out).write_text(json.dumps({"ids": ids, "last": logits}), encoding="utf-8")
    print(json.dumps({"tokens": len(ids), "vocab": len(logits)}))


if __name__ == "__main__":
    main()
