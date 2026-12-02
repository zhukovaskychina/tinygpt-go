#!/usr/bin/env python3
"""Free-generation evaluation of 4-8 turn dialogues, gold and rolling history.

Reports, per category:
  - per-turn check accuracy,
  - whole-segment all-correct,
  - anaphora checks,
  - state recall (state update/query checks),
  - correction checks with no stale-value residue,
  - label accuracy by class for cross-turn transitive queries.

Gold history feeds the gold prefix; rolling history feeds the model's own prior
answers back into the next prompt.  Outputs raw per-check rows and a summary.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

import torch

from torch_gpt import BOS, Encoder, GPT, generate_batch, read_checkpoint

PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"
INT_RE = re.compile(r"-?\d+")


def encode_prompt(messages, enc, prefix):
    ids = [BOS]
    for i, msg in enumerate(messages):
        label = "问：" if i % 2 == 0 else "答："
        ids += enc.encode(label)
        ids += enc.encode(msg["content"] + "\n")
    pre = [BOS] + enc.encode(prefix)
    return pre + ids[1:] + enc.encode("答：")


def parse_number(text):
    nums = INT_RE.findall(text)
    return int(nums[-1]) if nums else None


def parse_name(text, candidates):
    best = None
    best_pos = None
    for name in candidates:
        pos = text.find(name)
        if pos >= 0 and (best_pos is None or pos < best_pos):
            best, best_pos = name, pos
    return best


def parse_label(text):
    t = text.strip()
    if "无法确定" in t or "不确定" in t or "不知道" in t or "说不准" in t:
        return "无法确定"
    if "不是" in t or "不对" in t or "不能" in t or "不会" in t or "否" in t:
        return "否"
    if "是" in t or "对" in t or "能" in t or "会" in t:
        return "是"
    return None


def score(check, pred):
    candidates = list(check.get("candidates") or [])
    stale = list(check.get("stale") or [])
    stale_hit = False
    if check["answer_type"] == "number":
        nums = [int(x) for x in INT_RE.findall(pred)]
        got = nums[-1] if nums else None
        ok = got == check["expected"]
        stale_hit = any(int(s) in nums for s in stale if isinstance(s, int))
    elif check["answer_type"] == "name":
        pool = candidates or ([check["expected"]] + [s for s in stale if isinstance(s, str)])
        got = parse_name(pred, pool)
        ok = got == check["expected"]
        stale_hit = any(isinstance(s, str) and s in pred for s in stale)
    elif check["answer_type"] == "label":
        got = parse_label(pred)
        ok = got == check["expected"]
    else:
        got, ok = None, False
    return ok and not stale_hit, got, stale_hit


def run_jobs(model, enc, jobs, tokens, device, batch_size):
    prompts = [j["prompt"] for j in jobs]
    outs = generate_batch(model, enc, prompts, tokens, {enc.encode("\n")[0]}, device, batch_size)
    results = []
    for job, out in zip(jobs, outs, strict=True):
        pred = enc.decode(out[len(job["prompt"]):]).strip()
        results.append(pred)
    return results


def summarize(rows, raw, mode):
    summary = collections.defaultdict(lambda: {
        "checks": 0, "checks_correct": 0, "segments": set(), "segments_all": 0,
        "anaphora_checks": 0, "anaphora_correct": 0,
        "state_checks": 0, "state_correct": 0,
        "correction_checks": 0, "correction_clean": 0, "correction_correct": 0,
        "by_turn": collections.Counter(), "by_turn_correct": collections.Counter(),
        "labels": collections.Counter(), "label_correct": collections.Counter(),
    })
    seg_ok = collections.defaultdict(lambda: collections.defaultdict(list))
    for item in raw:
        cat = item["category"]
        s = summary[cat]
        s["checks"] += 1
        s["checks_correct"] += int(item["ok"])
        s["segments"].add(item["id"])
        s["by_turn"][item["turn"]] += 1
        s["by_turn_correct"][item["turn"]] += int(item["ok"])
        seg_ok[cat][item["id"]].append(item["ok"])
        if item["kind"] == "anaphora" and item.get("anaphora_entity"):
            s["anaphora_checks"] += 1
            s["anaphora_correct"] += int(item["ok"])
        if cat == "state" and item["kind"] in ("state_update", "state_query"):
            s["state_checks"] += 1
            s["state_correct"] += int(item["ok"])
        if cat == "correction" and item.get("stale"):
            s["correction_checks"] += 1
            s["correction_clean"] += int(not item["stale_hit"])
            s["correction_correct"] += int(item["ok"])
        if item["answer_type"] == "label":
            s["labels"][item["expected"]] += 1
            s["label_correct"][item["expected"]] += int(item["ok"])
    out = {"mode": mode, "categories": {}}
    total_n = total_ok = 0
    for cat, s in summary.items():
        segs = len(s["segments"])
        all_ok = sum(1 for v in seg_ok[cat].values() if all(v))
        total_n += s["checks"]
        total_ok += s["checks_correct"]
        out["categories"][cat] = {
            "segments": segs,
            "segments_all_correct": all_ok,
            "checks": s["checks"],
            "checks_correct": s["checks_correct"],
            "check_accuracy": round(s["checks_correct"] / s["checks"], 4),
            "anaphora_checks": s["anaphora_checks"],
            "anaphora_accuracy": round(s["anaphora_correct"] / s["anaphora_checks"], 4)
            if s["anaphora_checks"] else None,
            "state_recall_checks": s["state_checks"],
            "state_recall_accuracy": round(s["state_correct"] / s["state_checks"], 4)
            if s["state_checks"] else None,
            "correction_checks": s["correction_checks"],
            "correction_stale_free_rate": round(s["correction_clean"] / s["correction_checks"], 4)
            if s["correction_checks"] else None,
            "correction_correct_rate": round(s["correction_correct"] / s["correction_checks"], 4)
            if s["correction_checks"] else None,
            "by_turn": {str(k): [s["by_turn_correct"][k], s["by_turn"][k]]
                        for k in sorted(s["by_turn"])},
            "labels": {k: [s["label_correct"][k], s["labels"][k]] for k in sorted(s["labels"])},
        }
    out["overall"] = {"checks": total_n, "checks_correct": total_ok,
                      "check_accuracy": round(total_ok / total_n, 4) if total_n else None}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tokens", type=int, default=48)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--limit", type=int, default=0, help="rows per category")
    ap.add_argument("--modes", default="gold,rolling")
    args = ap.parse_args()

    cfg, vocab, flat = read_checkpoint(args.model)
    model = GPT(cfg).to(args.device).eval()
    model.load_flat(flat)
    enc = Encoder(vocab)
    prefix = PREFIX.format(**json.loads(Path(args.persona).read_text(encoding="utf-8")))

    rows = [json.loads(line) for line in Path(args.data).read_text(encoding="utf-8").splitlines()
            if line.strip()]
    if args.limit:
        kept = collections.Counter()
        filtered = []
        for row in rows:
            if kept[row["category"]] < args.limit:
                filtered.append(row)
                kept[row["category"]] += 1
        rows = filtered
    checks_by_turn = {row["id"]: collections.defaultdict(list) for row in rows}
    for row in rows:
        for check in row["checks"]:
            checks_by_turn[row["id"]][check["turn"]].append(check)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    modes = set(args.modes.split(","))

    if "gold" in modes:
        jobs = []
        for row in rows:
            for i, msg in enumerate(row["messages"]):
                if msg["role"] != "assistant":
                    continue
                jobs.append({"id": row["id"], "category": row["category"], "turn": i // 2,
                             "prompt": encode_prompt(row["messages"][:i], enc, prefix)})
        preds = run_jobs(model, enc, jobs, args.tokens, args.device, args.batch_size)
        raw = []
        for job, pred in zip(jobs, preds, strict=True):
            for check in checks_by_turn[job["id"]].get(2 * job["turn"] + 1, []):
                ok, got, stale_hit = score(check, pred)
                raw.append({"id": job["id"], "category": job["category"], "turn": job["turn"],
                            "kind": check["kind"], "anaphora_entity": check.get("anaphora_entity"),
                            "answer_type": check["answer_type"],
                            "expected": check["expected"], "got": got, "pred": pred,
                            "ok": ok, "stale": check.get("stale", []), "stale_hit": stale_hit})
        (out / "gold.jsonl").write_text(
            "\n".join(json.dumps(x, ensure_ascii=False) for x in raw) + "\n", encoding="utf-8")
        (out / "gold-summary.json").write_text(
            json.dumps(summarize(rows, raw, "gold"), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")

    if "rolling" in modes:
        rolling = {row["id"]: [] for row in rows}
        raw = []
        max_turns = max(len(row["messages"]) // 2 for row in rows)
        for k in range(max_turns):
            jobs = []
            for row in rows:
                if len(row["messages"]) // 2 <= k:
                    continue
                rolling[row["id"]].append({"role": "user", "content": row["messages"][2 * k]["content"]})
                jobs.append({"id": row["id"], "category": row["category"], "turn": k,
                             "prompt": encode_prompt(rolling[row["id"]], enc, prefix)})
            preds = run_jobs(model, enc, jobs, args.tokens, args.device, args.batch_size)
            for job, pred in zip(jobs, preds, strict=True):
                rolling[job["id"]].append({"role": "assistant", "content": pred})
                for check in checks_by_turn[job["id"]].get(2 * job["turn"] + 1, []):
                    ok, got, stale_hit = score(check, pred)
                    raw.append({"id": job["id"], "category": job["category"], "turn": job["turn"],
                                "kind": check["kind"], "anaphora_entity": check.get("anaphora_entity"),
                                "answer_type": check["answer_type"],
                                "expected": check["expected"], "got": got, "pred": pred,
                                "ok": ok, "stale": check.get("stale", []), "stale_hit": stale_hit})
        (out / "rolling.jsonl").write_text(
            "\n".join(json.dumps(x, ensure_ascii=False) for x in raw) + "\n", encoding="utf-8")
        (out / "rolling-summary.json").write_text(
            json.dumps(summarize(rows, raw, "rolling"), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")

    for mode in ("gold-summary.json", "rolling-summary.json"):
        path = out / mode
        if path.exists():
            s = json.loads(path.read_text(encoding="utf-8"))
            print(f"\n[{s['mode']}]")
            for cat, m in s["categories"].items():
                print(f"{cat:11s} seg_all={m['segments_all_correct']}/{m['segments']} "
                      f"checks={m['checks_correct']}/{m['checks']} "
                      f"acc={m['check_accuracy']:.3f} "
                      f"ana={m['anaphora_accuracy']} state={m['state_recall_accuracy']} "
                      f"corr_clean={m['correction_stale_free_rate']} labels={m['labels']}")
            print("overall", s["overall"])


if __name__ == "__main__":
    main()
