#!/usr/bin/env python3
"""Evaluate a 20M checkpoint on the five capabilities plus transitive reasoning.

Each case is a full trajectory; the model is given every message except the last
assistant turn and must generate that turn greedily. Tool calls are compared as
parsed JSON (name + arguments); text answers are compared exactly after
whitespace normalization; essays are scored by length only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from torch_gpt import BOS, EOS, Encoder, GPT, generate, read_checkpoint  # noqa: E402

PERSONA_PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", text).strip()


def encode_prompt(messages: list[dict], enc: Encoder, prefix: str) -> list[int]:
    ids = [BOS]
    for i, msg in enumerate(messages):
        label = "问：" if i % 2 == 0 else "答："
        ids += enc.encode(label)
        ids += enc.encode(msg["content"] + "\n")
    pre = [BOS] + enc.encode(prefix)
    return pre + ids[1:]


def final_answer(text: str) -> str:
    matches = re.findall(r"答案：(.+?)。?$", text)
    return matches[-1] if matches else ""


def score_case(target: str, predicted: str, essay: bool) -> tuple[str, bool]:
    if target.startswith("推导："):
        return "cot", predicted.startswith("推导：") and normalize(final_answer(predicted)) == normalize(final_answer(target))
    if essay:
        return "essay", 100 <= len(predicted) <= 1200 and len(set(predicted)) > 10
    if target.startswith("调用："):
        try:
            want = json.loads(target[3:])
        except json.JSONDecodeError:
            return "bad_reference", False
        if not predicted.startswith("调用："):
            return "call", False
        try:
            got = json.loads(predicted[3:])
        except json.JSONDecodeError:
            return "bad_json", False
        return "call", got == want
    return "text", normalize(predicted) == normalize(target)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--cases", nargs="+", required=True)
    ap.add_argument("--persona", default="data/reasoning-single-fact-semantic/v2/persona.json")
    ap.add_argument("--max-cases", type=int, default=500, help="per file; 0 = all")
    ap.add_argument("--tokens", type=int, default=64)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--out", default="out/elementary-20m/eval.json")
    args = ap.parse_args()

    cfg, vocab, flat = read_checkpoint(args.model)
    model = GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    enc = Encoder(vocab)
    persona = json.loads((ROOT / args.persona).read_text(encoding="utf-8"))
    prefix = PERSONA_PREFIX.format(**persona)
    stop = enc.encode("\n")[0]

    report = {"model": args.model, "device": args.device, "files": {}, "totals": {}}
    totals = Counter()
    for case_path in args.cases:
        path = ROOT / case_path
        rows = [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]
        if args.max_cases:
            rows = rows[: args.max_cases]
        stats = defaultdict(lambda: {"rows": 0, "correct": 0, "format": 0})
        essay_lengths = []
        kinds = Counter()
        for row in rows:
            messages = row["messages"]
            essay = path.name.startswith("essay") or any(m["content"].startswith("【作文】") for m in messages)
            for i, message in enumerate(messages):
                if message["role"] != "assistant":
                    continue
                target = message["content"]
                prompt = encode_prompt(messages[:i], enc, prefix)
                # Training continues "问：…\n" with "答：…"; feed the label so the
                # model generates the answer instead of the assistant prefix.
                prompt += enc.encode("答：")
                if len(prompt) + args.tokens > cfg["context"]:
                    stats["context_skipped"]["rows"] += 1
                    continue
                out = generate(model, enc, prompt, args.tokens, {stop}, args.device)
                predicted = enc.decode(out[len(prompt):]).strip()
                kind, ok = score_case(target, predicted, essay)
                key = row.get("kind") or row.get("category") or kind
                stats[key]["rows"] += 1
                stats[key]["correct"] += int(ok)
                stats[key]["format"] += int(bool(predicted))
                stats["__all__"]["rows"] += 1
                stats["__all__"]["correct"] += int(ok)
                stats["__all__"]["format"] += int(bool(predicted))
                kinds[kind] += 1
                if kind == "call":
                    stats["__calls__"]["rows"] += 1
                    stats["__calls__"]["correct"] += int(ok)
                if essay and predicted:
                    essay_lengths.append(len(predicted))
        call_stats = stats.pop("__calls__", {"rows": 0, "correct": 0, "format": 0})
        all_stats = stats.pop("__all__", {"rows": 0, "correct": 0, "format": 0})
        entry = {
            "rows": all_stats["rows"],
            "correct": all_stats["correct"],
            "accuracy": round(all_stats["correct"] / max(1, all_stats["rows"]), 4),
            "format": all_stats["format"],
            "by_kind": {k: v for k, v in sorted(stats.items())},
            "score_types": dict(kinds),
            "call_rows": call_stats["rows"],
            "call_correct": call_stats["correct"],
            "call_accuracy": round(call_stats["correct"] / max(1, call_stats["rows"]), 4),
            "essay_length_p50": sorted(essay_lengths)[len(essay_lengths) // 2] if essay_lengths else 0,
        }
        report["files"][str(case_path)] = entry
        totals["rows"] += entry["rows"]
        totals["correct"] += entry["correct"]
        report["totals"][str(case_path)] = entry["accuracy"]
    report["totals"]["overall"] = round(totals["correct"] / max(1, totals["rows"]), 4)
    report["totals"]["rows"] = totals["rows"]
    out_path = ROOT / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"overall": report["totals"]["overall"], "rows": report["totals"]["rows"],
                      "files": {name: value["accuracy"] for name, value in report["files"].items()},
                      "report": str(out_path)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
