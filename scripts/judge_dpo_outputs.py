#!/usr/bin/env python3
"""Score dumped essay/chat_mt outputs with the Qwen teacher as a judge.

Input JSONL rows: {"set": "...", "id": "...", "prompt": "...", "response": "..."}
(produced by eval_six_abilities.py --dump-pred). Each response gets 1-5 on
relevance / persona / coherence / repetition / length.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

AXES = ("relevance", "persona", "coherence", "repetition", "length")
PROMPT = """你是严格的语文老师。请给下面这个三年级学生的回答打分，每项 1-5 分：
relevance：是否切题；
persona：是否符合小学生人设；
coherence：是否连贯、不跑题；
repetition：是否没有复读（5=完全没有）；
length：长度是否合适。
只输出一行 JSON，不要解释：
{{"relevance":n,"persona":n,"coherence":n,"repetition":n,"length":n}}
【问题】
{prompt}
【回答】
{response}
"""


def load_rows(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def parse_scores(text):
    match = re.search(r"\{.*?\}", text, re.S)
    if not match:
        return None
    try:
        raw = json.loads(match.group(0))
        return {axis: max(1, min(5, int(raw[axis]))) for axis in AXES}
    except (ValueError, KeyError, TypeError):
        return None


def load_teacher(path, device):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    tok.padding_side = "left"
    load_kwargs = dict(attn_implementation="sdpa", local_files_only=True,
                       trust_remote_code=False, device_map={"": device})
    try:
        model = AutoModelForCausalLM.from_pretrained(
            path, dtype=torch.bfloat16, **load_kwargs)
    except TypeError:
        model = AutoModelForCausalLM.from_pretrained(
            path, torch_dtype=torch.bfloat16, **load_kwargs)
    model.eval()
    family = str(getattr(model.config, "model_type", ""))
    kwargs = {"enable_thinking": False} if "qwen3" in family else {}
    return tok, model, kwargs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--teacher", required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--max-new", type=int, default=96)
    ap.add_argument("--sets", default="essay,chat_mt")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    import torch
    wanted = {s.strip() for s in args.sets.split(",") if s.strip()}
    rows = [r for r in load_rows(args.input) if r.get("set") in wanted]
    if not rows:
        raise SystemExit("no rows for the requested sets")
    tok, model, kwargs = load_teacher(args.teacher, args.device)

    scored = []
    for start in range(0, len(rows), args.batch):
        chunk = rows[start:start + args.batch]
        prompts = [tok.apply_chat_template(
            [{"role": "system", "content": "你只输出一行 JSON。"},
             {"role": "user", "content": PROMPT.format(prompt=r.get("prompt", ""),
                                                       response=r.get("response", ""))}],
            tokenize=False, add_generation_prompt=True, **kwargs) for r in chunk]
        batch = tok(prompts, return_tensors="pt", padding=True).to(args.device)
        with torch.no_grad():
            out = model.generate(**batch, max_new_tokens=args.max_new, do_sample=False,
                                 eos_token_id=tok.eos_token_id,
                                 pad_token_id=tok.pad_token_id)
        for i, row in enumerate(chunk):
            text = tok.decode(out[i, batch["input_ids"].shape[1]:],
                              skip_special_tokens=True)
            scored.append({**row, "scores": parse_scores(text), "raw": text.strip()})
        print(f"judge {min(start + len(chunk), len(rows))}/{len(rows)}", flush=True)

    summary = {}
    for name in sorted({r["set"] for r in scored}):
        subset = [r for r in scored if r["set"] == name]
        ok = [r for r in subset if r["scores"]]
        summary[name] = {
            "rows": len(subset), "parsed": len(ok),
            "parse_errors": len(subset) - len(ok),
            **{axis: round(sum(r["scores"][axis] for r in ok) / len(ok), 3) if ok else None
               for axis in AXES},
        }
    report = {"created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
              "input": args.input, "teacher": args.teacher,
              "summary": summary}
    out = Path(args.out)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n"
                   + "\n".join(json.dumps(r, ensure_ascii=False) for r in scored) + "\n",
                   encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
