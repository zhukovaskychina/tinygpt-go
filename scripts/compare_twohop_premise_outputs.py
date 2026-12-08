"""Compare paired native generations on the already frozen two-premise probes."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import fmean


PANELS = {
    "actual-first-visit": ("156f3c8e90399d45f2c164517bd4be67bcfb9277d18064b3cf422cbceba54d22", 320),
    "new-structure": ("e80d310a046cc1228b149e69620e1b9244a2af46878f7f75d7f96f251d0f2527", 160),
}
ROLES = {
    "first-descending", "first-ascending", "second-descending", "second-ascending",
    "conclusion-forward", "conclusion-reverse",
}


def sha(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def indexed(path):
    records = {}
    with path.open(encoding="utf8") as handle:
        for record in map(json.loads, handle):
            key = record["id"]
            if key in records:
                raise ValueError(f"duplicate row {key} in {path}")
            records[key] = record
    return records


def verified_run(directory, panel, cases):
    source = directory / f"{panel}-raw.jsonl"
    summary = json.loads((directory / "summary.json").read_bytes())[panel]
    raw = indexed(source)
    if sha(source) != summary["raw_sha256"] or raw.keys() != cases.keys():
        raise ValueError(f"wrong raw set in {directory}")
    for key, row in raw.items():
        if any(row[k] != cases[key][k] for k in ("role", "question", "answer", "group", "scene", "layout", "hops")):
            raise ValueError(f"changed scoring input {key}")
        strict = row["output_ids"] == row["gold_ids"][:-2] and row["finish_reason"] in ("eos", "newline")
        if strict != row["correct"]:
            raise ValueError(f"wrong exact/stop bit for {key}")
    inputs = json.loads((directory / "inputs.json").read_bytes())
    return raw, summary, inputs


def exact_pair(rows, left, right):
    wins = losses = both = neither = 0
    for ids in rows:
        a = all(left[i]["correct"] for i in ids)
        b = all(right[i]["correct"] for i in ids)
        if a and b:
            both += 1
        elif a:
            losses += 1
        elif b:
            wins += 1
        else:
            neither += 1
    return {"n": len(rows), "left": both + losses, "right": both + wins,
            "right_gain": wins, "right_loss": losses, "both_correct": both, "both_wrong": neither}


def row_summary(rows):
    return {"n": len(rows), "strict": sum(r["correct"] for r in rows),
            "format_stop": sum(r["format_ok"] and r["finish_reason"] in ("eos", "newline") for r in rows),
            "answer_ce": fmean(r["three_class_ce"] for r in rows),
            "predicted_unknown": sum(r["terminal_answer"] == "无法确定" for r in rows)}


def summarize(groups, left, right):
    stages = {"premises_all4": [], "conclusions_both": [], "all6": []}
    for g in groups:
        stages["premises_all4"].append([k for k in g if left[k]["hops"] == 1])
        stages["conclusions_both"].append([k for k in g if left[k]["hops"] == 2])
        if (len(stages["premises_all4"][-1]), len(stages["conclusions_both"][-1])) != (4, 2):
            raise ValueError("missing premise or conclusion")
        stages["all6"].append(g)
    scores = {stage: exact_pair(q, left, right) for stage, q in stages.items()}
    for name, questions in (("premise_rows", stages["premises_all4"]), ("conclusion_rows", stages["conclusions_both"])):
        ids = [key for g in questions for key in g]
        scores[name] = {label: row_summary([run[k] for k in ids]) for label, run in (("left", left), ("right", right))}
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--panel", choices=PANELS, required=True)
    parser.add_argument("--left", type=Path, required=True)
    parser.add_argument("--right", type=Path, required=True)
    parser.add_argument("--at-step", type=int, choices=(256, 1000, 3000, 6000), required=True,
                        help="Use this comparison horizon when identifying scheduled auxiliary prompts.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    expected, n = PANELS[args.panel]
    if sha(args.cases) != expected:
        raise ValueError("changed comparison questions")
    cases = indexed(args.cases)
    groups = defaultdict(list)
    for key, case in cases.items():
        groups[case["group"]].append(key)
    if len(groups) != n or len(cases) != n * 6:
        raise ValueError("incomplete frozen panel")
    left, base, left_inputs = verified_run(args.left, args.panel, cases)
    right, current, right_inputs = verified_run(args.right, args.panel, cases)
    for prop in ("greedy", "persona", "row_metrics", "scorer", "torch_gpt", "torch_train", "tokens", "batch", "device"):
        if left_inputs[prop] != right_inputs[prop]:
            raise ValueError(f"unmatched evaluation condition: {prop}")
    buckets = defaultdict(list)
    for ids in groups.values():
        src = [cases[k] for k in ids]
        if len(src) != 6 or {v["role"] for v in src} != ROLES or len({v["layout"] for v in src}) != 1:
            raise ValueError("not a complete six-question set")
        buckets["all"].append(ids)
        buckets["layout/" + src[0]["layout"]].append(ids)
        if args.panel == "actual-first-visit":
            eligible = [s["scheduled_aux_step"] for s in src if s["hops"] == 1 and s["scheduled_aux_step"] is not None]
            if max(s["source_step"] for s in src) > args.at_step or len(eligible) not in (0,4):
                raise ValueError("incomplete auxiliary schedule")
            effective = sum(step <= args.at_step for step in eligible)
            if effective not in (0,4):
                raise ValueError("split four questions across cutoff")
            key = "scheduled-four" if effective else "scheduled-none"
            buckets[key].append(ids)
            buckets[key + "/" + src[0]["layout"]].append(ids)
        else:
            buckets["name-cohort/" + src[0]["cohort"]].append(ids)
    if args.panel == "actual-first-visit" and (len(buckets["scheduled-four"]), len(buckets["scheduled-none"])) != (80,240):
        raise ValueError("changed optimizer exposure strata")
    results = {label: summarize(gs, left, right) for label, gs in buckets.items()}
    for name in ("premises_all4", "conclusions_both", "all6"):
        for role, stored in (("left",base), ("right",current)):
            if results["all"][name][role] != stored["all"]["groups"][name]:
                raise ValueError("recorded native summary differs from independent token-level totals")
    obj = {"deployment": False, "panel": args.panel, "at_step": args.at_step,
           "cases_sha256": expected, "left_checkpoint": left_inputs["checkpoint"], "right_checkpoint": right_inputs["checkpoint"],
           "left_raw_sha256": base["raw_sha256"], "right_raw_sha256": current["raw_sha256"], "slices": results}
    with args.out.open("x", encoding="utf8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, allow_nan=False)
    print(json.dumps(results["all"], ensure_ascii=False))


if __name__ == "__main__":
    main()
