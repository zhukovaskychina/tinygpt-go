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
    ids, mask, aux = [BOS], [False], [False]
    starts = {}
    for i, msg in enumerate(row["messages"]):
        label = "问：" if i % 2 == 0 else "答："
        label_ids = enc.encode(label)
        ids += label_ids
        mask += [False] * len(label_ids)
        aux += [False] * len(label_ids)
        starts[i] = len(ids)
        content = enc.encode(msg["content"] + "\n")
        ids += content
        mask += [msg["role"] == "assistant"] * len(content)
        aux += [False] * len(content)
    for span in row.get("answer_spans", []):
        mi, start, end = span["message_index"], span["start"], span["end"]
        if mi not in starts or mi % 2 != 1 or not 0 <= start < end <= len(row["messages"][mi]["content"]):
            raise ValueError(f"invalid answer span {span} in {row.get('id')}")
        for pos in range(starts[mi] + start, starts[mi] + end):
            aux[pos] = True
    ids.append(EOS)
    mask.append(True)
    aux.append(False)
    if prefix:
        pre = [BOS] + enc.encode(prefix)
        ids = pre + ids[1:]
        mask = [False] * len(pre) + mask[1:]
        aux = [False] * len(pre) + aux[1:]
    return ids, mask, aux


def encode_dpo_row(row, enc, prefix, max_seq):
    """DPO 行：prompt 已渲染到最后一个「答：」，chosen/rejected 是答案正文。"""
    prompt = row.get("prompt", "")
    if not prompt.endswith("答："):
        raise ValueError(f"dpo prompt must end with 答： (id={row.get('id')})")
    p_ids = [BOS] + enc.encode(prefix) + enc.encode(prompt)
    out = []
    for key in ("chosen", "rejected"):
        text = row.get(key)
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"dpo row missing {key} (id={row.get('id')})")
        if key == "rejected" and not row.get("rejected_eos", True):
            # 学生没自然停：不要补换行/EOS，否则会教它在截断处收尾。
            c_ids = enc.encode(text)
        else:
            c_ids = enc.encode(text + "\n") + [EOS]
        if max_seq > 0 and len(p_ids) + len(c_ids) > max_seq:
            keep = max_seq - len(p_ids) - 1
            if keep < 1:
                raise ValueError(f"dpo prompt longer than max_seq (id={row.get('id')})")
            c_ids = c_ids[:keep] + [EOS]
        out.append(c_ids)
    return p_ids, out[0], out[1]


def completion_logps(model, seqs, plens, vocab_size, device, eos_weight=1.0):
    """每条序列 completion 段的 logp 和 token 数；prompt 段不计。"""
    t = max(len(s) for s in seqs)
    ids = torch.full((len(seqs), t), EOS, dtype=torch.long, device=device)
    for k, seq in enumerate(seqs):
        ids[k, :len(seq)] = torch.tensor(seq, dtype=torch.long, device=device)
    logits = model(ids[:, :-1])
    nll = F.cross_entropy(logits.reshape(-1, vocab_size), ids[:, 1:].reshape(-1),
                          reduction="none").reshape(len(seqs), -1)
    mask = torch.zeros_like(ids[:, 1:], dtype=torch.bool)
    for k, (seq, plen) in enumerate(zip(seqs, plens)):
        mask[k, plen - 1:len(seq) - 1] = True
    weights = mask.to(nll.dtype)
    if eos_weight != 1.0:
        is_eos = (ids[:, 1:] == EOS) & mask
        weights = weights + (eos_weight - 1.0) * is_eos.to(nll.dtype)
    return -(nll * weights).sum(dim=1), mask.sum(dim=1).clamp(min=1)


def masked_ce(model, seqs, vocab_size, device):
    """SFT 回放用的 token 平均 CE，seqs 为 encode_row 的 (ids, mask, aux)。"""
    t = max(len(s[0]) for s in seqs)
    ids = torch.full((len(seqs), t), EOS, dtype=torch.long, device=device)
    msk = torch.zeros((len(seqs), t), dtype=torch.bool, device=device)
    for k, (seq, mask, _) in enumerate(seqs):
        ids[k, :len(seq)] = torch.tensor(seq, dtype=torch.long, device=device)
        msk[k, :len(mask)] = torch.tensor(mask, dtype=torch.bool, device=device)
    logits = model(ids[:, :-1])
    tl = F.cross_entropy(logits.reshape(-1, vocab_size), ids[:, 1:].reshape(-1),
                         reduction="none").reshape(len(seqs), -1)
    flat = msk[:, 1:].reshape(len(seqs), -1)
    return (tl * flat).sum() / flat.sum().clamp(min=1)


def run_dpo(args, cfg, vocab, flat, enc, prefix):
    """DPO + RPO 式 chosen CE 锚 + 可选 SFT 回放 CE。

    logp 按 completion token 数取平均（length-normalized），避免作文与短答
    因长度差异主导 pair 排序。
    """
    device = args.device
    pairs = load_rows(args.data)
    if not pairs:
        raise SystemExit(f"no DPO pairs in {args.data}")
    encoded = [encode_dpo_row(r, enc, prefix, args.max_seq) for r in pairs]
    by_cat = {}
    for i, row in enumerate(pairs):
        by_cat.setdefault(row.get("category", "default"), []).append(i)
    cats = sorted(by_cat)
    print(f"dpo_pairs={len(pairs)} categories={len(cats)} vocab={cfg['vocab_size']} "
          f"beta={args.dpo_beta} sft_anchor={args.dpo_sft_weight} device={device}")

    cat_weights = None
    if args.category_weights:
        raw = json.loads(args.category_weights)
        unknown = set(raw) - set(cats)
        if unknown:
            raise SystemExit(f"category_weights has unknown categories: {sorted(unknown)}")
        cat_weights = [float(raw.get(c, 0.0)) for c in cats]
        if sum(cat_weights) <= 0:
            raise SystemExit("category_weights must have a positive total")

    replay = []
    if args.dpo_replay > 0:
        if not args.replay_data:
            raise SystemExit("--dpo-replay > 0 requires --replay-data")
        replay = [encode_row(r, enc, prefix) for r in load_rows(args.replay_data)]
        if args.max_seq > 0:
            truncated = 0
            for i, (ids, m, aux) in enumerate(replay):
                if len(ids) > args.max_seq:
                    replay[i] = (ids[:args.max_seq - 1] + [EOS], m[:args.max_seq - 1] + [True],
                                 aux[:args.max_seq - 1] + [False])
                    truncated += 1
            print(f"replay_truncated={truncated}/{len(replay)}")
        print(f"replay_rows={len(replay)} "
              f"replay_per_step={max(1, round(args.batch * args.dpo_replay))}")

    model = GPT(cfg).to(device)
    model.load_flat(flat)
    ref = GPT(cfg).to(device)
    ref.load_flat(flat)
    ref.eval()
    for p in ref.parameters():
        p.requires_grad_(False)
    opt = torch.optim.Adam(model.parameters(), lr=args.lr, betas=(0.9, 0.999), eps=1e-8)
    rng = random.Random(args.seed)

    started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    start = time.time()
    running = running_dpo = running_margin = running_ce = 0.0
    last_loss = None
    meta = {
        "description": "torch_train dpo", "mode": "dpo", "init": args.init, "data": args.data,
        "replay_data": args.replay_data, "dpo_beta": args.dpo_beta,
        "dpo_sft_weight": args.dpo_sft_weight, "dpo_replay": args.dpo_replay,
        "dpo_eos_weight": args.dpo_eos_weight,
        "length_normalized_logp": True, "steps": args.steps, "batch": args.batch,
        "lr": args.lr, "started_at": started_at, "deployment": False,
    }
    Path(args.out + ".meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    for step in range(1, args.steps + 1):
        if cat_weights:
            idx = []
            for _ in range(args.batch):
                cat = rng.choices(cats, weights=cat_weights, k=1)[0]
                idx.append(by_cat[cat][rng.randrange(len(by_cat[cat]))])
        else:
            idx = [rng.randrange(len(pairs)) for _ in range(args.batch)]
        ps = [encoded[i][0] for i in idx]
        ws = [encoded[i][1] for i in idx]
        ls = [encoded[i][2] for i in idx]
        plens = [len(p) for p in ps]
        seqs = [p + c for p, c in zip(ps, ws)] + [p + c for p, c in zip(ps, ls)]
        model.train()
        pol, ntok = completion_logps(model, seqs, plens + plens, cfg["vocab_size"], device,
                                     eos_weight=args.dpo_eos_weight)
        with torch.no_grad():
            refp, _ = completion_logps(ref, seqs, plens + plens, cfg["vocab_size"], device,
                                       eos_weight=args.dpo_eos_weight)
        b = len(idx)
        pw, pl = pol[:b] / ntok[:b], pol[b:] / ntok[b:]
        rw, rl = refp[:b] / ntok[:b], refp[b:] / ntok[b:]
        diff = (pw - rw) - (pl - rl)
        dpo_loss = -F.logsigmoid(args.dpo_beta * diff).mean()
        anchor = -pw.mean()
        loss = dpo_loss + args.dpo_sft_weight * anchor
        ce_value = 0.0
        if replay:
            k = max(1, round(args.batch * args.dpo_replay))
            ridx = [rng.randrange(len(replay)) for _ in range(k)]
            ce_loss = masked_ce(model, [replay[i] for i in ridx], cfg["vocab_size"], device)
            loss = loss + ce_loss
            ce_value = float(ce_loss.item())
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        last_loss = float(loss.item())
        running += last_loss
        running_dpo += float(dpo_loss.item())
        running_margin += float(diff.mean().item())
        running_ce += ce_value
        if step % args.log_every == 0:
            print(f"step={step} loss={running/args.log_every:.4f} "
                  f"dpo={running_dpo/args.log_every:.4f} "
                  f"margin={running_margin/args.log_every:.4f} "
                  f"ce={running_ce/args.log_every:.4f} elapsed={time.time()-start:.1f}s")
            running = running_dpo = running_margin = running_ce = 0.0
        if args.save_every and step % args.save_every == 0:
            write_checkpoint(f"{args.out}.step{step}.json", cfg, vocab, model.flat())

    write_checkpoint(args.out, cfg, vocab, model.flat())
    finished_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    meta.update(final_loss=last_loss, finished_at=finished_at)
    Path(args.out + ".meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"saved={args.out} elapsed={time.time()-start:.1f}s")
    print(f"finished_at={finished_at}")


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
    ap.add_argument("--answer-aux-weight", type=float, default=0.0,
                    help="extra per-row CE on answer_spans, row_objective=(base+w*answer)/(1+w)")
    ap.add_argument("--category-weights", default="",
                    help="JSON object category->relative sampling weight; empty = uniform over categories")
    ap.add_argument("--alibi", action="store_true",
                    help="train with ALiBi relative position bias (drops learned absolute positions)")
    ap.add_argument("--grad-checkpointing", action="store_true",
                    help="recompute block activations in backward; lets long sequences train without OOM")
    ap.add_argument("--attention-budget", type=float, default=1.2e8,
                    help="per-step batch*T^2 budget; raise it for long-context training on large GPUs")
    ap.add_argument("--kl-anchor-model", default="",
                    help="frozen reference checkpoint; KL(base||student) on non-copy supervised tokens")
    ap.add_argument("--kl-anchor-weight", type=float, default=0.0,
                    help="weight of the frozen-reference KL anchor (0 disables)")
    ap.add_argument("--kl-anchor-skip-prefixes", default="copy",
                    help="comma-separated category prefixes excluded from the KL anchor")
    ap.add_argument("--train-last-blocks", type=int, default=-1,
                    help="freeze everything except the last N blocks + final norm + head (-1 = all trainable)")
    ap.add_argument("--tie-weights", action="store_true",
                    help="share the output head with the token embedding (training only; export stays standard)")
    ap.add_argument("--repeat-unlikelihood-weight", type=float, default=0.0,
                    help="extra -log(1-p) on gold tokens that repeat within the window")
    ap.add_argument("--repeat-window", type=int, default=64)
    ap.add_argument("--ngram-unlikelihood-weight", type=float, default=0.0,
                    help="extra -log(1-p) on gold tokens that extend a repeated n-gram")
    ap.add_argument("--ngram-size", type=int, default=4)
    ap.add_argument("--ngram-window", type=int, default=64)
    ap.add_argument("--repeat-categories", default="essay",
                    help="comma-separated category prefixes the repeat loss applies to")
    ap.add_argument("--essay-punct-weight", type=float, default=1.0,
                    help="loss multiplier for 。！？ tokens on essay rows")
    ap.add_argument("--essay-eos-weight", type=float, default=1.0,
                    help="loss multiplier for EOS on essay rows")
    ap.add_argument("--dpo", action="store_true",
                    help="train on (prompt, chosen, rejected) pairs with DPO instead of CE")
    ap.add_argument("--dpo-beta", type=float, default=0.1)
    ap.add_argument("--dpo-sft-weight", type=float, default=0.1,
                    help="RPO-style CE anchor on chosen responses")
    ap.add_argument("--dpo-eos-weight", type=float, default=1.0,
                    help="multiply EOS logp by this factor in the DPO log-ratio")
    ap.add_argument("--dpo-replay", type=float, default=0.2,
                    help="fraction of the batch filled with CE rows from --replay-data")
    ap.add_argument("--replay-data", default="",
                    help="SFT rows for the CE replay term when --dpo is set")
    args = ap.parse_args()

    cfg, vocab, flat = read_checkpoint(args.init)
    if args.alibi:
        cfg = dict(cfg, alibi=True)
        print("alibi=True (learned absolute positions are not used)")
    enc = Encoder(vocab)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PREFIX.format(**persona)

    if args.dpo:
        run_dpo(args, cfg, vocab, flat, enc, prefix)
        return

    rows = load_rows(args.data)
    by_cat = {}
    for i, row in enumerate(rows):
        by_cat.setdefault(row.get("category", "default"), []).append(i)
    cats = sorted(by_cat)
    print(f"dialogs={len(rows)} categories={len(cats)} vocab={cfg['vocab_size']} device={args.device}")

    cat_weights = None
    if args.category_weights:
        raw = json.loads(args.category_weights)
        unknown = set(raw) - set(cats)
        if unknown:
            raise SystemExit(f"category_weights has unknown categories: {sorted(unknown)}")
        cat_weights = [float(raw.get(c, 0.0)) for c in cats]
        if sum(cat_weights) <= 0:
            raise SystemExit("category_weights must have a positive total")
        print("category_weights=" + json.dumps({c: w for c, w in zip(cats, cat_weights)}))

    if args.essay_punct_weight != 1.0 or args.essay_eos_weight != 1.0:
        print(f"essay_punct_weight={args.essay_punct_weight} essay_eos_weight={args.essay_eos_weight} "
              f"repeat_unlikelihood_weight={args.repeat_unlikelihood_weight}")
    encoded = [encode_row(r, enc, prefix) for r in rows]
    if args.max_seq > 0:
        # 长作文的 T^2 注意力会把显存吃满；按需截断并如实记录比例。
        truncated = 0
        for i, (ids, m, aux) in enumerate(encoded):
            if len(ids) > args.max_seq:
                encoded[i] = (ids[:args.max_seq - 1] + [EOS], m[:args.max_seq - 1] + [True],
                              aux[:args.max_seq - 1] + [False])
                truncated += 1
        print(f"max_seq_truncation={args.max_seq} truncated_rows={truncated}/{len(encoded)}")
    lengths = [len(e[0]) for e in encoded]
    print(f"max_seq={max(lengths)} mean_seq={sum(lengths)/len(lengths):.1f}")

    model = GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.grad_checkpoint = args.grad_checkpointing
    if args.tie_weights:
        # nn.Linear(d, v).weight and nn.Embedding(v, d).weight are both [v, d].
        # Sharing the Parameter makes Adam and flat() see it once; the export
        # still writes a standard checkpoint with head == token.
        model.head.weight = model.token.weight
        print("tie_weights=True (head.weight is token.weight)")
    if args.train_last_blocks >= 0:
        for param in model.parameters():
            param.requires_grad_(False)
        keep_blocks = model.blocks[-args.train_last_blocks:] if args.train_last_blocks > 0 else []
        for block in keep_blocks:
            for param in block.parameters():
                param.requires_grad_(True)
        for param in (model.final_gamma, model.final_beta):
            param.requires_grad_(True)
        for param in model.head.parameters():
            param.requires_grad_(True)
        trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
        total = sum(p.numel() for p in model.parameters())
        print(f"train_last_blocks={args.train_last_blocks} trainable={trainable}/{total}")
    opt = torch.optim.Adam(model.parameters(), lr=args.lr, betas=(0.9, 0.999), eps=1e-8)
    anchor_model = None
    if args.kl_anchor_weight > 0:
        if not args.kl_anchor_model:
            raise SystemExit("--kl-anchor-weight requires --kl-anchor-model")
        anchor_cfg, anchor_vocab, anchor_flat = read_checkpoint(args.kl_anchor_model)
        if anchor_vocab != vocab:
            raise SystemExit("KL anchor vocabulary differs from --init")
        anchor_model = GPT(anchor_cfg).to(args.device)
        anchor_model.load_flat(anchor_flat)
        anchor_model.eval()
        for param in anchor_model.parameters():
            param.requires_grad_(False)
        print(f"kl_anchor={args.kl_anchor_model} weight={args.kl_anchor_weight} "
              f"skip_prefixes={args.kl_anchor_skip_prefixes}")
    rng = random.Random(args.seed)

    def sample_batch():
        if args.sampler == "rows":
            return [rng.randrange(len(rows)) for _ in range(args.batch)]
        chosen = []
        for _ in range(args.batch):
            cat = (rng.choices(cats, weights=cat_weights, k=1)[0] if cat_weights
                   else cats[rng.randrange(len(cats))])
            chosen.append(by_cat[cat][rng.randrange(len(by_cat[cat]))])
        return chosen

    started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    start = time.time()
    running = 0.0
    running_ul = 0.0
    running_ulng = 0.0
    running_kl = 0.0
    last_loss = None
    Path(args.out + ".meta.json").write_text(json.dumps({
        "description": "torch_train pilot", "init": args.init, "data": args.data,
        "steps": args.steps, "batch": args.batch, "lr": args.lr,
        "repeat_unlikelihood_weight": args.repeat_unlikelihood_weight,
        "repeat_window": args.repeat_window, "repeat_categories": args.repeat_categories,
        "ngram_unlikelihood_weight": args.ngram_unlikelihood_weight,
        "ngram_size": args.ngram_size, "ngram_window": args.ngram_window,
        "essay_punct_weight": args.essay_punct_weight, "essay_eos_weight": args.essay_eos_weight,
        "grad_checkpointing": args.grad_checkpointing,
        "kl_anchor_model": args.kl_anchor_model,
        "kl_anchor_weight": args.kl_anchor_weight,
        "train_last_blocks": args.train_last_blocks,
        "started_at": started_at, "deployment": False,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # 统一语料里作文最长 1,772 字符，注意力是 O(T^2)：固定 batch 会 OOM。
    # 每步按 batch*T^2 的预算裁剪，长样本自动降 batch，短样本仍用满目标 batch。
    attention_budget = args.attention_budget

    for step in range(1, args.steps + 1):
        batch = sample_batch()
        span = max(len(encoded[i][0]) for i in batch)
        while len(batch) > 1 and len(batch) * span * span > attention_budget:
            batch.pop()
        seqs = [encoded[i] for i in batch]
        t = max(len(s[0]) for s in seqs)
        ids = torch.full((len(seqs), t), EOS, dtype=torch.long, device=args.device)
        mask = torch.zeros((len(seqs), t), dtype=torch.bool, device=args.device)
        auxm = torch.zeros((len(seqs), t), dtype=torch.bool, device=args.device)
        for k, (seq, m, a) in enumerate(seqs):
            ids[k, :len(seq)] = torch.tensor(seq, device=args.device)
            mask[k, :len(m)] = torch.tensor(m, device=args.device)
            auxm[k, :len(a)] = torch.tensor(a, device=args.device)
        inp, tgt, msk, aux_t = ids[:, :-1], ids[:, 1:], mask[:, 1:], auxm[:, 1:]
        logits = model(inp)
        token_loss = F.cross_entropy(logits.reshape(-1, cfg["vocab_size"]), tgt.reshape(-1), reduction="none")
        tl = token_loss.reshape(len(seqs), -1)
        flat_msk = msk.reshape(len(seqs), -1)
        tl_loss = tl
        if args.essay_punct_weight != 1.0 or args.essay_eos_weight != 1.0:
            prefixes = tuple(x.strip() for x in args.repeat_categories.split(",") if x.strip())
            essay_rows = torch.tensor(
                [str(rows[i].get("category", "")).startswith(prefixes) for i in batch],
                dtype=torch.bool, device=args.device)
            if essay_rows.any():
                row_mask = essay_rows.unsqueeze(1) & flat_msk
                weights = torch.ones_like(tgt, dtype=tl.dtype)
                punct_ids = [enc.ids[c] for c in "。！？" if c in enc.ids]
                if punct_ids:
                    is_punct = torch.isin(tgt, torch.tensor(punct_ids, device=args.device))
                    weights = weights + (args.essay_punct_weight - 1) * (is_punct & row_mask).float()
                is_eos = (tgt == EOS) & row_mask
                weights = weights + (args.essay_eos_weight - 1) * is_eos.float()
                tl_loss = tl * weights
        if args.answer_aux_weight > 0:
            base = (tl_loss * flat_msk).sum(dim=1) / flat_msk.sum(dim=1).clamp(min=1)
            flat_aux = aux_t.reshape(len(seqs), -1)
            acount = flat_aux.sum(dim=1)
            answer = (tl_loss * flat_aux).sum(dim=1) / acount.clamp(min=1)
            w = args.answer_aux_weight * (acount > 0).float()
            loss = ((base + w * answer) / (1 + w)).mean()
        elif args.loss_normalization == "sample":
            loss = ((tl_loss * flat_msk).sum(dim=1) / flat_msk.sum(dim=1).clamp(min=1)).mean()
        else:
            loss = (tl_loss * flat_msk).sum() / flat_msk.sum()
        kl_value = 0.0
        if anchor_model is not None:
            prefixes = tuple(x.strip() for x in args.kl_anchor_skip_prefixes.split(",") if x.strip())
            anchor_rows = torch.tensor(
                [not str(rows[i].get("category", "")).startswith(prefixes) for i in batch],
                dtype=torch.bool, device=args.device)
            kl_mask = flat_msk & anchor_rows.unsqueeze(1)
            if kl_mask.any():
                with torch.no_grad():
                    base_logits = anchor_model(inp)
                    log_p_base = F.log_softmax(base_logits, dim=-1)
                    p_base = log_p_base.exp()
                log_p_student = F.log_softmax(logits, dim=-1)
                kl = (p_base * (log_p_base - log_p_student)).sum(dim=-1)
                kl_loss = (kl * kl_mask).sum() / kl_mask.sum().clamp(min=1)
                loss = loss + args.kl_anchor_weight * kl_loss
                kl_value = kl_loss.item()
        ul_value = 0.0
        ulng_value = 0.0
        if args.repeat_unlikelihood_weight > 0 or args.ngram_unlikelihood_weight > 0:
            prefixes = tuple(x.strip() for x in args.repeat_categories.split(",") if x.strip())
            essay_rows = torch.tensor(
                [str(rows[i].get("category", "")).startswith(prefixes) for i in batch],
                dtype=torch.bool, device=args.device)
            if essay_rows.any():
                p = torch.exp(-tl).clamp(max=1 - 1e-6)
                if args.repeat_unlikelihood_weight > 0:
                    rep = torch.zeros_like(tgt, dtype=torch.bool)
                    for d in range(1, min(args.repeat_window, tgt.size(1) - 1) + 1):
                        rep[:, d:] |= tgt[:, d:] == tgt[:, :-d]
                    rep &= flat_msk & essay_rows.unsqueeze(1)
                    if rep.any():
                        ul = -(torch.log1p(-p) * rep).sum() / rep.sum()
                        loss = loss + args.repeat_unlikelihood_weight * ul
                        ul_value = ul.item()
                if args.ngram_unlikelihood_weight > 0 and args.ngram_size > 1:
                    n = args.ngram_size
                    t = tgt.size(1)
                    rep_ng = torch.zeros_like(tgt, dtype=torch.bool)
                    for d in range(1, min(args.ngram_window, t - n) + 1):
                        shifted = torch.cat(
                            [torch.zeros((tgt.size(0), d), dtype=tgt.dtype, device=tgt.device),
                             tgt[:, :-d]], dim=1)
                        hit = torch.ones((tgt.size(0), t - n + 1), dtype=torch.bool,
                                         device=tgt.device)
                        for k in range(n):
                            hit &= tgt[:, n - 1 - k:t - k] == shifted[:, n - 1 - k:t - k]
                        rep_ng[:, n - 1:] |= hit
                    rep_ng &= flat_msk & essay_rows.unsqueeze(1)
                    if rep_ng.any():
                        ul_ng = -(torch.log1p(-p) * rep_ng).sum() / rep_ng.sum()
                        loss = loss + args.ngram_unlikelihood_weight * ul_ng
                        ulng_value = ul_ng.item()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        last_loss = loss.item()
        running += loss.item()
        running_ul += ul_value
        running_ulng += ulng_value
        running_kl += kl_value
        if step % args.log_every == 0:
            extra = ""
            if args.repeat_unlikelihood_weight > 0:
                extra += f" ul={running_ul/args.log_every:.4f}"
            if args.ngram_unlikelihood_weight > 0:
                extra += f" ulng={running_ulng/args.log_every:.4f}"
            if anchor_model is not None:
                extra += f" kl={running_kl/args.log_every:.4f}"
            print(f"step={step} loss={running/args.log_every:.4f}{extra} elapsed={time.time()-start:.1f}s")
            running = 0.0
            running_ul = 0.0
            running_ulng = 0.0
            running_kl = 0.0
        if args.save_every and step % args.save_every == 0:
            write_checkpoint(f"{args.out}.step{step}.json", cfg, vocab, model.flat())

    write_checkpoint(args.out, cfg, vocab, model.flat())
    finished_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    Path(args.out + ".meta.json").write_text(json.dumps({
        "description": "torch_train pilot", "init": args.init, "data": args.data,
        "steps": args.steps, "batch": args.batch, "lr": args.lr,
        "repeat_unlikelihood_weight": args.repeat_unlikelihood_weight,
        "repeat_window": args.repeat_window, "repeat_categories": args.repeat_categories,
        "ngram_unlikelihood_weight": args.ngram_unlikelihood_weight,
        "ngram_size": args.ngram_size, "ngram_window": args.ngram_window,
        "essay_punct_weight": args.essay_punct_weight, "essay_eos_weight": args.essay_eos_weight,
        "started_at": started_at, "finished_at": finished_at,
        "final_loss": last_loss, "deployment": False,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"saved={args.out} elapsed={time.time()-start:.1f}s")
    print(f"finished_at={finished_at}")


if __name__ == "__main__":
    main()
