#!/usr/bin/env python3
"""Dump per-turn tool-eval failures for the first N generalization rows.

Mirrors eval_six_abilities.py rolling mode, then reports which turn failed so
call errors can be separated from result-summary errors.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TAG = re.compile(r"^【[^】]{1,4}】")
PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"
BOS = 0


def norm(text):
    return re.sub(r"\s+", "", text.strip())


def clean(text):
    return TAG.sub("", text, count=1)


def turn_equal(pred, gold):
    p, g = norm(pred), norm(gold)
    if p == g:
        return True
    if p.startswith("调用：") and g.startswith("调用："):
        try:
            pj = json.loads(pred.strip()[3:])
            gj = json.loads(gold.strip()[3:])
        except (ValueError, json.JSONDecodeError):
            return False
        return pj.get("name") == gj.get("name") and pj.get("arguments") == gj.get("arguments")
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--tools", default="tools")
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--tokens", type=int, default=512)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch
    import torch_gpt as tg

    cfg, vocab, flat = tg.read_checkpoint(args.model)
    enc = tg.Encoder(vocab)
    prefix = PREFIX.format(**json.loads(Path(args.persona).read_text(encoding="utf-8")))
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    nl = enc.encode("\n")[0]

    rows = []
    with open(args.data, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    rows = rows[: args.limit]

    failures = []
    turn_total = turn_bad = rows_bad = 0
    first_turn_bad = second_turn_bad = 0
    for idx, row in enumerate(rows):
        history = prefix
        gold = [m["content"] for m in row["messages"] if m["role"] == "assistant"]
        preds = []
        with torch.inference_mode():
            for message in row["messages"]:
                if message["role"] == "user":
                    history += "问：" + clean(message["content"]) + "\n"
                else:
                    p = [BOS] + enc.encode(history) + enc.encode("答：")
                    out = tg.generate(model, enc, p, args.tokens, {nl}, args.device)
                    pred = enc.decode(out[len(p):]).strip()
                    preds.append(pred)
                    history += "答：" + pred + "\n"
        oks = [turn_equal(p, g) for p, g in zip(preds, gold)]
        turn_total += len(oks)
        turn_bad += sum(not o for o in oks)
        if not all(oks):
            rows_bad += 1
            if oks and not oks[0]:
                first_turn_bad += 1
            if len(oks) > 1 and not oks[1]:
                second_turn_bad += 1
            failures.append(
                {"idx": idx, "q": row["messages"][0]["content"],
                 "turns": [{"gold": g, "pred": p, "ok": o} for g, p, o in zip(gold, preds, oks)]}
            )

    report = {
        "rows": len(rows), "rows_bad": rows_bad, "turn_total": turn_total,
        "turn_bad": turn_bad, "first_turn_bad": first_turn_bad,
        "second_turn_bad": second_turn_bad, "failures": failures,
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    for f in failures[:20]:
        print("---", f["idx"], f["q"][:60])
        for t in f["turns"]:
            print("   ok" if t["ok"] else "   XX", "gold:", t["gold"][:70], "| pred:", t["pred"][:70])
    print(json.dumps({k: v for k, v in report.items() if k != "failures"},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
