#!/usr/bin/env python3
"""在 GPU 上训练 TinyGPT，结果导出为 Go 版可直接加载的 checkpoint。

数据与损失口径对齐 internal/data/dialog.go 与 internal/cli/chat_cli.go：
- 输入 = BOS + persona 前缀 + 问：…\\n答：…\\n + EOS
- 只对 assistant 内容（含结尾换行）与 EOS 计算损失
- 无 label smoothing，Adam，权重衰减 0

采样方式与 Go 版一致：先按 category 均匀抽类，再在类内均匀抽行。
"""

import argparse
import json
import math
import random
import time
from pathlib import Path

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--persona", default="data/persona/rabbit.json")
    ap.add_argument("--steps", type=int, default=1000)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-seq", type=int, default=768, help="0 disables truncation")
    ap.add_argument("--log-every", type=int, default=100)
    ap.add_argument("--save-every", type=int, default=0)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--sampler", choices=["category", "rows"], default="category",
                    help="category: uniform over categories then rows (legacy); rows: uniform over rows")
    ap.add_argument("--loss-normalization", choices=["token", "sample"], default="token",
                    help="token: legacy token mean; sample: each sample contributes equally")
    ap.add_argument("--tie-weights", action="store_true",
                    help="share the output head with the token embedding (training only; export stays standard)")
    args = ap.parse_args()

    cfg, vocab, flat = read_checkpoint(args.init)
    enc = Encoder(vocab)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PREFIX.format(**persona)

    rows = load_rows(args.data)
    by_cat = {}
    for i, row in enumerate(rows):
        by_cat.setdefault(row.get("category", "default"), []).append(i)
    cats = sorted(by_cat)
    print(f"dialogs={len(rows)} categories={len(cats)} vocab={cfg['vocab_size']} device={args.device}")

    encoded = [encode_row(r, enc, prefix) for r in rows]
    if args.max_seq > 0:
        # 长作文的 T^2 注意力会把显存吃满；按需截断并如实记录比例。
        truncated = 0
        for i, (ids, m) in enumerate(encoded):
            if len(ids) > args.max_seq:
                encoded[i] = (ids[:args.max_seq - 1] + [EOS], m[:args.max_seq - 1] + [True])
                truncated += 1
        print(f"max_seq_truncation={args.max_seq} truncated_rows={truncated}/{len(encoded)}")
    lengths = [len(e[0]) for e in encoded]
    print(f"max_seq={max(lengths)} mean_seq={sum(lengths)/len(lengths):.1f}")

    model = GPT(cfg).to(args.device)
    model.load_flat(flat)
    if args.tie_weights:
        # nn.Linear(d, v).weight and nn.Embedding(v, d).weight are both [v, d].
        # Sharing the Parameter makes Adam and flat() see it once; the export
        # still writes a standard checkpoint with head == token.
        model.head.weight = model.token.weight
        print("tie_weights=True (head.weight is token.weight)")
    opt = torch.optim.Adam(model.parameters(), lr=args.lr, betas=(0.9, 0.999), eps=1e-8)
    rng = random.Random(args.seed)

    def sample_batch():
        if args.sampler == "rows":
            return [rng.randrange(len(rows)) for _ in range(args.batch)]
        chosen = []
        for _ in range(args.batch):
            cat = cats[rng.randrange(len(cats))]
            chosen.append(by_cat[cat][rng.randrange(len(by_cat[cat]))])
        return chosen

    start = time.time()
    running = 0.0
    # 统一语料里作文最长 1,772 字符，注意力是 O(T^2)：固定 batch 会 OOM。
    # 每步按 batch*T^2 的预算裁剪，长样本自动降 batch，短样本仍用满目标 batch。
    attention_budget = 1.2e8

    for step in range(1, args.steps + 1):
        batch = sample_batch()
        span = max(len(encoded[i][0]) for i in batch)
        while len(batch) > 1 and len(batch) * span * span > attention_budget:
            batch.pop()
        seqs = [encoded[i] for i in batch]
        t = max(len(s[0]) for s in seqs)
        ids = torch.full((len(seqs), t), EOS, dtype=torch.long, device=args.device)
        mask = torch.zeros((len(seqs), t), dtype=torch.bool, device=args.device)
        for k, (seq, m) in enumerate(seqs):
            ids[k, :len(seq)] = torch.tensor(seq, device=args.device)
            mask[k, :len(m)] = torch.tensor(m, device=args.device)
        inp, tgt, msk = ids[:, :-1], ids[:, 1:], mask[:, 1:]
        logits = model(inp)
        token_loss = F.cross_entropy(logits.reshape(-1, cfg["vocab_size"]), tgt.reshape(-1), reduction="none")
        if args.loss_normalization == "sample":
            loss = ((token_loss * msk.reshape(-1)).reshape(len(seqs), -1).sum(dim=1)
                    / msk.reshape(len(seqs), -1).sum(dim=1).clamp(min=1)).mean()
        else:
            loss = (token_loss * msk.reshape(-1)).sum() / msk.sum()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        running += loss.item()
        if step % args.log_every == 0:
            print(f"step={step} loss={running/args.log_every:.4f} elapsed={time.time()-start:.1f}s")
            running = 0.0
        if args.save_every and step % args.save_every == 0:
            write_checkpoint(f"{args.out}.step{step}.json", cfg, vocab, model.flat())

    write_checkpoint(args.out, cfg, vocab, model.flat())
    print(f"saved={args.out} elapsed={time.time()-start:.1f}s")


if __name__ == "__main__":
    main()
