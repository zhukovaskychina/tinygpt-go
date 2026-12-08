#!/usr/bin/env python3
"""Score pure-copy rows: exact match and character similarity per length."""
from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch_gpt as tg  # noqa: E402

PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"


def norm(text: str) -> str:
    t = text.strip()
    if t.startswith("答案："):
        t = t[len("答案："):]
    return t.strip().rstrip("。").strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--probe", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--tokens", type=int, default=40)
    args = ap.parse_args()

    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PREFIX.format(**persona)
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    enc = tg.Encoder(vocab)

    rows = [json.loads(line) for line in Path(args.probe).read_text(encoding="utf-8").splitlines() if line.strip()]
    prompts = [[tg.BOS] + enc.encode(prefix) + enc.encode("问：")
               + enc.encode(row["messages"][0]["content"] + "\n") + enc.encode("答：")
               for row in rows]
    nl = enc.ids.get("\n", -1)
    outs = tg.generate_batch(model, enc, prompts, args.tokens, {nl}, args.device, batch_size=64)

    per, examples = {}, []
    for row, out, prompt in zip(rows, outs, prompts):
        gold = row["metadata"]["copied_values"][0]
        pred = norm(enc.decode(out[len(prompt):]))
        n = len(gold)
        slot = per.setdefault(n, {"rows": 0, "exact": 0, "char_ratio": 0.0})
        slot["rows"] += 1
        slot["exact"] += int(pred == gold)
        slot["char_ratio"] += difflib.SequenceMatcher(None, pred, gold).ratio()
        if pred != gold and len(examples) < 20:
            examples.append({"len": n, "gold": gold, "pred": pred[:40]})
    for slot in per.values():
        slot["accuracy"] = round(slot["exact"] / slot["rows"], 4)
        slot["mean_char_ratio"] = round(slot["char_ratio"] / slot["rows"], 4)
        del slot["char_ratio"]
    report = {"summary": per, "examples": examples}
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
