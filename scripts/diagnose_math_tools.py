#!/usr/bin/env python3
"""Per-family math/tools diagnosis: train-fit vs dev-generalization.

Runs the same prompt format and scoring as eval_six_abilities.py, but samples
each family separately and reports exact accuracy for training rows and dev
rows side by side.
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


def load_rows(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def norm(text):
    return re.sub(r"\s+", "", text.strip())


def clean(text):
    return TAG.sub("", text, count=1)


def final_answer(text):
    """Extract the payload of the last 答案： marker; fall back to raw text."""
    marker = "答案："
    if marker not in text:
        return text
    tail = text.rsplit(marker, 1)[1].strip()
    return tail.rstrip("。").strip()


def group(rows):
    out = {}
    for row in rows:
        out.setdefault(row.get("category", "?"), []).append(row)
    return out


def math_prompts(enc, prefix, rows):
    return [[BOS] + enc.encode(prefix) + enc.encode("问：") +
            enc.encode(clean(r["messages"][0]["content"]) + "\n") + enc.encode("答：")
            for r in rows]


def tool_turn_equal(pred, gold):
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
    ap.add_argument("--tools", default="tools")
    ap.add_argument("--persona", default="data/persona/rabbit.json")
    ap.add_argument("--math-train", required=True)
    ap.add_argument("--math-dev", required=True)
    ap.add_argument("--tools-train", required=True)
    ap.add_argument("--tools-dev", required=True)
    ap.add_argument("--math-per-family", type=int, default=100)
    ap.add_argument("--tools-per-family", type=int, default=50)
    ap.add_argument("--math-tokens", type=int, default=96)
    ap.add_argument("--parse-answer", action="store_true",
                    help="score the payload after the last 答案： marker (proof models)")
    ap.add_argument("--tools-tokens", type=int, default=512)
    ap.add_argument("--batch-size", type=int, default=32)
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

    report = {"model": args.model, "math": {}, "tools": {}}

    def math_split(path):
        by_fam = group(load_rows(path))
        out = {}
        for fam in sorted(by_fam):
            rows = by_fam[fam][:args.math_per_family]
            prompts = math_prompts(enc, prefix, rows)
            with torch.inference_mode():
                outs = tg.generate_batch(model, enc, prompts, args.math_tokens, {nl},
                                         args.device, args.batch_size)
            preds = [enc.decode(o[len(p):]).strip() for o, p in zip(outs, prompts)]
            scored = [final_answer(p) if args.parse_answer else p for p in preds]
            golds = [final_answer(r["messages"][1]["content"]) if args.parse_answer
                     else r["messages"][1]["content"] for r in rows]
            correct = [norm(p) == norm(g) for p, g in zip(scored, golds)]
            out[fam] = {
                "rows": len(rows), "exact": sum(correct),
                "answer_marker_rate": round(sum("答案：" in p for p in preds) / len(preds), 3)
                if preds else None,
                "errors": [{"q": r["messages"][0]["content"][:80],
                            "gold": r["messages"][1]["content"][:80],
                            "pred": p[:120]}
                           for r, p, c in zip(rows, preds, correct) if not c][:3],
            }
            print(f"math {fam} rows={len(rows)} exact={sum(correct)}", flush=True)
        return out

    train = math_split(args.math_train)
    dev = math_split(args.math_dev)
    for fam in sorted(set(train) | set(dev)):
        t = train.get(fam, {"rows": 0, "exact": 0})
        d = dev.get(fam, {"rows": 0, "exact": 0})
        report["math"][fam] = {
            "train_rows": t["rows"], "train_exact": t["exact"],
            "train_acc": round(t["exact"] / t["rows"], 3) if t["rows"] else None,
            "dev_rows": d["rows"], "dev_exact": d["exact"],
            "dev_acc": round(d["exact"] / d["rows"], 3) if d["rows"] else None,
            "train_errors": t.get("errors", [])[:2],
            "dev_errors": d.get("errors", [])[:2],
        }

    def tools_split(path, limit):
        by_fam = group(load_rows(path))
        out = {}
        for fam in sorted(by_fam):
            rows = by_fam[fam][:limit]
            full = final = turns = hit = 0
            examples = []
            for row in rows:
                history = prefix
                turn_correct = []
                for msg in row["messages"]:
                    if msg["role"] == "user":
                        history += "问：" + clean(msg["content"]) + "\n"
                    else:
                        p = [BOS] + enc.encode(history) + enc.encode("答：")
                        with torch.inference_mode():
                            o = tg.generate(model, enc, p, args.tools_tokens, {nl}, args.device)
                        pred = enc.decode(o[len(p):]).strip()
                        ok = tool_turn_equal(pred, msg["content"])
                        turn_correct.append(ok)
                        turns += 1
                        hit += int(ok)
                        if not ok and len(examples) < 2:
                            examples.append({"gold": msg["content"][:100], "pred": pred[:100]})
                        history += "答：" + pred + "\n"
                full += int(all(turn_correct))
                final += int(turn_correct[-1])
            out[fam] = {"rows": len(rows), "full": full, "final": final,
                        "turns": turns, "turn_correct": hit, "errors": examples}
            print(f"tools {fam} rows={len(rows)} full={full} final={final}", flush=True)
        return out

    tr = tools_split(args.tools_train, args.tools_per_family)
    dv = tools_split(args.tools_dev, args.tools_per_family)
    for fam in sorted(set(tr) | set(dv)):
        t = tr.get(fam, {})
        d = dv.get(fam, {})
        report["tools"][fam] = {
            "train_rows": t.get("rows", 0), "train_full": t.get("full", 0),
            "train_final": t.get("final", 0),
            "dev_rows": d.get("rows", 0), "dev_full": d.get("full", 0),
            "dev_final": d.get("final", 0),
            "dev_turn_acc": round(d.get("turn_correct", 0) / d["turns"], 3) if d.get("turns") else None,
            "train_errors": t.get("errors", [])[:2],
            "dev_errors": d.get("errors", [])[:2],
        }

    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
