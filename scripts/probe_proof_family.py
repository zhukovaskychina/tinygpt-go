#!/usr/bin/env python3
"""Probe one proof family: sample N rows, generate, parse 答案, compare."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def final(text: str) -> str:
    marker = "答案："
    if marker not in text:
        return text.strip()
    return text.rsplit(marker, 1)[1].strip().rstrip("。").strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--category", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--tools", default="tools")
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--tokens", type=int, default=320)
    ap.add_argument("--offset", type=int, default=0)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch_gpt as tg

    cfg, vocab, flat = tg.read_checkpoint(args.model)
    enc = tg.Encoder(vocab)
    model = tg.GPT(cfg).cuda()
    model.load_flat(flat)
    model.eval()
    p = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = (f"角色：我叫{p['name']}，在{p['city']}上小学{p['grade']}。"
              f"我爸爸叫{p['father']}。\n")
    rows = []
    for line in open(args.data, encoding="utf-8"):
        r = json.loads(line)
        if r["category"] == args.category:
            rows.append(r)
    rows = rows[args.offset:args.offset + args.limit]
    ok = 0
    errors = []
    for r in rows:
        q = r["messages"][0]["content"]
        prompt = [tg.BOS] + enc.encode(prefix) + enc.encode("问：" + q + "\n") + enc.encode("答：")
        o = tg.generate(model, enc, prompt, args.tokens, {enc.encode("\n")[0]}, "cuda")
        pred = final(enc.decode(o[len(prompt):]))
        gold = final(r["messages"][1]["content"])
        if pred == gold:
            ok += 1
        elif len(errors) < 5:
            errors.append({"q": q, "gold": gold, "pred": pred[:80]})
    print(json.dumps({"category": args.category, "rows": len(rows), "exact": ok,
                      "errors": errors}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
