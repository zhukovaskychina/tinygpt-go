#!/usr/bin/env python3
"""在冻结 v4 plain 隐藏态上训练 start/end pointer head。

指针头输入：原文 token 隐藏态 H_src、问题/决策隐藏态 h_q；
输出：原文中的 start/end 位置，并复制该 span。只做 t10 单实体。

训练用源句位置变体 0/1；dev-pos 用 2/3；dev-new 用新实体；dev-question 用留出问法。
对照：pointer_probe_v4 的 BIO 头。
"""

import argparse
import json
import sys
from pathlib import Path

import torch
import torch.nn as nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pointer_probe_v4 import build_cases, load_model


class SpanPointer(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.ws = nn.Linear(d, d)
        self.we = nn.Linear(d, d)

    def forward(self, h_src, h_q):
        return h_src @ self.ws(h_q), h_src @ self.we(h_q)


def train_head(cases, d, device, epochs=400, lr=1e-3):
    head = SpanPointer(d).to(device)
    opt = torch.optim.Adam(head.parameters(), lr=lr)
    ce = nn.CrossEntropyLoss()
    for _ in range(epochs):
        opt.zero_grad()
        loss = 0.0
        for c in cases:
            s, e = c["entity_span"]
            ss, se = head(c["h_src"], c["h_q"])
            loss = loss + ce(ss[None], torch.tensor([s], device=device))
            loss = loss + ce(se[None], torch.tensor([e], device=device))
        loss = loss / len(cases)
        loss.backward()
        opt.step()
    return head, float(loss.detach())


def eval_head(head, cases):
    exact = start_ok = end_ok = 0
    with torch.no_grad():
        for c in cases:
            ss, se = head(c["h_src"], c["h_q"])
            s, e = int(ss.argmax()), int(se.argmax())
            gs, ge = c["entity_span"]
            exact += int(s == gs and e == ge)
            start_ok += int(s == gs)
            end_ok += int(e == ge)
    return {"exact": exact, "n": len(cases), "start": start_ok, "end": end_ok}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--persona", default="data/persona/rabbit.json")
    ap.add_argument("--bio", default="out/pointer-probe-v4/result.json")
    ap.add_argument("--out", default="out/pointer-head-v4/result.json")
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
    head, loss = train_head(train, model.cfg["dim"], device)
    result = {
        "model": args.model,
        "data": args.data,
        "device": args.device,
        "cases": {"train": len(train), "dev-pos": len(dev_pos), "dev-new": len(dev_new), "dev-question": len(dev_q)},
        "train_loss": loss,
        "pointer": {
            "train": eval_head(head, train),
            "dev-pos": eval_head(head, dev_pos),
            "dev-new": eval_head(head, dev_new),
            "dev-question": eval_head(head, dev_q),
        },
    }
    if Path(args.bio).exists():
        bio = json.loads(Path(args.bio).read_text(encoding="utf-8"))
        result["bio_baseline"] = bio.get("pointer")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
