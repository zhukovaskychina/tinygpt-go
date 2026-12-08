#!/usr/bin/env python3
"""Exact-match evaluation for one-turn and multi-turn JSONL probes.

The model is loaded only inside main(); importing this module is cheap.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paraphrase_bank import canonicalize

BOS = 0
TAG = re.compile(r"^【[^】]{1,10}】")
PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text.strip())


def clean(text: str, keep_tag: bool) -> str:
    return text if keep_tag else TAG.sub("", text, count=1)


def unit_norm(text: str) -> str:
    return canonicalize(norm(text), "units")


def exact_match(rows: list[dict], outputs: list[str], normalizer=norm) -> dict:
    if len(rows) != len(outputs):
        raise ValueError("rows and outputs differ")
    correct = 0
    for row, pred in zip(rows, outputs):
        target = row["messages"][-1]["content"]
        correct += int(normalizer(pred) == normalizer(target))
    n = len(rows)
    return {"rows": n, "correct": correct,
            "accuracy": round(correct / n, 4) if n else 0.0}


def trajectory_match(rows: list[dict], outputs: list[list[str]], normalizer=norm) -> dict:
    if len(rows) != len(outputs):
        raise ValueError("rows and outputs differ")
    full = turns = correct = 0
    for row, pred in zip(rows, outputs):
        gold = [m["content"] for m in row["messages"] if m["role"] == "assistant"]
        if len(pred) != len(gold):
            raise ValueError("assistant-turn count mismatch")
        ok = [normalizer(p) == normalizer(g) for p, g in zip(pred, gold)]
        full += int(all(ok))
        turns += len(gold)
        correct += sum(ok)
    return {"rows": len(rows), "full_correct": full, "turns": turns,
            "turn_correct": correct,
            "full_accuracy": round(full / len(rows), 4) if rows else 0.0}


def prompt_for(history: list[dict], enc, prefix: str, keep_tag: bool) -> list[int]:
    parts = [BOS] + enc.encode(prefix)
    for message in history:
        label = "问：" if message["role"] == "user" else "答："
        parts += enc.encode(label) + enc.encode(clean(message["content"], keep_tag) + "\n")
    parts += enc.encode("答：")
    return parts


def budget(context: int, prompt_len: int, requested: int) -> int:
    return max(1, min(requested, context - prompt_len - 1))


def row_oov(row: dict, enc) -> str:
    text = "".join(m["content"] for m in row["messages"])
    return "".join(sorted({ch for ch in text if ch not in enc.ids}))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", type=Path, action="append", required=True)
    ap.add_argument("--persona", type=Path, default=Path("data/persona/rabbit.json"))
    ap.add_argument("--tools", type=Path, default=Path("tools"))
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-new", type=int, default=64)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--mode", choices=("single", "gold", "rolling"), default="single")
    ap.add_argument("--keep-tag", action="store_true")
    ap.add_argument("--skip-oov", action="store_true")
    ap.add_argument("--unit-normalize", action="store_true")
    args = ap.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    sys.path.insert(0, str(args.tools.resolve()))
    import torch
    import torch_gpt as tg

    cfg, vocab, flat = tg.read_checkpoint(args.model)
    enc = tg.Encoder(vocab)
    prefix = PREFIX.format(**json.loads(args.persona.read_text(encoding="utf-8")))
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    stop = {enc.encode("\n")[0]}
    args.out.mkdir(parents=True)
    summary, raw_lines = {}, []

    for data_path in args.data:
        rows = [json.loads(line) for line in data_path.read_text(encoding="utf-8").splitlines()
                if line.strip()]
        if args.limit:
            rows = rows[:args.limit]
        input_rows = len(rows)
        skipped_oov = []
        if args.skip_oov:
            kept = []
            for row in rows:
                oov = row_oov(row, enc)
                if oov:
                    skipped_oov.append({"id": row.get("id") or row.get("scene_id") or "",
                                        "oov": oov})
                else:
                    kept.append(row)
            rows = kept
        normalizer = unit_norm if args.unit_normalize else norm
        if args.mode == "single":
            prompts = [prompt_for([row["messages"][0]], enc, prefix, args.keep_tag) for row in rows]
            limit = budget(cfg["context"], max(map(len, prompts)), args.max_new)
            with torch.inference_mode():
                outs = tg.generate_batch(model, enc, prompts, limit, stop, args.device, args.batch_size)
            preds = [enc.decode(o[len(p):]).strip() for o, p in zip(outs, prompts)]
            result = exact_match(rows, preds, normalizer)
            result.update(mode="single", max_new=limit)
            raw_lines.extend(f"{data_path} | {p}" for p in preds)
        else:
            outputs = []
            with torch.inference_mode():
                for row in rows:
                    history = []
                    produced = []
                    for message in row["messages"]:
                        if message["role"] == "user":
                            history.append(message)
                            continue
                        p = prompt_for(history, enc, prefix, args.keep_tag)
                        out = tg.generate(model, enc, p, budget(cfg["context"], len(p), args.max_new),
                                          stop, args.device)
                        pred = enc.decode(out[len(p):]).strip()
                        produced.append(pred)
                        history.append({"role": "assistant",
                                        "content": message["content"] if args.mode == "gold" else pred})
                    outputs.append(produced)
            result = trajectory_match(rows, outputs, normalizer)
            result.update(mode=args.mode, max_new=args.max_new)
            raw_lines.extend(f"{data_path} | {json.dumps(o, ensure_ascii=False)}" for o in outputs)
        result.update(input_rows=input_rows, skipped_oov=skipped_oov)
        summary[str(data_path)] = result
        print(data_path, result, flush=True)

    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    (args.out / "raw.txt").write_text("\n".join(raw_lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
