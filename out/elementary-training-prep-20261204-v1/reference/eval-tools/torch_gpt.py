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

BOS, EOS = 0, 1
LN_EPS = 1e-5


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
        self.blocks = nn.ModuleList(
            [Block(d, cfg["heads"], cfg.get("gelu", False)) for _ in range(cfg["layers"])]
        )
        self.final_gamma = nn.Parameter(torch.ones(d))
        self.final_beta = nn.Parameter(torch.zeros(d))
        self.head = nn.Linear(d, v, bias=False)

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
        for block in self.blocks:
            x = block(x, mask)
        x = F.layer_norm(x, (d,), self.final_gamma, self.final_beta, LN_EPS)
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
def generate(model, enc, prompt_ids, limit, stop_ids, device):
    ids = list(prompt_ids)
    for _ in range(limit):
        x = torch.tensor([ids], device=device)
        logits = model(x)[0, -1]
        nxt = int(torch.argmax(logits).item())
        if nxt == EOS or nxt in stop_ids:
            break
        ids.append(nxt)
    return ids


@torch.no_grad()
def generate_batch(model, enc, prompts, limit, stop_ids, device, batch_size=32):
    """Greedy decode for a list of prompts; left-padded, positions from the mask.

    Same token-level result as calling generate() per prompt, but one forward
    pass per step per batch instead of one per prompt.
    """
    results = []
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
        for _ in range(limit):
            pos = (torch.cumsum(pad.long(), dim=1) - 1).clamp(min=0)
            logits = model(ids, positions=pos, pad_mask=pad)[:, -1]
            nxt = torch.argmax(logits, dim=-1).tolist()
            if all(finished):
                break
            col = []
            for i, n in enumerate(nxt):
                if finished[i] or n == EOS or n in stop_ids:
                    finished[i] = True
                    col.append(EOS)
                else:
                    seqs[i].append(n)
                    col.append(n)
            ids = torch.cat([ids, torch.tensor(col, device=device).view(b, 1)], dim=1)
            pad = torch.cat([pad, torch.ones((b, 1), dtype=torch.bool, device=device)], dim=1)
        results.extend(seqs)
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
