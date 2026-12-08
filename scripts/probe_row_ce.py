#!/usr/bin/env python3
"""Teacher-forced CE on a JSONL of course rows (assistant tokens only)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import torch
import torch_gpt as tg
import torch_train as tt


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--data", action="append", required=True, help="name=path")
    ap.add_argument("--rows", type=int, default=100)
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()

    cfg, vocab, flat = tg.read_checkpoint(args.model)
    enc = tg.Encoder(vocab)
    prefix = tt.PREFIX.format(**json.loads(Path(args.persona).read_text(encoding="utf-8")))
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()

    for spec in args.data:
        name, path = spec.split("=", 1)
        rows = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines()
                if l.strip()][:args.rows]
        total, count = 0.0, 0
        with torch.inference_mode():
            for row in rows:
                ids, mask, _ = tt.encode_row(row, enc, prefix)
                if len(ids) < 2:
                    continue
                x = torch.tensor([ids[:-1]], device=args.device)
                y = torch.tensor([ids[1:]], device=args.device)
                m = torch.tensor([mask[1:]], device=args.device)
                logits = model(x)
                ce = torch.nn.functional.cross_entropy(
                    logits.reshape(-1, cfg["vocab_size"]), y.reshape(-1), reduction="none")
                ce = ce.reshape(1, -1)
                total += float((ce * m).sum())
                count += int(m.sum())
        print(f"{name}: rows={len(rows)} tokens={count} ce={total / max(count, 1):.4f}")


if __name__ == "__main__":
    main()
