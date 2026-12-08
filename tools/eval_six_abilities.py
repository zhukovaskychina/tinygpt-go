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
    "chat_mt": ("chat_mt.generalization.jsonl", 100, 256),
    "essay": ("essay.generalization.jsonl", 100, 1024),
    "tools": ("tools.generalization.jsonl", 100, 512),
    "cot": ("cot.generalization.jsonl", 100, 160),
}
# chat_mt 是后加的多轮集，默认不跑，避免旧数据目录缺文件。
DEFAULT_SETS = ",".join(name for name in SETS if name != "chat_mt")
ESSAY_RUBRIC = {"task": 40, "coherence": 25, "language": 20, "format": 15}
CHAT_RUBRIC = {"task": 50, "content": 30, "format": 20}


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text.strip())


def final_answer(text: str) -> str:
    """Take the text after the last 答案： marker (proof-format output)."""
    marker = "答案："
    if marker not in text:
        return text.strip()
    return text.rsplit(marker, 1)[1].strip().rstrip("。").strip()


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
    ap.add_argument("--sets", default=DEFAULT_SETS)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--repetition-penalty", type=float, default=0.0)
    ap.add_argument("--no-repeat-ngram", type=int, default=0)
    ap.add_argument("--penalty-window", type=int, default=64)
    ap.add_argument("--dump-pred", default="",
                    help="write per-row prompt/response JSONL for a judge")
    args = ap.parse_args(argv)
    selected = [name.strip() for name in args.sets.split(",") if name.strip()]
    if not selected or any(name not in SETS for name in selected):
        ap.error("--sets must be a comma-separated subset of known sets")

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
    full = {}
    dump = []

    for name in selected:
        fname, limit, tokens = SETS[name]
        rows = load_rows(Path(args.data_dir) / fname, limit)
        if name in ("tools", "chat", "chat_mt"):
            outputs = []
            last_histories = []
            with torch.inference_mode():
                for row in rows:
                    produced, history = [], prefix
                    last_history = history
                    for message in row["messages"]:
                        if message["role"] == "user":
                            history += "问：" + clean(message["content"], args.keep_tag) + "\n"
                        else:
                            last_history = history
                            p = [BOS] + enc.encode(history) + enc.encode("答：")
                            budget = generation_budget(cfg["context"], len(p), tokens)
                            out = tg.generate(model, enc, p, budget, {nl}, args.device,
                                              repetition_penalty=args.repetition_penalty,
                                              no_repeat_ngram=args.no_repeat_ngram,
                                              penalty_window=args.penalty_window)
                            pred = enc.decode(out[len(p):]).strip()
                            produced.append(pred)
                            history += "答：" + (message["content"] if name == "tools"
                                                 and args.tools_mode == "gold" else pred) + "\n"
                    outputs.append(produced)
                    last_histories.append(last_history)
                    raw.append(f"{name} | {json.dumps(produced, ensure_ascii=False)}")
            if name == "tools":
                summary[name] = score_tools(rows, outputs, mode=args.tools_mode)
            else:
                finals = [o[-1] if o else "" for o in outputs]
                summary[name] = score_chat(rows, finals)
                for row, hist, pred in zip(rows, last_histories, finals):
                    dump.append({"set": name, "id": row.get("id", ""),
                                 "prompt": hist[len(prefix):], "response": pred})
        elif name == "essay":
            prompts = [single_prompt(enc, prefix, row["messages"][0]["content"], args.keep_tag) for row in rows]
            budget = generation_budget(cfg["context"], max(len(p) for p in prompts), tokens)
            with torch.inference_mode():
                outs = tg.generate_batch(model, enc, prompts, budget, {nl}, args.device,
                                         args.batch_size,
                                         repetition_penalty=args.repetition_penalty,
                                         no_repeat_ngram=args.no_repeat_ngram,
                                         penalty_window=args.penalty_window)
            preds = [enc.decode(o[len(p):]).strip() for o, p in zip(outs, prompts)]
            summary[name] = score_essay(rows, preds, limit=budget)
            summary[name].update(requested_tokens=tokens, generation_budget=budget)
            full["essay"] = [
                {"question": rows[i]["messages"][0]["content"],
                 "gold": rows[i]["messages"][-1]["content"],
                 "pred": preds[i],
                 "chars": len(preds[i]),
                 "rubric": essay_rubric(preds[i]),
                 "truncated": len(preds[i]) >= budget}
                for i in range(len(rows))
            ]
            raw.extend(f"{name} | {p[:80]}" for p in preds)
            for row, pred in zip(rows, preds):
                dump.append({"set": name, "id": row.get("id", ""),
                             "prompt": row["messages"][0]["content"], "response": pred})
        else:
            prompts = [single_prompt(enc, prefix, row["messages"][0]["content"], args.keep_tag) for row in rows]
            budget = generation_budget(cfg["context"], max(len(p) for p in prompts), tokens)
            with torch.inference_mode():
                outs = tg.generate_batch(model, enc, prompts, budget, {nl}, args.device,
                                         args.batch_size,
                                         repetition_penalty=args.repetition_penalty,
                                         no_repeat_ngram=args.no_repeat_ngram,
                                         penalty_window=args.penalty_window)
            preds = [enc.decode(o[len(p):]).strip() for o, p in zip(outs, prompts)]
            exact = sum(norm(p) == norm(r["messages"][1]["content"]) for p, r in zip(preds, rows))
            ratio = sum(min(len(p), len(r["messages"][1]["content"])) /
                        max(len(p), len(r["messages"][1]["content"]), 1)
                        for p, r in zip(preds, rows)) / len(rows)
            summary[name] = {"rows": len(rows), "exact": exact,
                             "len_ratio": round(ratio, 3),
                             "requested_tokens": tokens, "generation_budget": budget}
            if name == "math":
                # Proof-format answers are scored on the final 答案： span;
                # `exact` above stays the strict whole-response number.
                summary[name]["answer_exact"] = sum(
                    norm(final_answer(p)) == norm(final_answer(r["messages"][1]["content"]))
                    for p, r in zip(preds, rows))
            raw.extend(f"{name} | {p[:80]}" for p in preds)

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
                                  + "\n".join(raw) + "\n", encoding="utf-8")
        if full:
            Path(str(args.out) + ".full.json").write_text(
                json.dumps(full, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.dump_pred:
        Path(args.dump_pred).write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in dump) + "\n",
            encoding="utf-8")


if __name__ == "__main__":
    main()
