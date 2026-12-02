#!/usr/bin/env python3
"""Six-ability and reasoning retention panels for one checkpoint.

Panels:
  - six ability: frozen matrix cases (100 per ability), free generation.
  - hops2/hops3: balanced 是/否/无法确定 panels, 2000 two-row groups each.
  - answer-position CE at the gold first answer character.
Outputs summary.json and raw.jsonl for every generated turn.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

import torch
import torch.nn.functional as F

from torch_gpt import BOS, Encoder, GPT, generate_batch, read_checkpoint

PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"
INT_RE = re.compile(r"-?\d+")


def encode_prompt(messages, enc, prefix):
    ids = [BOS]
    for i, msg in enumerate(messages):
        label = "问：" if i % 2 == 0 else "答："
        ids += enc.encode(label) + enc.encode(msg["content"] + "\n")
    pre = [BOS] + enc.encode(prefix)
    return pre + ids[1:] + enc.encode("答：")


def normalize(text):
    return re.sub(r"\s+", "", text).strip()


def final_answer(text):
    matches = re.findall(r"答案：(.+?)。?$", text)
    return matches[-1] if matches else ""


def score_ability(target, predicted, essay):
    if target.startswith("推导："):
        return normalize(final_answer(predicted)) == normalize(final_answer(target))
    if essay:
        return 100 <= len(predicted) <= 1200 and len(set(predicted)) > 10
    if target.startswith("调用："):
        try:
            want = json.loads(target[3:])
        except json.JSONDecodeError:
            return False
        if not predicted.startswith("调用："):
            return False
        try:
            got = json.loads(predicted[3:])
        except json.JSONDecodeError:
            return False
        return got == want
    return normalize(predicted) == normalize(target)


def parse_label(text):
    t = text.strip()
    if "无法确定" in t or "不确定" in t or "不知道" in t:
        return "无法确定"
    if "不是" in t or "不对" in t or "否" in t:
        return "否"
    if "是" in t or "对" in t:
        return "是"
    return None


def run_batch(model, enc, prompts, tokens, device, batch_size):
    outs = generate_batch(model, enc, prompts, tokens, {enc.encode("\n")[0]}, device, batch_size)
    return [enc.decode(o[len(p):]).strip() for p, o in zip(prompts, outs, strict=True)]


def six_ability(model, enc, prefix, cases, device, batch_size, limit):
    by_ability = collections.defaultdict(list)
    for row in cases:
        by_ability[row["ability"]].append(row)
    jobs = collections.defaultdict(list)
    for ability, rows in by_ability.items():
        if limit:
            rows = rows[:limit]
        for row in rows:
            history = row["messages"]
            for i, msg in enumerate(history):
                if msg["role"] != "assistant":
                    continue
                jobs[ability].append((row["line"], i,
                                      encode_prompt(history[:i], enc, prefix), msg["content"]))
    summary = {}
    raw = []
    for ability, work in jobs.items():
        preds = run_batch(model, enc, [w[2] for w in work], 256, device, batch_size)
        by_case = collections.defaultdict(list)
        for (line, turn, _, target), pred in zip(work, preds, strict=True):
            ok = score_ability(target, pred, ability == "essay")
            by_case[line].append(ok)
            raw.append({"panel": "six", "ability": ability, "line": line, "turn": turn,
                        "target": target, "pred": pred, "ok": ok})
        summary[ability] = {"cases": len(by_case),
                            "cases_correct": sum(map(all, by_case.values())),
                            "turns": sum(map(len, by_case.values())),
                            "turns_correct": sum(sum(v) for v in by_case.values())}
        print("six", ability, summary[ability], flush=True)
    return summary, raw


def reasoning(model, enc, prefix, path, name, device, batch_size, limit):
    rows = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if r.get("answer") in ("是", "否", "无法确定")]
    if limit:
        rows = rows[:limit]
    prompts = [encode_prompt([r["messages"][0]], enc, prefix) for r in rows]
    preds = run_batch(model, enc, prompts, 64, device, batch_size)
    classes = collections.Counter()
    correct = collections.Counter()
    confusion = collections.Counter()
    groups = collections.defaultdict(list)
    strict = 0
    raw = []
    for row, pred in zip(rows, preds, strict=True):
        gold = row["answer"]
        got = parse_label(pred)
        ok = got == gold
        classes[gold] += 1
        correct[gold] += int(ok)
        confusion[(gold, got)] += 1
        groups[row["group"]].append(ok)
        strict += int(bool(re.match(r"^答案：[是否无法确定]+。$", pred)))
        raw.append({"panel": name, "id": row.get("id"), "gold": gold, "got": got,
                    "pred": pred, "ok": ok, "group": row.get("group")})
    whole = [v for v in groups.values() if len(v) >= 2]
    result = {
        "rows": len(rows),
        "correct": sum(correct.values()),
        "accuracy": round(sum(correct.values()) / max(1, len(rows)), 4),
        "by_class": {k: [correct[k], classes[k]] for k in ("是", "否", "无法确定") if classes[k]},
        "confusion": {f"{g}->{p if p is not None else '无法解析'}": n
                      for (g, p), n in sorted(confusion.items(),
                                              key=lambda x: (str(x[0][0]), str(x[0][1])))},
        "groups": len(whole),
        "groups_all_correct": sum(1 for v in whole if all(v)),
        "strict_format": strict,
    }
    print(name, result, flush=True)
    return result, raw, rows


def answer_ce(model, enc, prefix, rows, device, batch_size):
    probes = []
    for row in rows:
        user = row["messages"][0]["content"]
        gold = row["answer"]
        ids = ([BOS] + enc.encode(prefix) + enc.encode("问：") + enc.encode(user + "\n")
               + enc.encode("答：答案："))
        probes.append((gold, ids))
    stats = collections.defaultdict(lambda: {"n": 0, "ce": 0.0, "correct": 0})
    with torch.no_grad():
        for start in range(0, len(probes), batch_size):
            chunk = probes[start:start + batch_size]
            t = max(len(p[1]) for p in chunk)
            ids = torch.full((len(chunk), t), enc.encode("\n")[0], dtype=torch.long, device=device)
            pad = torch.zeros((len(chunk), t), dtype=torch.bool, device=device)
            for i, (_, p) in enumerate(chunk):
                ids[i, t - len(p):] = torch.tensor(p, device=device)
                pad[i, t - len(p):] = True
            pos = (torch.cumsum(pad.long(), dim=1) - 1).clamp(min=0)
            logits = model(ids, positions=pos, pad_mask=pad)[:, -1]
            for i, (gold, _) in enumerate(chunk):
                gid = enc.encode(gold)[0]
                ce = F.cross_entropy(logits[i][None], torch.tensor([gid], device=device)).item()
                pred = enc.decode([int(logits[i].argmax())])
                s = stats[gold]
                s["n"] += 1
                s["ce"] += ce
                s["correct"] += int(pred == gold)
    return {k: {"n": v["n"], "ce": round(v["ce"] / v["n"], 4),
                "argmax_correct": v["correct"]} for k, v in stats.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cases", required=True, help="six-ability cases.jsonl")
    ap.add_argument("--hops2", required=True)
    ap.add_argument("--hops3", required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--six-limit", type=int, default=100)
    ap.add_argument("--six-abilities", default="",
                    help="comma list; empty means all six")
    ap.add_argument("--reasoning-limit", type=int, default=4000)
    args = ap.parse_args()

    cfg, vocab, flat = read_checkpoint(args.model)
    model = GPT(cfg).to(args.device).eval()
    model.load_flat(flat)
    enc = Encoder(vocab)
    prefix = PREFIX.format(**json.loads(Path(args.persona).read_text(encoding="utf-8")))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    cases = [json.loads(l) for l in Path(args.cases).read_text(encoding="utf-8").splitlines()
             if l.strip()]
    if args.six_abilities:
        allowed = {x.strip() for x in args.six_abilities.split(",") if x.strip()}
        cases = [c for c in cases if c["ability"] in allowed]
    six, raw = six_ability(model, enc, prefix, cases, args.device, args.batch_size,
                           args.six_limit)
    panels = {}
    for name, path in (("hops2", args.hops2), ("hops3", args.hops3)):
        panels[name], panel_raw, rows = reasoning(model, enc, prefix, path, name,
                                                  args.device, args.batch_size,
                                                  args.reasoning_limit)
        panels[name]["answer_ce"] = answer_ce(model, enc, prefix, rows,
                                              args.device, args.batch_size)
        raw.extend(panel_raw)
    summary = {"model": args.model, "six_ability": six, "reasoning": panels,
               "deployment": False}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
    (out / "raw.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in raw) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
