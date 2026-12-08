#!/usr/bin/env python3
"""Build DPO pairs: Qwen teacher (chosen) vs current student sample (rejected).

Reads course rows, renders the same prompt format as SFT/eval
(persona prefix + 问：/答：), samples the student with temperature, asks the
teacher for a persona-consistent answer, and writes (prompt, chosen, rejected).

Runs on the GPU host; the student checkpoint is read with tools/torch_gpt.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"
SYSTEM = ("你是{name}，在{city}上小学{grade}，爸爸叫{father}。"
          "请始终以这个三年级小学生的第一人称说话，用简短自然的中文口语回答，"
          "不要提自己是AI或模型，不要用报告腔。")


def load_rows(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def render_input(messages):
    parts = []
    for i, msg in enumerate(messages):
        parts.append(("问：" if i % 2 == 0 else "答：") + msg["content"] + "\n")
    return "".join(parts) + "答："


def teacher_messages(persona, messages):
    system = SYSTEM.format(**persona)
    out = [{"role": "system", "content": system}]
    for msg in messages:
        out.append({"role": msg["role"], "content": msg["content"]})
    return out


def make_jobs(rows, kind, limit):
    jobs = []
    for row in rows:
        messages = row.get("messages") or []
        if kind == "mt":
            if len(messages) < 3 or messages[-1].get("role") != "assistant":
                continue
            if messages[-2].get("role") != "user":
                continue
            inputs = messages[:-1]
            category = "chat.mt.dpo"
            max_new, student_max = 256, 256
        else:
            if len(messages) != 2 or messages[0].get("role") != "user" \
                    or messages[1].get("role") != "assistant":
                continue
            inputs = messages[:1]
            category = "essay.dpo" if kind == "essay" else "chat.dpo"
            if kind == "essay":
                max_new, student_max = 1024, 1024
            else:
                max_new, student_max = 256, 256
        jobs.append({"id": row.get("id", f"{kind}-{len(jobs)}"), "category": category,
                     "inputs": inputs, "chosen": messages[-1]["content"],
                     "max_new": max_new, "student_max": student_max})
        if limit and len(jobs) >= limit:
            break
    return jobs


def load_student(args):
    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch
    import torch_gpt as tg
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    return torch, tg, tg.Encoder(vocab), model, cfg


def student_replies(torch, tg, enc, model, prefix, jobs, args):
    prompts = [[tg.BOS] + enc.encode(prefix) + enc.encode(render_input(j["inputs"]))
               for j in jobs]
    nl = enc.encode("\n")[0]
    outs, stops = [], []
    for start in range(0, len(prompts), args.student_batch):
        chunk = prompts[start:start + args.student_batch]
        chunk_jobs = jobs[start:start + args.student_batch]
        max_new = max(j["student_max"] for j in chunk_jobs)
        got, stop = tg.generate_batch(model, enc, chunk, max_new, {nl}, args.device,
                                      args.student_batch, temperature=args.temperature,
                                      top_p=args.top_p, return_stop=True)
        outs.extend(got)
        stops.extend(stop)
        print(f"student {min(start + len(chunk), len(prompts))}/{len(prompts)}", flush=True)
    return [enc.decode(out[len(p):]).strip() for out, p in zip(outs, prompts)], stops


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


def teacher_replies(tok, model, kwargs, persona, jobs, args):
    import torch
    texts = []
    for start in range(0, len(jobs), args.teacher_batch):
        chunk = jobs[start:start + args.teacher_batch]
        prompts = [tok.apply_chat_template(teacher_messages(persona, j["inputs"]),
                                           tokenize=False, add_generation_prompt=True,
                                           **kwargs) for j in chunk]
        batch = tok(prompts, return_tensors="pt", padding=True).to(args.device)
        with torch.no_grad():
            out = model.generate(**batch, max_new_tokens=max(j["max_new"] for j in chunk),
                                 do_sample=False, repetition_penalty=1.05,
                                 eos_token_id=tok.eos_token_id,
                                 pad_token_id=tok.pad_token_id)
        for i in range(len(chunk)):
            new = out[i, batch["input_ids"].shape[1]:]
            texts.append(tok.decode(new, skip_special_tokens=True).strip())
        print(f"teacher {min(start + len(chunk), len(jobs))}/{len(jobs)}", flush=True)
    return texts


def clean_answer(text):
    text = text.strip()
    for marker in ("答：", "回答："):
        if text.startswith(marker):
            text = text[len(marker):].strip()
        if text.endswith(marker):
            text = text[:-len(marker)].strip()
    return " ".join(text.split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="student checkpoint")
    ap.add_argument("--tools", default="tools")
    ap.add_argument("--persona", default="data/persona/rabbit.json")
    ap.add_argument("--chosen", choices=("gold", "teacher"), default="gold",
                    help="gold: curated assistant reply from the source rows; teacher: generate with Qwen")
    ap.add_argument("--teacher", default="")
    ap.add_argument("--essay-data", default="")
    ap.add_argument("--chat-data", default="")
    ap.add_argument("--mt-data", default="")
    ap.add_argument("--essay-limit", type=int, default=1000)
    ap.add_argument("--chat-limit", type=int, default=1000)
    ap.add_argument("--mt-limit", type=int, default=2000)
    ap.add_argument("--temperature", type=float, default=0.9)
    ap.add_argument("--top-p", type=float, default=0.95)
    ap.add_argument("--student-batch", type=int, default=32)
    ap.add_argument("--teacher-batch", type=int, default=8)
    ap.add_argument("--seed", type=int, default=20261207)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", default="")
    args = ap.parse_args()

    random.seed(args.seed)
    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PREFIX.format(**persona)
    torch, tg, enc, student, cfg = load_student(args)

    jobs = []
    sources = [("essay", args.essay_data, args.essay_limit),
               ("chat", args.chat_data, args.chat_limit),
               ("mt", args.mt_data, args.mt_limit)]
    for kind, path, limit in sources:
        if not path:
            continue
        got = make_jobs(load_rows(path), kind, limit)
        print(f"source={kind} path={path} jobs={len(got)}", flush=True)
        jobs.extend(got)
    if not jobs:
        raise SystemExit("no input rows")

    rejected, rejected_eos = student_replies(torch, tg, enc, student, prefix, jobs, args)
    if args.chosen == "gold":
        chosen = [clean_answer(j["chosen"]) for j in jobs]
    else:
        if not args.teacher:
            raise SystemExit("--chosen teacher requires --teacher")
        tok, teacher, kwargs = load_teacher(args.teacher, args.device)
        chosen = teacher_replies(tok, teacher, kwargs, persona, jobs, args)

    counts = {}
    skipped = {"empty_chosen": 0, "empty_rejected": 0, "equal": 0,
               "out_of_vocab": 0, "too_long": 0}
    rows = []
    for job, ch, rej, rej_eos in zip(jobs, chosen, rejected, rejected_eos):
        ch = clean_answer(ch)
        rej = clean_answer(rej)
        if not ch:
            skipped["empty_chosen"] += 1
            continue
        if not rej:
            skipped["empty_rejected"] += 1
            continue
        if ch == rej:
            skipped["equal"] += 1
            continue
        limit = 1200 if job["category"] == "essay.dpo" else 400
        if len(ch) > limit or len(rej) > limit:
            skipped["too_long"] += 1
            continue
        if any(ch_ not in enc.ids for ch_ in ch):
            skipped["out_of_vocab"] += 1
            continue
        rows.append({"id": job["id"], "category": job["category"],
                     "prompt": render_input(job["inputs"]),
                     "chosen": ch, "rejected": rej,
                     "rejected_eos": bool(rej_eos)})
        counts[job["category"]] = counts.get(job["category"], 0) + 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                   encoding="utf-8")
    manifest = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "student": {"path": args.model, "sha256": sha256_file(args.model)},
        "chosen": args.chosen, "teacher": args.teacher or None,
        "persona": args.persona,
        "temperature": args.temperature, "top_p": args.top_p,
        "counts": counts, "skipped": skipped,
        "total": len(rows), "out": str(out), "out_sha256": sha256_file(out),
        "deployment": False,
    }
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    if args.manifest:
        Path(args.manifest).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")


if __name__ == "__main__":
    main()
