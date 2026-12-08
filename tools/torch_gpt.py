#!/usr/bin/env python3
"""TinyGPT 的 PyTorch 复刻：读写 Go 版 checkpoint，并在 GPU 上训练。

参数布局与 internal/model/gpt.go 的 NewGPT 完全一致，扁平顺序为：

    token(V*D), position(C*D),
    每层 [q(D*D), k(D*D), v(D*D), out(D*D), fc(D*4D), proj(4D*D),
          gamma1(D), beta1(D), gamma2(D), beta2(D)],
    finalGamma(D), finalBeta(D), head(D*V)

矩阵按行主序展平，w[i][j] 表示输入维 i、输出维 j（与 autograd.Linear 一致）。

用法：
    python torch_gpt.py --check <checkpoint> --prompt "问：...\\n答："   # 前向 + 贪心生成
    python torch_gpt.py --selftest <checkpoint>                          # 与 Go 输出对照
"""

import argparse
import json
import math

import torch
import torch.nn as nn
import torch.nn.functional as F
import torch.utils.checkpoint as cp

BOS, EOS = 0, 1
LN_EPS = 1e-5


def alibi_slopes(heads):
    """Port of model.ALiBiSlopes; identical slopes are required for Go parity."""
    power = 1
    while power <= heads // 2:
        power *= 2

    def powers(n):
        start = 2 ** (-(2 ** -(math.log2(n) - 3)))
        return [start ** (i + 1) for i in range(n)]

    result = powers(power)
    if power != heads:
        extra = powers(2 * power)
        i = 0
        while len(result) < heads:
            result.append(extra[i])
            i += 2
    return result


def read_checkpoint(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return data["config"], data["vocabulary"], data["weights"]


def checkpoint_version(cfg, byte_fallback=False):
    """与 training.CheckpointBytes 的版本规则一致：1 默认 / 2 字节回退 / 3 ALiBi / 4 GELU。"""
    version = 1
    if byte_fallback:
        version = 2
    if cfg.get("alibi"):
        version = 3
    if cfg.get("gelu"):
        version = 4
    return version


def write_checkpoint(path, cfg, vocab, weights, byte_fallback=False):
    payload = {
        "version": checkpoint_version(cfg, byte_fallback),
        "config": cfg,
        "vocabulary": vocab,
        "weights": weights,
    }
    if byte_fallback:
        payload["byte_fallback"] = True
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)


class Block(nn.Module):
    def __init__(self, d, heads, gelu):
        super().__init__()
        self.heads = heads
        self.width = d // heads
        self.scale = 1.0 / math.sqrt(self.width)
        self.q = nn.Linear(d, d, bias=False)
        self.k = nn.Linear(d, d, bias=False)
        self.v = nn.Linear(d, d, bias=False)
        self.out = nn.Linear(d, d, bias=False)
        self.fc = nn.Linear(d, 4 * d, bias=False)
        self.proj = nn.Linear(4 * d, d, bias=False)
        self.gamma1 = nn.Parameter(torch.ones(d))
        self.beta1 = nn.Parameter(torch.zeros(d))
        self.gamma2 = nn.Parameter(torch.ones(d))
        self.beta2 = nn.Parameter(torch.zeros(d))
        self.gelu = gelu

    def forward(self, x, mask):
        b, t, d = x.shape
        h = F.layer_norm(x, (d,), self.gamma1, self.beta1, LN_EPS)
        q, k, v = self.q(h), self.k(h), self.v(h)
        # Go 按连续特征段切头；SDPA 需要 (B, heads, T, width)。
        q = q.view(b, t, self.heads, self.width).transpose(1, 2)
        k = k.view(b, t, self.heads, self.width).transpose(1, 2)
        v = v.view(b, t, self.heads, self.width).transpose(1, 2)
        a = F.scaled_dot_product_attention(q, k, v, attn_mask=mask, scale=self.scale)
        a = a.transpose(1, 2).reshape(b, t, d)
        x = x + self.out(a)
        h = F.layer_norm(x, (d,), self.gamma2, self.beta2, LN_EPS)
        h = self.fc(h)
        h = F.gelu(h, approximate="none") if self.gelu else F.relu(h)
        return x + self.proj(h)


class GPT(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        d, v = cfg["dim"], cfg["vocab_size"]
        self.token = nn.Embedding(v, d)
        self.position = nn.Embedding(cfg["context"], d)
        self.heads = cfg["heads"]
        self.register_buffer("alibi", torch.tensor(alibi_slopes(self.heads), dtype=torch.float32),
                             persistent=False)
        self.blocks = nn.ModuleList(
            [Block(d, cfg["heads"], cfg.get("gelu", False)) for _ in range(cfg["layers"])]
        )
        self.final_gamma = nn.Parameter(torch.ones(d))
        self.final_beta = nn.Parameter(torch.zeros(d))
        self.head = nn.Linear(d, v, bias=False)
        # 训练长序列时逐块重算激活：ALiBi 的 (B,H,T,T) 掩码让 SDPA 走 math
        # 后端，每层分数都留到反传，8k 序列在 18 层下会超 80 GB。
        self.grad_checkpoint = False

    def forward(self, ids, positions=None, pad_mask=None):
        b, t = ids.shape
        d = self.cfg["dim"]
        pos = positions if positions is not None else torch.arange(t, device=ids.device)[None].expand(b, t)
        x = self.token(ids)
        if not self.cfg.get("alibi", False):
            x = x + self.position(pos)
        mask = torch.triu(torch.full((t, t), float("-inf"), device=ids.device, dtype=x.dtype), 1)
        if pad_mask is not None:
            mask = mask[None, None] + torch.where(
                pad_mask[:, None, None, :], torch.zeros((), device=ids.device, dtype=x.dtype),
                torch.full((), float("-inf"), device=ids.device, dtype=x.dtype))
        if self.cfg.get("alibi", False):
            # Same formula as autograd.FusedCausalAttention: score -= slope * (i - j).
            distances = (pos[:, :, None] - pos[:, None, :]).clamp(min=0).to(x.dtype)
            bias = -self.alibi.view(1, self.heads, 1, 1) * distances.unsqueeze(1)
            mask = mask + bias
        for block in self.blocks:
            if self.grad_checkpoint and self.training:
                x = cp.checkpoint(block, x, mask, use_reentrant=False)
            else:
                x = block(x, mask)
        x = F.layer_norm(x, (d,), self.final_gamma, self.final_beta, LN_EPS)
        return self.head(x)

    def forward_last(self, ids, positions=None, pad_mask=None):
        """Only the last position's logits; same math as forward(...)[:, -1].

        Decoding needs one row, but computing the head over every position
        makes each step allocate a (B, T, vocab) tensor, which fragments the
        caching allocator badly during long generations.
        """
        b, t = ids.shape
        d = self.cfg["dim"]
        pos = positions if positions is not None else torch.arange(t, device=ids.device)[None].expand(b, t)
        x = self.token(ids)
        if not self.cfg.get("alibi", False):
            x = x + self.position(pos)
        mask = torch.triu(torch.full((t, t), float("-inf"), device=ids.device, dtype=x.dtype), 1)
        if pad_mask is not None:
            mask = mask[None, None] + torch.where(
                pad_mask[:, None, None, :], torch.zeros((), device=ids.device, dtype=x.dtype),
                torch.full((), float("-inf"), device=ids.device, dtype=x.dtype))
        if self.cfg.get("alibi", False):
            # Same formula as autograd.FusedCausalAttention: score -= slope * (i - j).
            distances = (pos[:, :, None] - pos[:, None, :]).clamp(min=0).to(x.dtype)
            bias = -self.alibi.view(1, self.heads, 1, 1) * distances.unsqueeze(1)
            mask = mask + bias
        for block in self.blocks:
            x = block(x, mask)
        x = F.layer_norm(x[:, -1], (d,), self.final_gamma, self.final_beta, LN_EPS)
        return self.head(x)

    # ---- 与 Go checkpoint 互转 ----
    def load_flat(self, flat):
        cfg = self.cfg
        d, v = cfg["dim"], cfg["vocab_size"]
        off = 0

        def take(rows, cols):
            nonlocal off
            n = rows * cols
            block = flat[off:off + n]
            off += n
            return torch.tensor(block, dtype=torch.float32).reshape(rows, cols)

        def put(linear, tensor):
            # Go 的布局是 [输入维][输出维]；nn.Linear.weight 是 [输出维][输入维]。
            linear.weight.data.copy_(tensor.t())

        def put_vec(param, tensor):
            param.data.copy_(tensor[0])

        self.token.weight.data.copy_(take(v, d))
        self.position.weight.data.copy_(take(cfg["context"], d))
        for blk in self.blocks:
            put(blk.q, take(d, d))
            put(blk.k, take(d, d))
            put(blk.v, take(d, d))
            put(blk.out, take(d, d))
            put(blk.fc, take(d, 4 * d))
            put(blk.proj, take(4 * d, d))
            put_vec(blk.gamma1, take(1, d))
            put_vec(blk.beta1, take(1, d))
            put_vec(blk.gamma2, take(1, d))
            put_vec(blk.beta2, take(1, d))
        put_vec(self.final_gamma, take(1, d))
        put_vec(self.final_beta, take(1, d))
        put(self.head, take(d, v))
        assert off == len(flat), f"weight count mismatch: consumed {off} of {len(flat)}"

    def flat(self):
        cfg = self.cfg
        d, v = cfg["dim"], cfg["vocab_size"]
        out = []

        def push(t):
            out.extend(t.detach().float().cpu().reshape(-1).tolist())

        def push_linear(linear):
            push(linear.weight.t())

        push(self.token.weight)
        push(self.position.weight)
        for blk in self.blocks:
            push_linear(blk.q)
            push_linear(blk.k)
            push_linear(blk.v)
            push_linear(blk.out)
            push_linear(blk.fc)
            push_linear(blk.proj)
            push(blk.gamma1)
            push(blk.beta1)
            push(blk.gamma2)
            push(blk.beta2)
        push(self.final_gamma)
        push(self.final_beta)
        push_linear(self.head)
        return out


class Encoder:
    """字符级分词：BOS=0, EOS=1，其余按词表顺序 +2。"""

    def __init__(self, vocabulary):
        self.chars = list(vocabulary)
        self.ids = {c: i + 2 for i, c in enumerate(self.chars)}

    def encode(self, text):
        return [self.ids[c] for c in text]

    def decode(self, ids):
        return "".join(self.chars[i - 2] if i >= 2 else "" for i in ids)

    def size(self):
        return len(self.chars) + 2


@torch.no_grad()
def generate(model, enc, prompt_ids, limit, stop_ids, device,
             repetition_penalty=0.0, no_repeat_ngram=0, penalty_window=64):
    ids = list(prompt_ids)
    produced = []
    for _ in range(limit):
        x = torch.tensor([ids], device=device)
        logits = model.forward_last(x)[0]
        if repetition_penalty > 1.0 and produced:
            for tok in set(produced[-penalty_window:]):
                logits[tok] = logits[tok] / repetition_penalty if logits[tok] > 0 \
                    else logits[tok] * repetition_penalty
        if no_repeat_ngram > 0 and len(produced) >= no_repeat_ngram - 1:
            tail = tuple(produced[-(no_repeat_ngram - 1):])
            for j in range(len(produced) - no_repeat_ngram + 1):
                if tuple(produced[j:j + no_repeat_ngram - 1]) == tail:
                    logits[produced[j + no_repeat_ngram - 1]] = float("-inf")
        nxt = int(torch.argmax(logits).item())
        if nxt == EOS or nxt in stop_ids:
            break
        produced.append(nxt)
        ids.append(nxt)
    return ids


@torch.no_grad()
def generate_batch(model, enc, prompts, limit, stop_ids, device, batch_size=32,
                   repetition_penalty=0.0, no_repeat_ngram=0, penalty_window=64,
                   temperature=0.0, top_p=0.0, return_stop=False):
    """Decode for a list of prompts; left-padded, positions from the mask.

    Greedy by default. temperature > 0 switches to per-row sampling (with
    optional nucleus top_p), used to collect on-policy DPO negatives.
    return_stop also reports whether each row ended on EOS/stop_ids rather
    than hitting the token limit.
    """
    penalise = repetition_penalty > 1.0 or no_repeat_ngram > 0
    per_row = penalise or temperature > 0
    results, all_stops = [], []
    for start in range(0, len(prompts), batch_size):
        chunk = prompts[start:start + batch_size]
        b = len(chunk)
        t = max(len(p) for p in chunk)
        ids = torch.full((b, t), EOS, dtype=torch.long, device=device)
        pad = torch.zeros((b, t), dtype=torch.bool, device=device)
        seqs = []
        for i, p in enumerate(chunk):
            ids[i, t - len(p):] = torch.tensor(p, device=device)
            pad[i, t - len(p):] = True
            seqs.append(list(p))
        finished = [False] * b
        stopped = [False] * b
        for _ in range(limit):
            pos = (torch.cumsum(pad.long(), dim=1) - 1).clamp(min=0)
            logits = model.forward_last(ids, positions=pos, pad_mask=pad)
            if all(finished):
                break
            col = []
            if temperature > 0 and not penalise:
                # Vectorized sampling: one multinomial for the whole batch.
                scaled = logits / max(temperature, 1e-6)
                if 0 < top_p < 1:
                    ordered, order = torch.sort(scaled, dim=-1, descending=True)
                    probs = torch.softmax(ordered, dim=-1)
                    cum = torch.cumsum(probs, dim=-1)
                    drop = cum > top_p
                    drop[:, 1:] = drop[:, :-1].clone()
                    drop[:, 0] = False
                    ordered = ordered.masked_fill(drop, float("-inf"))
                    scaled = torch.full_like(scaled, float("-inf")).scatter(1, order, ordered)
                probs = torch.softmax(scaled, dim=-1)
                nxt = torch.multinomial(probs, 1).squeeze(1).tolist()
                for i, n in enumerate(nxt):
                    if finished[i] or n == EOS or n in stop_ids:
                        finished[i] = True
                        stopped[i] = True
                        col.append(EOS)
                    else:
                        seqs[i].append(n)
                        col.append(n)
            elif per_row:
                for i in range(b):
                    if finished[i]:
                        col.append(EOS)
                        continue
                    produced = seqs[i][len(chunk[i]):]
                    row = logits[i]
                    if repetition_penalty > 1.0 and produced:
                        for tok in set(produced[-penalty_window:]):
                            row[tok] = row[tok] / repetition_penalty if row[tok] > 0 \
                                else row[tok] * repetition_penalty
                    if no_repeat_ngram > 0 and len(produced) >= no_repeat_ngram - 1:
                        tail = tuple(produced[-(no_repeat_ngram - 1):])
                        for j in range(len(produced) - no_repeat_ngram + 1):
                            if tuple(produced[j:j + no_repeat_ngram - 1]) == tail:
                                row[produced[j + no_repeat_ngram - 1]] = float("-inf")
                    if temperature > 0:
                        row = row / max(temperature, 1e-6)
                        if 0 < top_p < 1:
                            ordered, order = torch.sort(row, descending=True)
                            probs = torch.softmax(ordered, dim=-1)
                            cum = torch.cumsum(probs, dim=-1)
                            drop = cum > top_p
                            drop[1:] = drop[:-1].clone()
                            drop[0] = False
                            ordered = ordered.masked_fill(drop, float("-inf"))
                            row = torch.full_like(row, float("-inf")).scatter(0, order, ordered)
                        probs = torch.softmax(row, dim=-1)
                        n = int(torch.multinomial(probs, 1).item())
                    else:
                        n = int(torch.argmax(row).item())
                    if n == EOS or n in stop_ids:
                        finished[i] = True
                        stopped[i] = True
                        col.append(EOS)
                    else:
                        seqs[i].append(n)
                        col.append(n)
            else:
                nxt = torch.argmax(logits, dim=-1).tolist()
                for i, n in enumerate(nxt):
                    if finished[i] or n == EOS or n in stop_ids:
                        finished[i] = True
                        stopped[i] = True
                        col.append(EOS)
                    else:
                        seqs[i].append(n)
                        col.append(n)
            ids = torch.cat([ids, torch.tensor(col, device=device).view(b, 1)], dim=1)
            pad = torch.cat([pad, torch.ones((b, 1), dtype=torch.bool, device=device)], dim=1)
        results.extend(seqs)
        all_stops.extend(stopped)
    if return_stop:
        return results, all_stops
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", required=True)
    ap.add_argument("--prompt", default="")
    ap.add_argument("--tokens", type=int, default=32)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--persona", default="")
    args = ap.parse_args()

    cfg, vocab, flat = read_checkpoint(args.check)
    model = GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    enc = Encoder(vocab)
    print(f"params={sum(p.numel() for p in model.parameters())} vocab={cfg['vocab_size']} device={args.device}")
    if args.prompt:
        ids = [BOS] + enc.encode(args.prompt)
        newline = enc.ids.get("\n", -1)
        out = generate(model, enc, ids, args.tokens, {newline}, args.device)
        print("PROMPT:", args.prompt)
        print("OUTPUT:", enc.decode(out[len(ids):]))


if __name__ == "__main__":
    main()
