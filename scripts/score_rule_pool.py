#!/usr/bin/env python3
"""Fast candidate scoring for the large-pool rule probe (no free generation)."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import torch

PERSONA_PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"
CANDIDATES = {"是": "答案：是。", "否": "答案：否。", "无法确定": "答案：无法确定。"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--cases", nargs="+", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--tools", required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    sys.path.insert(0, args.tools)
    from torch_gpt import BOS, Encoder, GPT, read_checkpoint

    cfg, vocab, flat = read_checkpoint(args.model)
    model = GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    enc = Encoder(vocab)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PERSONA_PREFIX.format(**persona)
    stop = enc.encode("\n")[0]
    cand_ids = {label: enc.encode(text) + [stop] for label, text in CANDIDATES.items()}

    for path_str in args.cases:
        path = Path(path_str)
        rows = [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]
        if args.limit:
            rows = rows[: args.limit]
        correct = 0
        per_label = Counter()
        per_label_ok = Counter()
        preds = Counter()
        by_len = defaultdict(lambda: Counter())
        for row in rows:
            ids = [BOS] + enc.encode("问：") + enc.encode(row["question"] + "\n")
            pre = [BOS] + enc.encode(prefix)
            prompt = pre + ids[1:] + enc.encode("答：")
            scores = {}
            for label, toks in cand_ids.items():
                seq = prompt + toks[:-1]
                with torch.no_grad():
                    lg = model(torch.tensor([seq], device=args.device))[0]
                lp = 0.0
                for pos, tok in enumerate(toks):
                    lp += float(torch.log_softmax(lg[len(prompt) - 1 + pos], dim=-1)[tok])
                scores[label] = lp
            pred = max(scores, key=scores.get)
            preds[pred] += 1
            length = row.get("length")
            by_len[length]["rows"] += 1
            per_label[row["answer"]] += 1
            if pred == row["answer"]:
                by_len[length]["correct"] += 1
                correct += 1
                per_label_ok[row["answer"]] += 1
        print(json.dumps({
            "file": str(path), "rows": len(rows), "correct": correct,
            "accuracy": round(correct / max(1, len(rows)), 4),
            "per_label": {k: f"{per_label_ok[k]}/{per_label[k]}" for k in per_label},
            "pred_dist": dict(preds),
            "per_length": {str(k): f"{v['correct']}/{v['rows']}" for k, v in sorted(by_len.items())},
        }, ensure_ascii=False))


if __name__ == "__main__":
    main()
