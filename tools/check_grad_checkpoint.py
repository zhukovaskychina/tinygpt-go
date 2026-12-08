#!/usr/bin/env python3
"""Verify that block gradient checkpointing does not change logits or grads.

Builds two copies of a small ALiBi/GELU model, trains one forward/backward with
checkpointing on and one with it off, and compares everything.
"""
import copy
import sys

import torch

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import torch_gpt as tg  # noqa: E402


def run(checkpoint: bool, state):
    cfg = dict(dim=64, vocab_size=128, context=96, layers=3, heads=4,
               gelu=True, alibi=True)
    model = tg.GPT(cfg).to("cuda")
    model.load_state_dict(state)
    model.train()
    model.grad_checkpoint = checkpoint
    torch.manual_seed(7)
    ids = torch.randint(0, cfg["vocab_size"], (2, 80), device="cuda")
    logits = model(ids)
    loss = logits.float().square().mean()
    loss.backward()
    grads = [p.grad.detach().clone() for p in model.parameters() if p.grad is not None]
    return logits.detach().clone(), grads


def main() -> None:
    cfg = dict(dim=64, vocab_size=128, context=96, layers=3, heads=4,
               gelu=True, alibi=True)
    base = tg.GPT(cfg).state_dict()
    l0, g0 = run(False, copy.deepcopy(base))
    l1, g1 = run(True, copy.deepcopy(base))
    logit_diff = (l0 - l1).abs().max().item()
    grad_diff = max((a - b).abs().max().item() for a, b in zip(g0, g1))
    same = len(g0) == len(g1)
    print(f"logit_max_abs_diff={logit_diff:.3e} grad_max_abs_diff={grad_diff:.3e} same_param_count={same}")
    if not same or logit_diff > 1e-5 or grad_diff > 1e-5:
        print("GRAD_CHECKPOINT_PARITY_FAIL")
        sys.exit(1)
    print("GRAD_CHECKPOINT_PARITY_OK")


if __name__ == "__main__":
    main()
