#!/usr/bin/env python3
"""L0 pointer readout：冻结原始 L0 检查点，用 BIO 头定位事实里的实体。

T0.1 `X比Y大。这句话里比较的是哪两个？`：两个 span。
T0.2 `X比Y大。谁更大？`：主语 X 的一个 span。
训练用 train，评测 dev-same / dev-new（全新实体）。
"""

import argparse
import json
import sys
from pathlib import Path

import torch
import torch.nn as nn

sys.path.insert(0, "tools")
from torch_gpt import BOS, Encoder, GPT, read_checkpoint
from torch_train import PREFIX

LABELS = {"O": 0, "B": 1, "I": 2}


def load_model(path, device):
    cfg, vocab, flat = read_checkpoint(path)
    enc = Encoder(vocab)
    model = GPT(cfg).to(device)
    model.load_flat(flat)
    model.eval()
    captured = {}

    def hook(_module, inputs):
        captured["h"] = inputs[0].detach()

    model.head.register_forward_pre_hook(hook)
    model._captured = captured
    return model, enc


def build_case(row, task, persona, enc, model, device):
    question = row["question"]
    fields = row["group"].split("-")
    a, b = fields[-2], fields[-1]
    x, y = a + "球", b + "球"
    xs, ys = question.find(x), question.find(y)
    if xs < 0 or ys < 0:
        raise ValueError(f"entity missing: {question}")
    prefix = PREFIX.format(**persona)
    prompt = prefix + "问：" + question + "\n" + "答："
    ids = [BOS] + enc.encode(prompt)
    with torch.no_grad():
        model(torch.tensor([ids], device=device))
    h = model._captured["h"][0]
    start = 1 + len(prefix) + len("问：")
    end = start + len(question)
    labels = [LABELS["O"]] * (end - start)

    def mark(pos, name):
        s = pos
        e = pos + len(enc.encode(name)) - 1
        for i in range(s, e + 1):
            labels[i] = LABELS["B"] if i == s else LABELS["I"]

    if task == "t01":
        mark(xs, x)
        mark(ys, y)
        spans = None
    else:
        mark(xs, x)
        spans = None
    return {
        "h_src": h[start:end],
        "h_q": h[-1],
        "labels": torch.tensor(labels, device=device),
        "start": start,
        "question": question,
        "answer": row["answer"],
        "task": task,
    }


class BioHead(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(2 * d, 64), nn.ReLU(), nn.Linear(64, 3))

    def forward(self, h_src, h_q):
        return self.net(torch.cat([h_src, h_q[None].expand(h_src.shape[0], -1)], dim=-1))


def decode_spans(pred, n):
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


def train_head(cases, d, device, epochs=300, lr=1e-3):
    head = BioHead(d).to(device)
    opt = torch.optim.Adam(head.parameters(), lr=lr)
    counts = torch.bincount(torch.cat([c["labels"] for c in cases]), minlength=3).float()
    weights = (counts.sum() / (3 * counts.clamp_min(1))).to(device)
    lossf = nn.CrossEntropyLoss(weight=weights)
    loss = None
    for _ in range(epochs):
        opt.zero_grad()
        total = 0.0
        for c in cases:
            pred = head(c["h_src"], c["h_q"])
            total = total + lossf(pred, c["labels"].long())
        loss = total / len(cases)
        loss.backward()
        opt.step()
    return head, float(loss.detach())


def eval_cases(head, cases, task):
    exact = total = 0
    for c in cases:
        with torch.no_grad():
            pred = head(c["h_src"], c["h_q"]).argmax(-1)
        spans = decode_spans(pred, c["h_src"].shape[0])
        q = c["question"]
        got = ""
        if task == "t01":
            names = []
            for s, e in spans:
                names.append(q[s:e + 1])
            got = "和".join(names)
        elif spans:
            s, e = spans[0]
            got = q[s:e + 1]
        total += 1
        exact += int(got == c["answer"])
    return {"exact": exact, "n": total}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--persona", default="data/persona/rabbit.json")
    ap.add_argument("--out", default="out/pointer-l0/result.json")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = ap.parse_args()
    device = torch.device(args.device)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    model, enc = load_model(args.model, device)
    root = Path(args.data)
    files = {
        "t01": {"train": root / "t01-train.jsonl", "dev-same": root / "t01-dev-same.jsonl", "dev-new": root / "t01-dev-new.jsonl"},
        "t02": {"train": root / "t02-train.jsonl", "dev-same": root / "t02-dev-same.jsonl", "dev-new": root / "t02-dev-new.jsonl"},
    }
    result = {"model": args.model, "data": args.data, "device": args.device, "tasks": {}}
    for task, paths in files.items():
        cases = {split: [build_case(json.loads(l), task, persona, enc, model, device)
                         for l in p.read_text(encoding="utf-8").splitlines()]
                 for split, p in paths.items()}
        head, loss = train_head(cases["train"], model.cfg["dim"], device)
        result["tasks"][task] = {
            "train_loss": loss,
            "train": eval_cases(head, cases["train"], task),
            "dev-same": eval_cases(head, cases["dev-same"], task),
            "dev-new": eval_cases(head, cases["dev-new"], task),
        }
        print(task, result["tasks"][task], flush=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
