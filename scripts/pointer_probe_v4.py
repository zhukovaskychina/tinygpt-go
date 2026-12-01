#!/usr/bin/env python3
"""诊断：v4 plain 模型的隐藏态里有没有实体位置。

冻结 LM，取最后一层 LN 后的隐藏态；在 `原文` token 上训练一个 BIO 指针头，
只预测实体起止，不生成名字。对照位置-only 头。

源句有 4 种位置变体：
  0 {e}是一个{t}。
  1 这是一个{t}，{e}。
  2 我们说的{t}是{e}。
  3 {e}，这个{t}。
训练用 0/1，dev-pos 用 2/3；dev-new 用新实体；dev-question 用留出问法。
"""

import argparse
import json
import random
import sys
from pathlib import Path

import torch
import torch.nn as nn

sys.path.insert(0, "tools")
from tgpt_weights import read
from torch_gpt import BOS, Encoder, GPT
from torch_train import PREFIX

VARIANTS = [
    "{e}是一个{t}。",
    "这是一个{t}，{e}。",
    "我们说的{t}是{e}。",
    "{e}，这个{t}。",
    "有一个{t}，{e}。",
    "这个{t}是{e}。",
]
LABELS = {"O": 0, "B": 1, "I": 2}


def load_model(path, device):
    header, weights = read(path)
    cfg = header["config"]
    enc = Encoder(header["vocabulary"])
    model = GPT(cfg).to(device)
    model.load_flat(list(weights))
    model.eval()
    captured = {}

    def hook(_module, inputs):
        captured["h"] = inputs[0].detach()

    model.head.register_forward_pre_hook(hook)
    model._captured = captured
    return model, enc


def split_instruction(question):
    return question.rsplit("\n问题：", 1)[-1]


def source_case(row, variant_id, persona, enc, model, device):
    fact = row["support"][0]
    m = __import__("re").fullmatch(r"(.+)是一个(国家|省份|城市|县区|乡镇)。", fact)
    if not m:
        raise ValueError(f"bad t10 fact: {fact}")
    entity, typ = m.group(1), m.group(2)
    variant = VARIANTS[variant_id].format(e=entity, t=typ)
    instruction = split_instruction(row["question"])
    question = f"原文：{variant}\n问题：{instruction}"
    prefix = PREFIX.format(**persona)
    prefix_ids = [BOS] + enc.encode(prefix) + enc.encode("问：")
    q_ids = enc.encode(question + "\n")
    ids = prefix_ids + q_ids + enc.encode("答：")
    if len(ids) > 4096:
        raise ValueError("prompt too long")
    with torch.no_grad():
        x = torch.tensor([ids], device=device)
        model(x)
    h = model._captured["h"][0]  # [T,D]
    src_start = len(prefix_ids)
    src_prefix = "原文：" + variant
    src_end = src_start + len(enc.encode(src_prefix))
    e_char = len("原文：") + variant.find(entity)
    e_start = src_start + e_char
    e_end = e_start + len(enc.encode(entity)) - 1
    labels = [LABELS["O"]] * (src_end - src_start)
    for i in range(e_start, e_end + 1):
        labels[i - src_start] = LABELS["B"] if i == e_start else LABELS["I"]
    h_src = h[src_start:src_end]
    h_q = h[-1]
    return {
        "h_src": h_src,
        "h_q": h_q,
        "labels": torch.tensor(labels, device=device),
        "entity_span": (e_start - src_start, e_end - src_start),
        "src_len": src_end - src_start,
    }


def build_cases(rows, variant_ids, persona, enc, model, device):
    cases = []
    for row in rows:
        for v in variant_ids:
            cases.append(source_case(row, v, persona, enc, model, device))
    return cases


class BioHead(nn.Module):
    def __init__(self, in_dim):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(in_dim, 64), nn.ReLU(), nn.Linear(64, 3))

    def forward(self, x):
        return self.net(x)


def flatten(cases, position_only=False):
    xs, ys = [], []
    for c in cases:
        n = c["src_len"]
        if position_only:
            pos = torch.arange(n, device=c["h_q"].device, dtype=torch.float32) / max(n - 1, 1)
            x = torch.cat([pos[:, None], c["h_q"][None].expand(n, -1)], dim=-1)
        else:
            x = torch.cat([c["h_src"], c["h_q"][None].expand(n, -1)], dim=-1)
        xs.append(x)
        ys.append(c["labels"])
    return torch.cat(xs), torch.cat(ys)


def train_head(cases, position_only, device, epochs=300):
    x, y = flatten(cases, position_only)
    counts = torch.bincount(y, minlength=3).float()
    w = (counts.sum() / (3 * counts.clamp_min(1))).to(device)
    head = BioHead(x.shape[1]).to(device)
    opt = torch.optim.Adam(head.parameters(), lr=1e-3)
    lossf = nn.CrossEntropyLoss(weight=w)
    for _ in range(epochs):
        opt.zero_grad()
        loss = lossf(head(x), y)
        loss.backward()
        opt.step()
    return head, float(loss)


def decode_spans(pred, src_len):
    spans = []
    start = None
    for i, v in enumerate(pred.tolist()[:src_len]):
        if v == LABELS["B"]:
            if start is not None:
                spans.append((start, i - 1))
            start = i
        elif v == LABELS["I"] and start is not None:
            continue
        else:
            if start is not None:
                spans.append((start, i - 1))
                start = None
    if start is not None:
        spans.append((start, src_len - 1))
    return spans


def evaluate(head, cases):
    exact = token_ok = token_n = 0
    with torch.no_grad():
        for c in cases:
            n = c["src_len"]
            x = torch.cat([c["h_src"], c["h_q"][None].expand(n, -1)], dim=-1)
            pred = head(x).argmax(-1)
            token_ok += int((pred == c["labels"]).sum())
            token_n += n
            spans = decode_spans(pred, n)
            exact += 1 if spans == [c["entity_span"]] else 0
    return {"exact": exact, "n": len(cases), "token_acc": token_ok / max(token_n, 1)}


def evaluate_position(head, cases):
    exact = token_ok = token_n = 0
    with torch.no_grad():
        for c in cases:
            n = c["src_len"]
            pos = torch.arange(n, device=c["h_q"].device, dtype=torch.float32) / max(n - 1, 1)
            x = torch.cat([pos[:, None], c["h_q"][None].expand(n, -1)], dim=-1)
            pred = head(x).argmax(-1)
            token_ok += int((pred == c["labels"]).sum())
            token_n += n
            spans = decode_spans(pred, n)
            exact += 1 if spans == [c["entity_span"]] else 0
    return {"exact": exact, "n": len(cases), "token_acc": token_ok / max(token_n, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--persona", default="data/persona/rabbit.json")
    ap.add_argument("--out", default="out/pointer-probe-v4/result.json")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = ap.parse_args()
    device = torch.device(args.device)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    model, enc = load_model(args.model, device)
    data = Path(args.data)
    rows = {
        "train": [r for r in map(json.loads, (data / "train-all.jsonl").read_text(encoding="utf-8").splitlines()) if r["task"] == "l0-t10"],
        "dev-same": [r for r in map(json.loads, (data / "dev-same-all.jsonl").read_text(encoding="utf-8").splitlines()) if r["task"] == "l0-t10"],
        "dev-new": [r for r in map(json.loads, (data / "dev-new-all.jsonl").read_text(encoding="utf-8").splitlines()) if r["task"] == "l0-t10"],
    }
    train = build_cases(rows["train"], [0, 1], persona, enc, model, device)
    dev_pos = build_cases(rows["train"], [2, 3], persona, enc, model, device)
    dev_new = build_cases(rows["dev-new"], [0, 1, 2, 3], persona, enc, model, device)
    dev_q = build_cases(rows["dev-same"], [0, 1], persona, enc, model, device)
    pointer, loss = train_head(train, False, device)
    pos_head, _ = train_head(train, True, device)
    result = {
        "model": args.model,
        "data": args.data,
        "device": args.device,
        "rows": {k: len(v) for k, v in rows.items()},
        "cases": {k: len(v) for k, v in {"train": train, "dev-pos": dev_pos, "dev-new": dev_new, "dev-question": dev_q}.items()},
        "train_loss": loss,
        "pointer": {
            "train": evaluate(pointer, train),
            "dev-pos": evaluate(pointer, dev_pos),
            "dev-new": evaluate(pointer, dev_new),
            "dev-question": evaluate(pointer, dev_q),
        },
        "position_baseline": {
            "train": evaluate_position(pos_head, train),
            "dev-pos": evaluate_position(pos_head, dev_pos),
            "dev-new": evaluate_position(pos_head, dev_new),
            "dev-question": evaluate_position(pos_head, dev_q),
        },
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
