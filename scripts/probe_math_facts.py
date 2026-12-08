#!/usr/bin/env python3
"""Probe the elementary fact tables under three phrasings each.

Reports multiplication / addition / subtraction accuracy on 0-9 operands, so a
7x8-style failure is visible independently of the six-ability panel.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PHRASINGS = {
    "mul": ["请计算{a}乘{b}。", "{a}乘{b}等于多少？", "{a}×{b}=？"],
    "add": ["请计算{a}加{b}。", "{a}加{b}等于多少？", "{a}+{b}=？"],
    "sub": ["请计算{a}减{b}。", "{a}减{b}等于多少？", "{a}-{b}=？"],
}
VERB = {"mul": "乘", "add": "加", "sub": "减"}


def answer_of(text: str) -> str:
    text = text.strip()
    marker = "答案："
    if marker in text:
        text = text.rsplit(marker, 1)[1]
    text = text.strip().rstrip("。").strip()
    m = re.search(r"-?\d+", text)
    return m.group(0) if m else text[:20]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--tools", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--tokens", type=int, default=48)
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
    nl = enc.encode("\n")[0]

    def ask(q):
        prompt = [tg.BOS] + enc.encode(prefix) + enc.encode("问：" + q + "\n") + enc.encode("答：")
        o = tg.generate(model, enc, prompt, args.tokens, {nl}, "cuda")
        return enc.decode(o[len(prompt):]).strip()

    summary, fails = {}, []
    for op in ("mul", "add", "sub"):
        ok = total = 0
        for a in range(0, 10):
            for b in range(0, 10):
                if op == "sub" and a < b:
                    continue
                gold = str(a * b if op == "mul" else (a + b if op == "add" else a - b))
                for tpl in PHRASINGS[op]:
                    q = tpl.format(a=a, b=b)
                    pred = answer_of(ask(q))
                    total += 1
                    if pred == gold:
                        ok += 1
                    elif len(fails) < 20:
                        fails.append({"q": q, "gold": gold, "pred": pred[:30]})
        summary[op] = {"exact": ok, "rows": total}
    out = {"summary": summary, "failures": fails}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if args.out:
        Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n",
                                  encoding="utf-8")


if __name__ == "__main__":
    main()
