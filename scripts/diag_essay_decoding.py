#!/usr/bin/env python3
"""Essay decoding diagnostic: greedy vs repetition penalty vs no-repeat 4-gram.

Same checkpoint, same 100 essay prompts. Separates "the weights cannot write"
from "greedy decoding locks into a local loop".
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import torch

TAG = re.compile(r"^【[^】]{1,4}】")
PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"
BOS, EOS = 0, 1


def stats(preds):
    lens = [len(p) for p in preds]
    sents = [len(re.findall(r"[。！？]", p)) for p in preds]
    uniq = [len(set(p)) for p in preds]
    ends = sum(1 for p in preds if p[-1:] in "。！？")
    reps = []
    for p in preds:
        best = 1
        for n in (2, 3, 4, 5, 6):
            c = Counter(p[i:i + n] for i in range(len(p) - n + 1))
            if c:
                best = max(best, c.most_common(1)[0][1])
        reps.append(best)
    med = lambda xs: sorted(xs)[len(xs) // 2]
    return {"rows": len(preds), "chars_median": med(lens), "chars_mean": round(sum(lens) / len(lens), 1),
            "truncated": sum(1 for x in lens if x >= 1024),
            "sentence_med": med(sents), "sentence_zero": sum(1 for x in sents if x == 0),
            "sentence_ge5": sum(1 for x in sents if x >= 5),
            "unique_median": med(uniq), "unique_ge80": sum(1 for x in uniq if x >= 80),
            "ends_punct": ends, "ngram_rep_med": med(reps),
            "ngram_rep_ge10": sum(1 for x in reps if x >= 10)}


@torch.no_grad()
def decode(model, enc, prompts, limit, mode, device, batch_size=25, penalty=1.15, window=64):
    results = []
    nl = enc.encode("\n")[0]
    for start in range(0, len(prompts), batch_size):
        chunk = prompts[start:start + batch_size]
        b = len(chunk)
        t = max(len(p) for p in chunk)
        ids = torch.full((b, t), EOS, dtype=torch.long, device=device)
        pad = torch.zeros((b, t), dtype=torch.bool, device=device)
        seqs, produced = [], []
        for i, p in enumerate(chunk):
            ids[i, t - len(p):] = torch.tensor(p, device=device)
            pad[i, t - len(p):] = True
            seqs.append(list(p))
            produced.append([])
        finished = [False] * b
        for _ in range(limit):
            if all(finished):
                break
            pos = (torch.cumsum(pad.long(), dim=1) - 1).clamp(min=0)
            logits = model(ids, positions=pos, pad_mask=pad)[:, -1]
            col = []
            for i in range(b):
                if finished[i]:
                    col.append(EOS)
                    continue
                row = logits[i]
                if mode == "penalty":
                    recent = set(produced[i][-window:])
                    for tok in recent:
                        row[tok] = row[tok] / penalty if row[tok] > 0 else row[tok] * penalty
                elif mode == "norepeat4":
                    hist = produced[i]
                    if len(hist) >= 3:
                        tail = tuple(hist[-3:])
                        for j in range(len(hist) - 3):
                            if tuple(hist[j:j + 3]) == tail:
                                row[hist[j + 3]] = float("-inf")
                n = int(torch.argmax(row).item())
                if n == EOS or n == nl:
                    finished[i] = True
                    col.append(EOS)
                else:
                    produced[i].append(n)
                    seqs[i].append(n)
                    col.append(n)
            ids = torch.cat([ids, torch.tensor(col, device=device).view(b, 1)], dim=1)
            pad = torch.cat([pad, torch.ones((b, 1), dtype=torch.bool, device=device)], dim=1)
        for i in range(b):
            cut = len(chunk[i])
            results.append(enc.decode(seqs[i][cut:]).strip())
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--tools", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=1024)
    ap.add_argument("--rows", type=int, default=100)
    ap.add_argument("--penalty", type=float, default=1.15)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch_gpt as tg

    cfg, vocab, flat = tg.read_checkpoint(args.model)
    enc = tg.Encoder(vocab)
    prefix = PREFIX.format(**json.loads(Path(args.persona).read_text(encoding="utf-8")))
    model = tg.GPT(cfg).to("cuda")
    model.load_flat(flat)
    model.eval()

    rows = [json.loads(line) for line in
            (Path(args.data_dir) / "essay.generalization.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()][:args.rows]
    prompts = []
    for row in rows:
        q = TAG.sub("", row["messages"][0]["content"])
        prompts.append([BOS] + enc.encode(prefix) + enc.encode("问：") + enc.encode(q + "\n") + enc.encode("答："))

    out = {"rows": len(rows), "limit": args.limit, "modes": {}}
    for mode in ("greedy", "penalty", "norepeat4"):
        preds = decode(model, enc, prompts, args.limit, mode, "cuda", penalty=args.penalty)
        out["modes"][mode] = {"summary": stats(preds),
                              "samples": [{"question": r["messages"][0]["content"], "pred": p}
                                          for r, p in zip(rows[:5], preds[:5])]}
        print(mode, json.dumps(out["modes"][mode]["summary"], ensure_ascii=False), flush=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("saved", args.out, flush=True)


if __name__ == "__main__":
    main()
