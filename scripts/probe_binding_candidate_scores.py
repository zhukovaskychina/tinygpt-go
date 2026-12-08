"""Offline likelihood of each complete evidence name under the ordinary GPT on paired role queries."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
from statistics import mean, median
import sys

from audit_matched_binding_names import parse
from eval_binding_multihop import pad_right, sha
from eval_matched_binding_names import VIEWS, index


def choices(row):
    role, spans, gold = parse(row["question"])
    names = [row["question"][start:end] for start, end in spans]
    if role != row["slot"] or gold != row["answer"] or len(set(names)) != 4:
        raise ValueError(f"invalid four-name diagnostic row {row['id']}")
    return names


def score_options(torch, tg, model, enc, prefix, rows, device, *, options_for_row=choices):
    prompts, endings, keys = [], [], []
    newline = enc.encode("\n")[0]
    for row in rows:
        prompt = [tg.BOS] + enc.encode(prefix + "问：" + row["question"] + "\n答：答案：")
        for name in options_for_row(row):
            tail = enc.encode(name + "。")
            if len(prompt) + len(tail) > model.cfg["context"]:
                raise ValueError("candidate response exceeds context")
            prompts.append(prompt)
            endings.append(tail)
            keys.append((row["id"], name))
    inputs = pad_right(torch, [p + t for p, t in zip(prompts, endings, strict=True)], tg.EOS, device)
    logits = model(inputs)
    # Gather only the positions whose probabilities we need, then do full-vocabulary softmax in float32.
    batch_ids, positions, target_ids = [], [], []
    for i, (prompt, tail) in enumerate(zip(prompts, endings, strict=True)):
        for offset, token in enumerate(tail):
            batch_ids.append(i)
            positions.append(len(prompt) - 1 + offset)
            target_ids.append(token)
    dist = logits[batch_ids, positions].float().log_softmax(-1)
    token_lp = dist.gather(-1, torch.tensor(target_ids, device=device)[:, None]).flatten().tolist()
    stops = logits[range(len(keys)), [len(p) + len(t) - 1 for p, t in zip(prompts, endings, strict=True)]]
    stop_lp = stops.float().log_softmax(-1)[:, [newline, tg.EOS]].logsumexp(-1).tolist()
    scores = defaultdict(dict)
    cursor = 0
    for i, (key, name) in enumerate(keys):
        width = len(endings[i])
        scores[key][name] = sum(token_lp[cursor:cursor + width]) + stop_lp[i]
        cursor += width
    return scores


def unique_top(scores):
    top = max(scores.values())
    winners = [name for name, val in scores.items() if val == top]
    return winners[0] if len(winners) == 1 else None


def paired(first, second):
    a, b = first["gold"], second["gold"]
    x, y = first["scores"], second["scores"]
    if a == b or set(x) != set(y):
        raise ValueError("the two role queries must swap their gold names over identical evidence")
    return ((x[a] - x[b]) - (y[a] - y[b]), unique_top(x) == a and unique_top(y) == b)


def summarize(records):
    groups = {(r["view"], r["group"], r["slot"]): r for r in records}
    output = {}
    for v in VIEWS:
        rows = [r for r in records if r["view"] == v]
        by_slot = {}
        for slot in ("ordinal", "left", "right", "larger", "smaller"):
            sub = [r for r in rows if r["slot"] == slot]
            by_slot[slot] = {"rows": len(sub), "top1_gold": sum(unique_top(r["scores"]) == r["gold"] for r in sub)}
        by_pair = {}
        for a, b in (("left", "right"), ("larger", "smaller")):
            values = [paired(groups[v, r["group"], a], groups[v, r["group"], b]) for r in rows if r["slot"] == a]
            deltas = [delta for delta, _ in values]
            by_pair[f"{a}/{b}"] = {"scenes": len(values), "both_top1": sum(ok for _, ok in values),
                "positive_switch_log_odds": sum(d > 0 for d in deltas), "zero": sum(d == 0 for d in deltas),
                "median_switch_log_odds": median(deltas), "mean_switch_log_odds": mean(deltas)}
        output[v] = {"by_slot": by_slot, "by_pair": by_pair}
    return output


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ("pack", "model", "persona", "tools", "out"):
        ap.add_argument("--" + key, type=Path, required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--batch-questions", type=int, default=8)
    args = ap.parse_args()
    if args.batch_questions < 1:
        ap.error("batch-questions must be positive")
    cases = args.pack / "cases.jsonl"
    manifest = json.loads((args.pack / "manifest.json").read_bytes())
    if sha(cases) != manifest["case_sha256"]:
        raise ValueError("case SHA mismatch")
    all_rows = list(map(json.loads, cases.read_bytes().splitlines()))
    index(all_rows)
    rows = [r for r in all_rows if r["slot"] != "copy"]
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(args.tools))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    model = tg.GPT(cfg).to(args.device).eval()
    model.load_flat(flat)
    del flat
    prefix = tt.PREFIX.format(**json.loads(args.persona.read_bytes()))
    enc = tg.Encoder(vocab)
    inputs = {k: sha(p) for k, p in {"model": args.model, "cases": cases, "persona": args.persona,
        "scorer": Path(__file__), "parser": Path(__file__).with_name("audit_matched_binding_names.py"),
        "torch_gpt": Path(tg.__file__), "torch_train": Path(tt.__file__)}.items()}
    (args.out / "inputs.json").write_text(json.dumps({"sha256": inputs, "batch_questions": args.batch_questions,
        "device": args.device, "torch": str(torch.__version__), "protocol": "name plus full stop plus probability of either allowed stop after the gold answer prefix"}, indent=2), encoding="utf8")
    records = []
    raw = args.out / "raw.jsonl"
    with torch.inference_mode(), raw.open("x", encoding="utf8", newline="\n") as out:
        for start in range(0, len(rows), args.batch_questions):
            chunk = rows[start:start + args.batch_questions]
            scores = score_options(torch, tg, model, enc, prefix, chunk, args.device)
            for row in chunk:
                opts = scores[row["id"]]
                if not all(math.isfinite(val) for val in opts.values()):
                    raise ValueError("nonfinite likelihood")
                rec = {k: row[k] for k in ("id", "view", "group", "slot", "question")}
                rec.update(gold=row["answer"], scores=opts)
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                records.append(rec)
            if start % (args.batch_questions * 25) == 0:
                print(f"scored={len(records)}/{len(rows)}", flush=True)
    summary = {"views": summarize(records), "raw_sha256": sha(raw)}
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf8")
    print(f"finished rows={len(records)}", flush=True)


if __name__ == "__main__":
    main()
