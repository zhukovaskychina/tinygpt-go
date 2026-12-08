#!/usr/bin/env python3
"""Depth-upcycle a checkpoint: insert identity blocks and keep the function.

The old blocks are spread monotonically across the new stack; every new block
has q/k/v/fc/out/proj zeroed, so its residual branches are exactly zero and the
model starts from the original function. Fine-tuning then teaches the new
depth to contribute.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--layers", type=int, required=True)
    ap.add_argument("--tools", default="tools")
    ap.add_argument("--check-prompt", default="请计算918乘44。")
    ap.add_argument("--persona", required=True)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch
    import torch_gpt as tg

    cfg, vocab, flat = tg.read_checkpoint(args.init)
    old = tg.GPT(cfg)
    old.load_flat(flat)
    old_layers = cfg["layers"]
    if args.layers <= old_layers:
        raise SystemExit("new depth must exceed old depth")

    new_cfg = dict(cfg)
    new_cfg["layers"] = args.layers
    new = tg.GPT(new_cfg)
    new.token.load_state_dict(old.token.state_dict())
    new.position.load_state_dict(old.position.state_dict())
    new.final_gamma.data.copy_(old.final_gamma.data)
    new.final_beta.data.copy_(old.final_beta.data)
    new.head.load_state_dict(old.head.state_dict())

    assigned = set()
    for i, blk in enumerate(old.blocks):
        j = round(i * (args.layers - 1) / (old_layers - 1))
        new.blocks[j].load_state_dict(blk.state_dict())
        assigned.add(j)
    for j, blk in enumerate(new.blocks):
        if j in assigned:
            continue
        for module in (blk.q, blk.k, blk.v, blk.out, blk.fc, blk.proj):
            module.weight.data.zero_()
        blk.gamma1.data.fill_(1.0)
        blk.beta1.data.zero_()
        blk.gamma2.data.fill_(1.0)
        blk.beta2.data.zero_()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    old.to(device)
    new.to(device)
    enc = tg.Encoder(vocab)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = (f"角色：我叫{persona['name']}，在{persona['city']}上小学{persona['grade']}。"
              f"我爸爸叫{persona['father']}。\n")
    prompt = [tg.BOS] + enc.encode(prefix) + enc.encode("问：" + args.check_prompt + "\n") + enc.encode("答：")
    nl = {enc.encode("\n")[0]}
    outs = []
    for model in (old, new):
        model.eval()
        with torch.inference_mode():
            o = tg.generate(model, enc, prompt, 320, nl, device)
        outs.append(enc.decode(o[len(prompt):]))
    print("old:", outs[0][:160])
    print("new:", outs[1][:160])
    if outs[0] != outs[1]:
        raise SystemExit("function changed after upcycle")

    tg.write_checkpoint(args.out, new_cfg, vocab, new.flat())
    print(json.dumps({"out": args.out, "layers": args.layers,
                      "params_old": old_layers, "identity_blocks": args.layers - old_layers},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
