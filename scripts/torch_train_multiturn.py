#!/usr/bin/env python3
"""Group-aware trainer for multiturn + replay mixtures.

Differences from torch_train_grouped.py:
  - logs actual rows and supervised tokens per `source` every interval,
  - sample-normalized CE (60/40 row share == 60/40 loss share),
  - optional frozen-teacher KL on replay rows only,
  - --stop-file and a complete meta.json with source totals.
"""

import argparse
import contextlib
import hashlib
import json
import random
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from torch_gpt import BOS, EOS, Encoder, GPT, read_checkpoint, write_checkpoint

PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"


def load_rows(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def encode_row(row, enc, prefix):
    ids, mask = [BOS], [False]
    for i, msg in enumerate(row["messages"]):
        label = "问：" if i % 2 == 0 else "答："
        label_ids = enc.encode(label)
        ids += label_ids
        mask += [False] * len(label_ids)
        content = enc.encode(msg["content"] + "\n")
        ids += content
        mask += [msg["role"] == "assistant"] * len(content)
    ids.append(EOS)
    mask.append(True)
    if prefix:
        pre = [BOS] + enc.encode(prefix)
        ids = pre + ids[1:]
        mask = [False] * len(pre) + mask[1:]
    return ids, mask


def teacher_kl(student_logits, teacher_logits, targets, valid, temperature=2.0):
    """KL only where the frozen teacher's argmax is the gold token."""
    keep = (teacher_logits.argmax(dim=-1) == targets) & valid
    if not keep.any():
        return student_logits.new_zeros(())
    weights = valid.sum(dim=1).float().reciprocal()[:, None].expand_as(valid)
    # gather before softmax: avoids an [B,T,V] KL tensor for every position
    s = student_logits[keep].float() / temperature
    t = teacher_logits[keep].detach().float() / temperature
    kl = F.kl_div(F.log_softmax(s, dim=-1), F.softmax(t, dim=-1), reduction="none").sum(dim=-1)
    return (kl * weights[keep]).sum() * temperature ** 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--steps", type=int, default=1000)
    ap.add_argument("--batch", type=int, default=96)
    ap.add_argument("--group-batch", type=int, default=48)
    ap.add_argument("--rows-per-group", type=int, default=2)
    ap.add_argument("--group-length-buckets", type=int, default=0)
    ap.add_argument("--attention-budget", type=float, default=1.2e8)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-seq", type=int, default=768)
    ap.add_argument("--log-every", type=int, default=100)
    ap.add_argument("--save-every", type=int, default=0)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--teacher", default="")
    ap.add_argument("--anchor-weight", type=float, default=0.0)
    ap.add_argument("--loss-normalization", choices=("sample", "token"), default="sample")
    ap.add_argument("--stop-file", default="")
    args = ap.parse_args()
    started_at = datetime.now().astimezone().isoformat()

    cfg, vocab, flat = read_checkpoint(args.init)
    enc = Encoder(vocab)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PREFIX.format(**persona)

    rows = load_rows(args.data)
    print(f"dialogs={len(rows)} vocab={cfg['vocab_size']} device={args.device}", flush=True)

    cache_key = hashlib.sha1((prefix + str(args.max_seq)).encode()).hexdigest()[:8]
    cache = Path(args.data + f".enc-{cache_key}.npz")
    if cache.exists() and cache.stat().st_mtime > Path(args.data).stat().st_mtime:
        z = np.load(cache)
        ids, offs, msk, moffs = z["ids"], z["offs"], z["mask"], z["moffs"]
        encoded = [(ids[offs[i]:offs[i + 1]].tolist(), msk[moffs[i]:moffs[i + 1]].tolist())
                   for i in range(len(offs) - 1)]
        print(f"token_cache=hit {cache}", flush=True)
    else:
        encoded = [encode_row(r, enc, prefix) for r in rows]
        flat_ids = np.concatenate([np.asarray(e[0], dtype=np.int32) for e in encoded])
        flat_msk = np.concatenate([np.asarray(e[1], dtype=np.uint8) for e in encoded])
        lens = np.asarray([len(e[0]) for e in encoded], dtype=np.int64)
        offs = np.concatenate([[0], np.cumsum(lens)])
        np.savez(cache, ids=flat_ids, offs=offs, mask=flat_msk, moffs=offs.copy())
        print(f"token_cache=built {cache}", flush=True)
    if args.max_seq > 0:
        truncated = 0
        for i, (seq, m) in enumerate(encoded):
            if len(seq) > args.max_seq:
                encoded[i] = (seq[:args.max_seq - 1] + [EOS], m[:args.max_seq - 1] + [True])
                truncated += 1
        print(f"max_seq_truncation={args.max_seq} truncated_rows={truncated}/{len(encoded)}",
              flush=True)
    lengths = [len(e[0]) for e in encoded]
    print(f"max_seq={max(lengths)} mean_seq={sum(lengths)/len(lengths):.1f}", flush=True)

    by_group = {}
    for i, r in enumerate(rows):
        by_group.setdefault(r.get("counterfactual_group") or r.get("group") or f"row-{i}", []).append(i)
    groups = list(by_group.values())
    sizes = {}
    for g in groups:
        sizes[len(g)] = sizes.get(len(g), 0) + 1
    print(f"groups={len(groups)} group_sizes={dict(sorted(sizes.items()))}", flush=True)

    group_buckets = None
    if args.group_length_buckets > 0:
        glens = [max(lengths[i] for i in g) for g in groups]
        order = sorted(range(len(groups)), key=lambda i: glens[i])
        nb = args.group_length_buckets
        size = (len(order) + nb - 1) // nb
        group_buckets = [[groups[i] for i in order[k:k + size]] for k in range(0, len(order), size)]

    model = GPT(cfg).to(args.device)
    model.load_flat(flat)
    teacher = None
    if args.teacher and args.anchor_weight > 0:
        tcfg, tvocab, tflat = read_checkpoint(args.teacher)
        teacher = GPT(tcfg).to(args.device).eval()
        teacher.load_flat(tflat)
        for p in teacher.parameters():
            p.requires_grad_(False)
        print(f"teacher={args.teacher} anchor_weight={args.anchor_weight}", flush=True)

    opt = torch.optim.Adam(model.parameters(), lr=args.lr, betas=(0.9, 0.999), eps=1e-8)
    rng = random.Random(args.seed)

    def sample_batch():
        chosen = []
        if group_buckets is not None:
            pool = group_buckets[rng.randrange(len(group_buckets))]
        else:
            pool = groups
        for _ in range(args.group_batch):
            g = pool[rng.randrange(len(pool))]
            k = min(args.rows_per_group, len(g))
            chosen.extend(rng.sample(g, k))
        return chosen

    sources = [rows[i].get("source", "unknown") for i in range(len(rows))]
    totals = {"rows": 0, "tokens": 0, "by_source": {}}
    interval_rows = {}
    interval_tokens = {}
    start = time.time()
    running = 0.0
    last_loss = None
    steps_done = 0
    stopped_at = None

    for step in range(1, args.steps + 1):
        if args.stop_file and Path(args.stop_file).exists():
            stopped_at = datetime.now().astimezone().isoformat()
            print(f"stopped_at={stopped_at} step={step-1}", flush=True)
            break
        batch = sample_batch()
        span = max(len(encoded[i][0]) for i in batch)
        while len(batch) > 1 and len(batch) * span * span > args.attention_budget:
            batch.pop()
        seqs = [encoded[i] for i in batch]
        t = max(len(s[0]) for s in seqs)
        ids = torch.full((len(seqs), t), EOS, dtype=torch.long, device=args.device)
        mask = torch.zeros((len(seqs), t), dtype=torch.bool, device=args.device)
        for k, (seq, m) in enumerate(seqs):
            ids[k, :len(seq)] = torch.tensor(seq, device=args.device)
            mask[k, :len(m)] = torch.tensor(m, device=args.device)
        inp, tgt, msk = ids[:, :-1], ids[:, 1:], mask[:, 1:]
        ctx = (torch.autocast(device_type="cuda", dtype=torch.bfloat16)
               if args.amp else contextlib.nullcontext())
        with ctx:
            logits = model(inp)
            token_loss = F.cross_entropy(logits.reshape(-1, cfg["vocab_size"]),
                                         tgt.reshape(-1), reduction="none")
            per_row = (token_loss * msk.reshape(-1)).reshape(len(seqs), -1)
            if args.loss_normalization == "token":
                loss = per_row.sum() / msk.sum()
            else:
                loss = (per_row.sum(dim=1) / msk.sum(dim=1).clamp(min=1)).mean()
            if teacher is not None:
                replay = torch.tensor([sources[i].startswith("replay") for i in batch],
                                      dtype=torch.bool, device=args.device)
                if replay.any():
                    with torch.no_grad():
                        teacher_logits = teacher(inp)
                    anchor = teacher_kl(logits[replay], teacher_logits[replay],
                                        tgt[replay], msk[replay])
                    loss = loss + args.anchor_weight * anchor
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        running += loss.item()
        last_loss = loss.item()
        steps_done = step
        for k, i in enumerate(batch):
            s = sources[i]
            interval_rows[s] = interval_rows.get(s, 0) + 1
            interval_tokens[s] = interval_tokens.get(s, 0) + int(msk[k].sum())
        if step % args.log_every == 0:
            ratio = {k: round(interval_rows[k] / max(1, sum(interval_rows.values())), 3)
                     for k in sorted(interval_rows)}
            print(f"step={step} loss={running/args.log_every:.4f} "
                  f"elapsed={time.time()-start:.1f}s rows={len(batch)} "
                  f"sources={dict(sorted(interval_rows.items()))} ratios={ratio}", flush=True)
            for k, v in interval_rows.items():
                totals["by_source"].setdefault(k, {"rows": 0, "tokens": 0})
                totals["by_source"][k]["rows"] += v
                totals["by_source"][k]["tokens"] += interval_tokens.get(k, 0)
            totals["rows"] += sum(interval_rows.values())
            totals["tokens"] += sum(interval_tokens.values())
            interval_rows, interval_tokens = {}, {}
            running = 0.0
        if args.save_every and step % args.save_every == 0:
            write_checkpoint(f"{args.out}.step{step}.json", cfg, vocab, model.flat())

    write_checkpoint(args.out, cfg, vocab, model.flat())
    finished_at = datetime.now().astimezone().isoformat()
    print(f"finished_at={finished_at}", flush=True)
    print(f"saved={args.out} elapsed={time.time()-start:.1f}s", flush=True)
    meta = {
        "started_at": started_at, "finished_at": finished_at,
        "stopped_at": stopped_at, "steps": args.steps, "steps_done": steps_done,
        "final_loss": last_loss, "args": vars(args),
        "init_sha256": sha256(args.init), "data_sha256": sha256(args.data),
        "source_totals": totals, "deployment": False,
    }
    Path(args.out + ".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")


if __name__ == "__main__":
    main()
