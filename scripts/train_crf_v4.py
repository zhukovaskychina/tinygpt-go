#!/usr/bin/env python3
"""在冻结 v4 plain 隐藏态上升级 BIO 为线性链 CRF。

emission: [h_src, h_q] -> 3 类 (O/B/I)
CRF: 合法转移 O->O/B, B->I/O, I->I/O；Viterbi 解 span。
训练用位置变体 0/1；dev-pos 用 2/3；dev-new 新实体；dev-question 留出问法。
"""

import argparse
import json
import sys
from pathlib import Path

import torch
import torch.nn as nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pointer_probe_v4 import build_cases, load_model

NEG = -1e9


class Emission(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(2 * d, 64), nn.ReLU(), nn.Linear(64, 3))

    def forward(self, h_src, h_q):
        return self.net(torch.cat([h_src, h_q[None].expand(h_src.shape[0], -1)], dim=-1))


class LinearCRF(nn.Module):
    def __init__(self):
        super().__init__()
        trans = torch.full((3, 3), NEG)
        for i, j in ((0, 0), (0, 1), (1, 0), (1, 2), (2, 0), (2, 2)):
            trans[i, j] = 0.0
        self.transitions = nn.Parameter(trans)
        start = torch.full((3,), NEG)
        start[0] = start[1] = 0.0
        self.start = nn.Parameter(start)
        end = torch.full((3,), NEG)
        end[0] = end[2] = 0.0
        self.end = nn.Parameter(end)

    def nll(self, feats, tags):
        alpha = self.start + feats[0]
        for t in range(1, feats.shape[0]):
            alpha = torch.logsumexp(alpha[:, None] + self.transitions, dim=0) + feats[t]
        logz = torch.logsumexp(alpha + self.end, dim=0)
        score = self.start[tags[0]] + feats[0, tags[0]]
        for t in range(1, feats.shape[0]):
            score = score + self.transitions[tags[t - 1], tags[t]] + feats[t, tags[t]]
        score = score + self.end[tags[-1]]
        return logz - score

    def viterbi(self, feats):
        score = self.start + feats[0]
        back = []
        for t in range(1, feats.shape[0]):
            cand = score[:, None] + self.transitions
            best, idx = cand.max(dim=0)
            score = best + feats[t]
            back.append(idx)
        score = score + self.end
        last = int(score.argmax())
        path = [last]
        for idx in reversed(back):
            last = int(idx[last])
            path.append(last)
        return list(reversed(path))


def decode_spans(path, n):
    spans = []
    start = None
    for i, v in enumerate(path[:n]):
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


def train(cases, d, device, epochs=300, lr=1e-3):
    emission = Emission(d).to(device)
    crf = LinearCRF().to(device)
    opt = torch.optim.Adam(list(emission.parameters()) + list(crf.parameters()), lr=lr)
    for _ in range(epochs):
        opt.zero_grad()
        loss = 0.0
        for c in cases:
            feats = emission(c["h_src"], c["h_q"])
            loss = loss + crf.nll(feats, c["labels"].long())
        loss = loss / len(cases)
        loss.backward()
        opt.step()
    return emission, crf, float(loss.detach())


def evaluate(emission, crf, cases):
    exact = token_ok = token_n = start_ok = end_ok = 0
    with torch.no_grad():
        for c in cases:
            feats = emission(c["h_src"], c["h_q"])
            path = crf.viterbi(feats)
            n = c["src_len"]
            token_ok += sum(1 for i in range(n) if path[i] == int(c["labels"][i]))
            token_n += n
            spans = decode_spans(path, n)
            gs, ge = c["entity_span"]
            exact += int(spans == [(gs, ge)])
            start_ok += int(bool(spans) and spans[0][0] == gs)
            end_ok += int(bool(spans) and spans[0][1] == ge)
    return {"exact": exact, "n": len(cases), "token_acc": token_ok / max(token_n, 1),
            "start": start_ok, "end": end_ok}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--persona", default="data/persona/rabbit.json")
    ap.add_argument("--bio", default="out/pointer-probe-v4/result.json")
    ap.add_argument("--startend", default="out/pointer-head-v4/result.json")
    ap.add_argument("--out", default="out/crf-v4/result.json")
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
    train_cases = build_cases(rows["train"], [0, 1], persona, enc, model, device)
    dev_pos = build_cases(rows["train"], [2, 3], persona, enc, model, device)
    dev_new = build_cases(rows["dev-new"], [0, 1, 2, 3], persona, enc, model, device)
    dev_q = build_cases(rows["dev-same"], [0, 1], persona, enc, model, device)
    emission, crf, loss = train(train_cases, model.cfg["dim"], device)
    result = {
        "model": args.model,
        "data": args.data,
        "device": args.device,
        "cases": {"train": len(train_cases), "dev-pos": len(dev_pos), "dev-new": len(dev_new), "dev-question": len(dev_q)},
        "train_loss": loss,
        "crf": {
            "train": evaluate(emission, crf, train_cases),
            "dev-pos": evaluate(emission, crf, dev_pos),
            "dev-new": evaluate(emission, crf, dev_new),
            "dev-question": evaluate(emission, crf, dev_q),
        },
    }
    for key, path in (("bio_baseline", args.bio), ("startend_baseline", args.startend)):
        p = Path(path)
        if p.exists():
            result[key] = json.loads(p.read_text(encoding="utf-8")).get("pointer")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
