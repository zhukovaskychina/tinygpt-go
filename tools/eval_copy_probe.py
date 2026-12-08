#!/usr/bin/env python3
"""Held-out copy probe: did the model copy the identifiers it was given?

Scores each family on exact match, and additionally reports name-copy and
argument-copy rates for the tool families so "read the registry" and "write the
right JSON" are separated from "copy the string".
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch_gpt as tg  # noqa: E402

PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def parse_call(text: str):
    body = text.strip()
    if body.startswith("调用："):
        body = body[len("调用："):]
    start = body.find("{")
    if start < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(body[start:])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def squash(s: str) -> str:
    return "".join(s.split())


def score(row: dict, pred: str) -> dict:
    fam = row["metadata"]["family"]
    gold = row["messages"][-1]["content"]
    res = {"exact": False, "name_copied": None, "args_copied": None}
    if fam in ("select", "retry"):
        want, got = parse_call(gold), parse_call(pred)
        if want is not None and got is not None:
            res["exact"] = got == want
            res["name_copied"] = got.get("name") == want.get("name")
            wargs = want.get("arguments") or {}
            gargs = got.get("arguments") or {}
            res["args_copied"] = all(gargs.get(k) == v for k, v in wargs.items())
        return res
    res["exact"] = squash(pred) == squash(gold)
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--probe", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--tokens", type=int, default=160)
    args = ap.parse_args()

    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PREFIX.format(**persona)
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    enc = tg.Encoder(vocab)

    rows = load_rows(Path(args.probe))
    prompts = [[tg.BOS] + enc.encode(prefix) + enc.encode("问：")
               + enc.encode(row["messages"][0]["content"] + "\n") + enc.encode("答：")
               for row in rows]
    nl = enc.ids.get("\n", -1)
    outs = tg.generate_batch(model, enc, prompts, args.tokens, {nl}, args.device, batch_size=48)

    per = {}
    examples = []
    for row, out, prompt in zip(rows, outs, prompts):
        pred = enc.decode(out[len(prompt):]).strip()
        fam = row["metadata"]["family"]
        r = score(row, pred)
        slot = per.setdefault(fam, {"rows": 0, "correct": 0,
                                    "name_copied": 0, "name_rows": 0,
                                    "args_copied": 0, "args_rows": 0})
        slot["rows"] += 1
        slot["correct"] += int(r["exact"])
        if r["name_copied"] is not None:
            slot["name_rows"] += 1
            slot["name_copied"] += int(r["name_copied"])
            slot["args_rows"] += 1
            slot["args_copied"] += int(r["args_copied"])
        if not r["exact"] and len(examples) < 20:
            examples.append({"family": fam,
                             "gold": row["messages"][-1]["content"][:80],
                             "pred": pred[:80]})
    for slot in per.values():
        slot["accuracy"] = round(slot["correct"] / slot["rows"], 4)
        if slot["name_rows"]:
            slot["name_copy_rate"] = round(slot["name_copied"] / slot["name_rows"], 4)
            slot["args_copy_rate"] = round(slot["args_copied"] / slot["args_rows"], 4)
    report = {"summary": per, "examples": examples}
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
