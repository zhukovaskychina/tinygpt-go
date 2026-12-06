#!/usr/bin/env python3
"""Six-ability evaluator: multi-turn tools/chat, essay budget and rubrics.

Importing this module must not parse argv or load a model. Model/torch loading
happens only inside main().
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TAG = re.compile(r"^【[^】]{1,4}】")
PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"
BOS = 0  # matches torch_gpt.BOS; asserted in main
SETS = {
    "math": ("math.generalization.jsonl", 100, 96),
    "reasoning": ("reasoning.generalization.jsonl", 100, 96),
    "chat": ("chat.generalization.jsonl", 100, 512),
    "essay": ("essay.generalization.jsonl", 100, 1024),
    "tools": ("tools.generalization.jsonl", 100, 512),
    "cot": ("cot.generalization.jsonl", 100, 160),
}
ESSAY_RUBRIC = {"task": 40, "coherence": 25, "language": 20, "format": 15}
CHAT_RUBRIC = {"task": 50, "content": 30, "format": 20}


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text.strip())


def clean(text: str, keep_tag: bool) -> str:
    return text if keep_tag else TAG.sub("", text, count=1)


def generation_budget(context: int, prompt_len: int, requested: int) -> int:
    """Clamp output tokens so prompt + generation stays inside the model context."""
    return max(1, min(requested, context - prompt_len - 1))


def tool_turn_equal(pred: str, gold: str) -> bool:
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


def score_tools(rows: list[dict], outputs: list[list[str]], mode: str = "rolling") -> dict:
    if len(rows) != len(outputs):
        raise ValueError("rows and outputs differ")
    full = final = turns = 0
    for row, pred in zip(rows, outputs):
        gold = [m["content"] for m in row["messages"] if m["role"] == "assistant"]
        if len(pred) != len(gold):
            raise ValueError("assistant-turn count mismatch")
        correct = [tool_turn_equal(p, g) for p, g in zip(pred, gold)]
        full += int(all(correct))
        final += int(correct[-1])
        turns += len(gold)
    return {"mode": mode, "rows": len(rows), "full_correct": full,
            "final_correct": final, "turns_checked": turns}


def essay_rubric(text: str) -> dict:
    n = len(text.strip())
    sentences = len(re.findall(r"[。！？]", text))
    unique = len(set(text))
    task = 4 if n >= 40 else (3 if n >= 20 else (2 if n else 0))
    coherence = 4 if sentences >= 5 else (3 if sentences >= 3 else (2 if sentences >= 1 else 0))
    language = 4 if unique >= 80 else (3 if unique >= 40 else (2 if unique >= 15 else 1 if n else 0))
    fmt = 4 if 40 <= n <= 900 else (3 if n else 0)
    score = (task / 4 * ESSAY_RUBRIC["task"] + coherence / 4 * ESSAY_RUBRIC["coherence"]
             + language / 4 * ESSAY_RUBRIC["language"] + fmt / 4 * ESSAY_RUBRIC["format"])
    return {"task": task, "coherence": coherence, "language": language,
            "format": fmt, "score": round(score, 2)}


def chat_rubric(pred: str, gold: str) -> dict:
    p, g = norm(pred), norm(gold)
    task = 2 if p and (p == g or g in p or p in g) else (1 if p else 0)
    content = 2 if p == g else (1 if p and min(len(p), len(g)) / max(len(p), len(g), 1) >= .5 else 0)
    fmt = 2 if p and "：" * 5 not in p else (1 if p else 0)
    score = (task / 2 * CHAT_RUBRIC["task"] + content / 2 * CHAT_RUBRIC["content"]
             + fmt / 2 * CHAT_RUBRIC["format"])
    return {"task": task, "content": content, "format": fmt, "score": round(score, 2)}


def score_essay(rows: list[dict], outputs: list[str], limit: int | None = None) -> dict:
    exact = 0
    rubric_sum = 0.0
    truncated = 0
    for row, pred in zip(rows, outputs):
        target = row["messages"][-1]["content"].strip()
        exact += int(norm(pred) == norm(target))
        rubric_sum += essay_rubric(pred)["score"]
        if limit is not None and len(pred) >= limit:
            truncated += 1
    n = len(rows)
    return {"rows": n, "exact": exact, "rubric_mean": round(rubric_sum / n, 2) if n else 0,
            "truncated": truncated}


def score_chat(rows: list[dict], outputs: list[str]) -> dict:
    exact = 0
    rubric_sum = 0.0
    for row, pred in zip(rows, outputs):
        target = row["messages"][-1]["content"].strip()
        exact += int(norm(pred) == norm(target))
        rubric_sum += chat_rubric(pred, target)["score"]
    n = len(rows)
    return {"rows": n, "exact": exact,
            "rubric_mean": round(rubric_sum / n, 2) if n else 0}


def single_prompt(enc, prefix: str, user: str, keep_tag: bool) -> list[int]:
    return [BOS] + enc.encode(prefix) + enc.encode("问：") + enc.encode(clean(user, keep_tag) + "\n") + enc.encode("答：")


def load_rows(path: Path, limit: int) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()][:limit]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data-dir", default="data/generalization-7m/v1")
    ap.add_argument("--persona", default="data/persona/rabbit.json")
    ap.add_argument("--tools", default="tools")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--out", default="")
    ap.add_argument("--keep-tag", action="store_true")
    ap.add_argument("--tools-mode", choices=("rolling", "gold"), default="rolling")
    ap.add_argument("--sets", default=",".join(SETS))
    ap.add_argument("--batch-size", type=int, default=32)
    args = ap.parse_args(argv)
    selected = [name.strip() for name in args.sets.split(",") if name.strip()]
    if not selected or any(name not in SETS for name in selected):
        ap.error("--sets must be a comma-separated subset of the six abilities")

    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch
    import torch_gpt as tg

    if tg.BOS != BOS:
        raise SystemExit(f"BOS mismatch: torch_gpt={tg.BOS}, evaluator={BOS}")
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    enc = tg.Encoder(vocab)
    prefix = PREFIX.format(**json.loads(Path(args.persona).read_text(encoding="utf-8")))
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    nl = enc.encode("\n")[0]
    summary = {}
    raw = []

    for name in selected:
        fname, limit, tokens = SETS[name]
        rows = load_rows(Path(args.data_dir) / fname, limit)
        if name in ("tools", "chat"):
            outputs = []
            with torch.inference_mode():
                for row in rows:
                    produced, history = [], prefix
                    for message in row["messages"]:
                        if message["role"] == "user":
                            history += "问：" + clean(message["content"], args.keep_tag) + "\n"
                        else:
                            p = [BOS] + enc.encode(history) + enc.encode("答：")
                            budget = generation_budget(cfg["context"], len(p), tokens)
                            out = tg.generate(model, enc, p, budget, {nl}, args.device)
                            pred = enc.decode(out[len(p):]).strip()
                            produced.append(pred)
                            history += "答：" + (message["content"] if name == "tools"
                                                 and args.tools_mode == "gold" else pred) + "\n"
                    outputs.append(produced)
                    raw.append(f"{name} | {json.dumps(produced, ensure_ascii=False)}")
            if name == "tools":
                summary[name] = score_tools(rows, outputs, mode=args.tools_mode)
            else:
                finals = [o[-1] if o else "" for o in outputs]
                summary[name] = score_chat(rows, finals)
        elif name == "essay":
            prompts = [single_prompt(enc, prefix, row["messages"][0]["content"], args.keep_tag) for row in rows]
            budget = generation_budget(cfg["context"], max(len(p) for p in prompts), tokens)
            with torch.inference_mode():
                outs = tg.generate_batch(model, enc, prompts, budget, {nl}, args.device, args.batch_size)
            preds = [enc.decode(o[len(p):]).strip() for o, p in zip(outs, prompts)]
            summary[name] = score_essay(rows, preds, limit=budget)
            summary[name].update(requested_tokens=tokens, generation_budget=budget)
            raw.extend(f"{name} | {p[:80]}" for p in preds)
        else:
            prompts = [single_prompt(enc, prefix, row["messages"][0]["content"], args.keep_tag) for row in rows]
            budget = generation_budget(cfg["context"], max(len(p) for p in prompts), tokens)
            with torch.inference_mode():
                outs = tg.generate_batch(model, enc, prompts, budget, {nl}, args.device, args.batch_size)
            preds = [enc.decode(o[len(p):]).strip() for o, p in zip(outs, prompts)]
            exact = sum(norm(p) == norm(r["messages"][1]["content"]) for p, r in zip(preds, rows))
            ratio = sum(min(len(p), len(r["messages"][1]["content"])) /
                        max(len(p), len(r["messages"][1]["content"]), 1)
                        for p, r in zip(preds, rows)) / len(rows)
            summary[name] = {"rows": len(rows), "exact": exact,
                             "len_ratio": round(ratio, 3),
                             "requested_tokens": tokens, "generation_budget": budget}
            raw.extend(f"{name} | {p[:80]}" for p in preds)

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
                                  + "\n".join(raw) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
