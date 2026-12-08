#!/usr/bin/env python3
"""Measure needle-in-document retrieval at several context lengths.

Each probe row hides one fact in filler prose and asks for it. Accuracy is
reported per target length, which shows the effective context window rather
than the configured one.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def answer_of(text: str) -> str:
    text = text.strip()
    marker = "答案："
    if marker in text:
        text = text.rsplit(marker, 1)[1]
    return text.strip().rstrip("。").strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--probe", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--tools", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--tokens", type=int, default=20)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch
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

    rows = [json.loads(line) for line in open(args.probe, encoding="utf-8") if line.strip()]
    if args.limit:
        rows = rows[:args.limit]
    summary, per_len = {}, {}
    for row in rows:
        messages = row["messages"]
        gold = answer_of(messages[-1]["content"])
        target = row["metadata"]["target_chars"]
        if len(messages) > 2:
            history = ""
            for message in messages[:-1]:
                label = "问：" if message["role"] == "user" else "答："
                history += label + message["content"] + "\n"
            prompt = [tg.BOS] + enc.encode(prefix) + enc.encode(history) + enc.encode("答：")
            if len(prompt) >= cfg["context"] - args.tokens:
                continue
        else:
            user = messages[0]["content"]
            prompt = [tg.BOS] + enc.encode(prefix) + enc.encode("问：") + enc.encode(user + "\n") + enc.encode("答：")
            if len(prompt) >= cfg["context"] - args.tokens:
                # Trim the middle of the document, keeping head, needle area and tail.
                keep = cfg["context"] - args.tokens - len(prefix) - 8
                user = user[:max(200, keep - 60)] + " 问题：" + user.rsplit("问题：", 1)[-1]
                prompt = [tg.BOS] + enc.encode(prefix) + enc.encode("问：") + enc.encode(user + "\n") + enc.encode("答：")
        with torch.inference_mode():
            out = tg.generate(model, enc, prompt, args.tokens, {nl}, "cuda")
        pred = answer_of(enc.decode(out[len(prompt):]))
        ok = pred == gold or (gold and gold in pred)
        s = per_len.setdefault(target, {"ok": 0, "rows": 0, "prompt_tokens": len(prompt)})
        s["ok"] += int(ok)
        s["rows"] += 1
        s["prompt_tokens"] = max(s["prompt_tokens"], len(prompt))
        if not ok and s.setdefault("fails", 0) < 3:
            s["fails"] += 1
            s.setdefault("examples", []).append({"gold": gold, "pred": pred[:20]})
    for target, s in sorted(per_len.items()):
        s["accuracy"] = round(s["ok"] / s["rows"], 3)
    result = {"summary": per_len}
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                                  encoding="utf-8")


if __name__ == "__main__":
    main()
