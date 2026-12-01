#!/usr/bin/env python3
"""联合训练 v4 plain encoder + BIO pointer head（t10 单实体）。

- 输入：原文变体 + 问题 + `答：`
- 取最终 LN 隐藏态；BIO 头对原文 token 出 O/B/I
- 训练位置变体 0/1；dev-pos 用 2/3；dev-new 新实体；dev-question 留出问法
- 与冻结 BIO 头对比
"""

import argparse
import json
import sys
from pathlib import Path

import torch
import torch.nn as nn

sys.path.insert(0, "tools")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tgpt_weights import read
from torch_gpt import BOS, Encoder, GPT
from torch_train import PREFIX
from pointer_probe_v4 import VARIANTS

LABELS = {"O": 0, "B": 1, "I": 2}


def load_model(path, device):
    header, weights = read(path)
    cfg = header["config"]
    enc = Encoder(header["vocabulary"])
    model = GPT(cfg).to(device)
    model.load_flat(list(weights))
    captured = {}

    def hook(_module, inputs):
        captured["h"] = inputs[0]

    model.head.register_forward_pre_hook(hook)
    model._captured = captured
    return model, enc


def build_spec(row, variant_id, persona, enc):
    fact = row["support"][0]
    import re
    m = re.fullmatch(r"(.+)是一个(国家|省份|城市|县区|乡镇)。", fact)
    if not m:
        raise ValueError(f"bad fact: {fact}")
    entity, typ = m.group(1), m.group(2)
    variant = VARIANTS[variant_id].format(e=entity, t=typ)
    instruction = row["question"].rsplit("\n问题：", 1)[-1]
    question = f"原文：{variant}\n问题：{instruction}"
    prefix = PREFIX.format(**persona)
    prefix_ids = [BOS] + enc.encode(prefix) + enc.encode("问：")
    q_ids = enc.encode(question + "\n")
    ids = prefix_ids + q_ids + enc.encode("答：")
    src_start = len(prefix_ids)
    src_end = src_start + len(enc.encode("原文：" + variant))
    e_start = src_start + len("原文：") + variant.find(entity)
    e_end = e_start + len(enc.encode(entity)) - 1
    labels = [LABELS["O"]] * (src_end - src_start)
    for i in range(e_start, e_end + 1):
        labels[i - src_start] = LABELS["B"] if i == e_start else LABELS["I"]
    return {
        "ids": ids,
        "src_start": src_start,
        "src_end": src_end,
        "labels": torch.tensor(labels),
        "entity_span": (e_start - src_start, e_end - src_start),
    }


def build_specs(rows, variants, persona, enc):
    return [build_spec(r, v, persona, enc) for r in rows for v in variants]


class BioHead(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(2 * d, 64), nn.ReLU(), nn.Linear(64, 3))

    def forward(self, h_src, h_q):
        return self.net(torch.cat([h_src, h_q[None].expand(h_src.shape[0], -1)], dim=-1))


def hidden(model, spec, device):
    model._captured.clear()
    model(torch.tensor([spec["ids"]], device=device))
    return model._captured["h"][0]


def exact_spans(pred, n):
    spans = []
    start = None
    for i, v in enumerate(pred.tolist()[:n]):
        if v == 1:
            if start is not None:
                spans.append((start, i - 1))
            start = i
        elif v == 2 and start is not None:
            continue
        else:
            if start is not None:
                spans.append((start, i - 1))
                start = None
    if start is not None:
        spans.append((start, n - 1))
    return spans


def eval_head(model, head, specs, device):
    model.eval()
    exact = token_ok = token_n = 0
    with torch.no_grad():
        for s in specs:
            h = hidden(model, s, device)
            h_src = h[s["src_start"]:s["src_end"]]
            pred = head(h_src, h[-1]).argmax(-1)
            n = s["src_end"] - s["src_start"]
            token_ok += int((pred == s["labels"].to(device)).sum())
            token_n += n
            exact += int(exact_spans(pred, n) == [s["entity_span"]])
    return {"exact": exact, "n": len(specs), "token_acc": token_ok / max(token_n, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--persona", default="data/persona/rabbit.json")
    ap.add_argument("--bio", default="out/pointer-probe-v4/result.json")
    ap.add_argument("--out", default="out/joint-pointer-v4/result.json")
    ap.add_argument("--epochs", type=int, default=120)
    ap.add_argument("--model-lr", type=float, default=1e-4)
    ap.add_argument("--head-lr", type=float, default=1e-3)
    ap.add_argument("--train-positions", default="0,1")
    ap.add_argument("--dev-pos-positions", default="2,3")
    ap.add_argument("--dev-new-positions", default="0,1,2,3")
    ap.add_argument("--dev-question-positions", default="0,1")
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
    def positions(spec):
        return [int(x) for x in spec.split(",")]

    train = build_specs(rows["train"], positions(args.train_positions), persona, enc)
    dev_pos = build_specs(rows["train"], positions(args.dev_pos_positions), persona, enc)
    dev_new = build_specs(rows["dev-new"], positions(args.dev_new_positions), persona, enc)
    dev_q = build_specs(rows["dev-same"], positions(args.dev_question_positions), persona, enc)

    head = BioHead(model.cfg["dim"]).to(device)
    opt = torch.optim.Adam([
        {"params": model.parameters(), "lr": args.model_lr},
        {"params": head.parameters(), "lr": args.head_lr},
    ])
    counts = torch.bincount(torch.cat([s["labels"] for s in train]), minlength=3).float()
    weights = (counts.sum() / (3 * counts.clamp_min(1))).to(device)
    lossf = nn.CrossEntropyLoss(weight=weights)
    model.train()
    for epoch in range(args.epochs):
        opt.zero_grad()
        loss = 0.0
        for s in train:
            h = hidden(model, s, device)
            pred = head(h[s["src_start"]:s["src_end"]], h[-1])
            loss = loss + lossf(pred, s["labels"].to(device))
        loss = loss / len(train)
        loss.backward()
        opt.step()
        if (epoch + 1) % 20 == 0:
            print(f"epoch={epoch+1} loss={float(loss.detach()):.4f}", flush=True)
    result = {
        "model": args.model,
        "data": args.data,
        "device": args.device,
        "epochs": args.epochs,
        "model_lr": args.model_lr,
        "head_lr": args.head_lr,
        "train_loss": float(loss.detach()),
        "joint_bio": {
            "train": eval_head(model, head, train, device),
            "dev-pos": eval_head(model, head, dev_pos, device),
            "dev-new": eval_head(model, head, dev_new, device),
            "dev-question": eval_head(model, head, dev_q, device),
        },
    }
    p = Path(args.bio)
    if p.exists():
        result["bio_baseline"] = json.loads(p.read_text(encoding="utf-8")).get("pointer")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    torch.save({"model": model.state_dict(), "head": head.state_dict()}, out.with_name("model_head.pt"))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
