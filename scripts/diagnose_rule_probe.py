#!/usr/bin/env python3
"""Separate empty-output protocol failures from reasoning errors.

For each case:
- free greedy generation (32 tokens, newline stop), parsed answer;
- first-token distribution after "答：" (does it emit newline/EOS?);
- teacher-forced log-prob of each candidate answer string.

Usage:
  python diagnose_rule_probe.py --model <ckpt> --cases <jsonl> --persona <json> --tools <dir>
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import torch

PERSONA_PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"
CANDIDATES = ["答案：是。", "答案：否。", "答案：无法确定。"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--cases", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--tools", required=True)
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    sys.path.insert(0, args.tools)
    from torch_gpt import BOS, Encoder, GPT, generate, read_checkpoint

    cfg, vocab, flat = read_checkpoint(args.model)
    model = GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    enc = Encoder(vocab)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PERSONA_PREFIX.format(**persona)
    stop = enc.encode("\n")[0]
    rows = [json.loads(line) for line in Path(args.cases).open(encoding="utf-8") if line.strip()]

    stats = Counter()
    by_kind = {}
    first_tokens = Counter()
    examples = []
    for row in rows:
        q = row["question"]
        ids = [BOS] + enc.encode("问：") + enc.encode(q + "\n")
        pre = [BOS] + enc.encode(prefix)
        prompt = pre + ids[1:] + enc.encode("答：")
        gold = row["answer"]
        # free generation
        out = generate(model, enc, prompt, 32, {stop}, args.device)
        gen = enc.decode(out[len(prompt):]).strip()
        pred = ""
        if "答案：" in gen:
            body = gen.rsplit("答案：", 1)[1]
            for c in ("无法确定", "是", "否"):
                if body.startswith(c):
                    pred = c
                    break
        kind = row.get("kind", "base")
        bucket = by_kind.setdefault(kind, Counter())
        bucket["rows"] += 1
        bucket["free_correct"] += int(pred == gold)
        stats["correct"] += int(pred == gold)
        stats["empty"] += int(not gen)
        # first token after 答：
        with torch.no_grad():
            logits = model(torch.tensor([prompt], device=args.device))[0, -1].float()
        probs = torch.softmax(logits, dim=-1)
        top = torch.topk(probs, 5)
        first = [(enc.decode([int(i)]), round(float(p), 4)) for p, i in zip(top.values, top.indices)]
        first_tokens[first[0][0]] += 1
        # candidate scoring
        cand_logp = {}
        for cand in CANDIDATES:
            cand_ids = enc.encode(cand) + [stop]
            seq = prompt + cand_ids[:-1]
            with torch.no_grad():
                lg = model(torch.tensor([seq], device=args.device))[0]
            lp = 0.0
            for pos, tok in enumerate(cand_ids):
                lp += float(torch.log_softmax(lg[len(prompt) - 1 + pos], dim=-1)[tok])
            cand_logp[cand] = lp
        best = max(cand_logp, key=cand_logp.get)
        best_ans = best.replace("答案：", "").rstrip("。")
        stats["cand_correct"] += int(best_ans == gold)
        bucket["cand_correct"] += int(best_ans == gold)
        bucket["empty"] += int(not gen)
        if len(examples) < 8 and (not gen or pred != gold):
            examples.append({"q": q, "gold": gold, "gen": gen, "pred": pred, "first": first,
                             "cand": {k: round(v, 3) for k, v in cand_logp.items()}, "cand_best": best_ans})
    n = len(rows)
    print(json.dumps({
        "model": args.model, "rows": n,
        "free_correct": stats["correct"], "free_empty": stats["empty"],
        "candidate_correct": stats["cand_correct"],
        "first_token_top": first_tokens.most_common(5),
        "by_kind": {k: dict(v) for k, v in by_kind.items()},
    }, ensure_ascii=False, indent=1))
    for e in examples:
        print(json.dumps(e, ensure_ascii=False))


if __name__ == "__main__":
    main()
