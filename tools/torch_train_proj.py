#!/usr/bin/env python3
"""Gradient-projection copy trainer (bounded experiment).

Each step samples a replay batch from the lineage pool and a copy batch from
the copy corpus, computes both losses, and updates with

    g = w_r * g_replay + w_c * P(g_copy)

where P removes the component of the copy gradient that moves the replay
loss: null-space projection g_c <- g_c - (g_c.g_r/||g_r||^2) g_r (or PCGrad
when the dot product is negative). Optional gradient-norm matching prevents
the high-loss copy batch from dominating.

The point is to test whether the copy skill can be learned in directions that
leave old-ability behavior unchanged, with no extra parameters and no new
data.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import torch
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
from torch_gpt import BOS, EOS, Encoder, GPT, read_checkpoint, write_checkpoint  # noqa: E402
from torch_train import PREFIX, encode_row, load_rows  # noqa: E402


def trim_batch(seqs, budget: float):
    span = max(len(s[0]) for s in seqs)
    while len(seqs) > 1 and len(seqs) * span * span > budget:
        seqs = seqs[:-1]
    return seqs


def build_tensors(seqs, eos: int, device: str):
    b = len(seqs)
    t = max(len(s[0]) for s in seqs)
    ids = torch.full((b, t), eos, dtype=torch.long, device=device)
    mask = torch.zeros((b, t), dtype=torch.bool, device=device)
    aux = torch.zeros((b, t), dtype=torch.bool, device=device)
    for k, (seq, m, a) in enumerate(seqs):
        ids[k, :len(seq)] = torch.tensor(seq, device=device)
        mask[k, :len(m)] = torch.tensor(m, device=device)
        aux[k, :len(a)] = torch.tensor(a, device=device)
    return ids[:, :-1], ids[:, 1:], mask[:, 1:], aux[:, 1:]


def batch_loss(logits, tgt, msk, aux, vocab_size: int, aux_weight: float):
    tl = F.cross_entropy(logits.reshape(-1, vocab_size), tgt.reshape(-1),
                         reduction="none").reshape(tgt.shape)
    base = (tl * msk).sum(1) / msk.sum(1).clamp(min=1)
    if aux_weight > 0:
        acount = aux.sum(1)
        answer = (tl * aux).sum(1) / acount.clamp(min=1)
        w = aux_weight * (acount > 0).float()
        return ((base + w * answer) / (1 + w)).mean()
    return base.mean()


def flat_grads(grads, params):
    parts = []
    for g, p in zip(grads, params):
        parts.append((g if g is not None else torch.zeros_like(p)).reshape(-1))
    return torch.cat(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", required=True)
    ap.add_argument("--replay-data", required=True)
    ap.add_argument("--copy-data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--steps", type=int, default=2000)
    ap.add_argument("--replay-batch", type=int, default=32)
    ap.add_argument("--copy-batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--seed", type=int, default=20261310)
    ap.add_argument("--max-seq", type=int, default=4096)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--answer-aux-weight", type=float, default=0.5)
    ap.add_argument("--mode", choices=("nullspace", "pcgrad"), default="nullspace")
    ap.add_argument("--replay-weight", type=float, default=1.0)
    ap.add_argument("--copy-weight", type=float, default=1.0)
    ap.add_argument("--normalize-copy", action="store_true",
                    help="rescale the projected copy gradient to the replay gradient norm")
    ap.add_argument("--attention-budget", type=float, default=5e7,
                    help="per-batch batch*T^2 budget; both batches auto-shrink on long rows")
    ap.add_argument("--log-every", type=int, default=50)
    ap.add_argument("--save-every", type=int, default=500)
    args = ap.parse_args()

    cfg, vocab, flat = read_checkpoint(args.init)
    cfg = dict(cfg, alibi=True)
    enc = Encoder(vocab)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PREFIX.format(**persona)

    def encode_all(path):
        rows = load_rows(path)
        out, lengths, truncated = [], [], 0
        for row in rows:
            ids, m, a = encode_row(row, enc, prefix)
            if args.max_seq > 0 and len(ids) > args.max_seq:
                ids = ids[:args.max_seq - 1] + [EOS]
                m = m[:args.max_seq - 1] + [True]
                a = a[:args.max_seq - 1] + [False]
                truncated += 1
            out.append((ids, m, a))
            lengths.append(len(ids))
        print(f"{path}: rows={len(out)} mean_seq={sum(lengths)/len(lengths):.1f} "
              f"max_seq={max(lengths)} truncated={truncated}")
        return out

    replay = encode_all(args.replay_data)
    copy = encode_all(args.copy_data)

    model = GPT(cfg).to(args.device)
    model.load_flat(flat)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.Adam(params, lr=args.lr, betas=(0.9, 0.999), eps=1e-8)
    rng = random.Random(args.seed)

    Path(args.out + ".meta.json").write_text(json.dumps({
        "description": "gradient-projection copy experiment",
        "init": args.init, "replay_data": args.replay_data, "copy_data": args.copy_data,
        "steps": args.steps, "replay_batch": args.replay_batch, "copy_batch": args.copy_batch,
        "lr": args.lr, "mode": args.mode, "replay_weight": args.replay_weight,
        "copy_weight": args.copy_weight, "normalize_copy": args.normalize_copy,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "deployment": False,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    start = time.time()
    for step in range(1, args.steps + 1):
        rb = [rng.randrange(len(replay)) for _ in range(args.replay_batch)]
        cb = [rng.randrange(len(copy)) for _ in range(args.copy_batch)]

        replay_seqs = trim_batch([replay[i] for i in rb], args.attention_budget)
        copy_seqs = trim_batch([copy[i] for i in cb], args.attention_budget)
        ids, tgt, msk, aux = build_tensors(replay_seqs, EOS, args.device)
        logits = model(ids)
        loss_r = batch_loss(logits, tgt, msk, aux, cfg["vocab_size"], args.answer_aux_weight)
        grads_r = torch.autograd.grad(loss_r, params, allow_unused=True)
        del logits
        g_r = flat_grads(grads_r, params)

        ids, tgt, msk, aux = build_tensors(copy_seqs, EOS, args.device)
        logits = model(ids)
        loss_c = batch_loss(logits, tgt, msk, aux, cfg["vocab_size"], args.answer_aux_weight)
        grads_c = torch.autograd.grad(loss_c, params, allow_unused=True)
        del logits
        g_c = flat_grads(grads_c, params)

        nr = torch.dot(g_r, g_r)
        dot = torch.dot(g_c, g_r)
        cos = (dot / (g_r.norm() * g_c.norm()).clamp(min=1e-12)).item()
        if nr > 0:
            if args.mode == "nullspace":
                g_c = g_c - (dot / nr) * g_r
            elif dot < 0:
                g_c = g_c - (dot / nr) * g_r
        if args.normalize_copy and g_c.norm() > 0:
            g_c = g_c * (g_r.norm() / g_c.norm())

        g = args.replay_weight * g_r + args.copy_weight * g_c
        off = 0
        for p in params:
            n = p.numel()
            p.grad = g[off:off + n].view_as(p)
            off += n
        opt.step()
        opt.zero_grad(set_to_none=True)

        if step % args.log_every == 0:
            print(f"step={step} loss_r={loss_r.item():.4f} loss_c={loss_c.item():.4f} "
                  f"cos={cos:+.3f} |g_r|={g_r.norm().item():.3f} |g_c|={g_c.norm().item():.3f} "
                  f"elapsed={time.time()-start:.1f}s")
        if args.save_every and step % args.save_every == 0:
            write_checkpoint(f"{args.out}.step{step}.json", cfg, vocab, model.flat())

    write_checkpoint(args.out, cfg, vocab, model.flat())
    print(f"saved={args.out} finished_at={time.strftime('%Y-%m-%dT%H:%M:%S%z')}")


if __name__ == "__main__":
    main()
