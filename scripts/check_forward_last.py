#!/usr/bin/env python3
"""GPU smoke: forward_last must equal forward(...)[:, -1]."""
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(sys.argv[2]).resolve()))
import torch_gpt as tg


def main():
    cfg, vocab, flat = tg.read_checkpoint(sys.argv[1])
    model = tg.GPT(cfg).to("cuda")
    model.load_flat(flat)
    model.eval()
    torch.manual_seed(0)
    ids = torch.randint(0, cfg["vocab_size"], (2, 37), device="cuda")
    pos = torch.arange(37, device="cuda")[None].expand(2, 37)
    pad = torch.ones((2, 37), dtype=torch.bool, device="cuda")
    with torch.no_grad():
        plain = model(ids)[:, -1]
        plain_last = model.forward_last(ids)
        masked = model(ids, positions=pos, pad_mask=pad)[:, -1]
        masked_last = model.forward_last(ids, positions=pos, pad_mask=pad)
    d1 = float((plain - plain_last).abs().max())
    d2 = float((masked - masked_last).abs().max())
    print(f"maxdiff_plain={d1:.3e} maxdiff_masked={d2:.3e}")
    if max(d1, d2) > 1e-5:
        raise SystemExit("forward_last mismatch")


if __name__ == "__main__":
    main()
