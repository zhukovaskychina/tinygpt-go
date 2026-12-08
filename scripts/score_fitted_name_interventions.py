"""Pair native answers on identical fit-source graphs before and after renaming."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import fmean

from eval_binding_multihop import sha


def rows(path):
    with path.open(encoding="utf8") as handle:
        return [json.loads(line) for line in handle]


def read_run(directory, cases, reference):
    inputs = json.loads((directory / "inputs.json").read_bytes())
    report = json.loads((directory / "summary.json").read_bytes())
    raw_path = directory / "raw.jsonl"
    raw = rows(raw_path)
    same_fields = ("model", "persona", "scorer", "greedy_and_CE", "torch_gpt", "torch_train", "tokens", "batch_size")
    if any(inputs[k] != reference[k] for k in same_fields):
        raise ValueError("checkpoint, inference settings, or native scorer differ")
    if inputs["cases"] != sha(cases) or sha(raw_path) != report["raw_sha256"]:
        raise ValueError("case or raw digest mismatch")
    registry = {case["id"]: case for case in rows(cases)}
    if len(raw) != len({r["id"] for r in raw}):
        raise ValueError("duplicate scored row")
    for result in raw:
        case = registry[result["id"]]
        if any(case[k] != result[k] for k in ("question", "answer", "representation", "cell", "world", "scene")):
            raise ValueError("scored row disagrees with frozen source")
        exact = result["output_ids"] == result["gold_ids"][:-2] and result["finish_reason"] in ("eos", "newline")
        if result["correct"] != exact:
            raise ValueError("strict correctness bit differs from generated output")
    return {r["id"]: r for r in raw}, report["raw_sha256"]


def compare(base, edited, gold):
    groups = defaultdict(list)
    triples = defaultdict(list)
    for case in gold:
        key = case["id"]
        groups[case["scene"]].append(key)
        triples[case["scene"], case["representation"], case["cell"]].append(key)
    if any(len(g) != 12 for g in groups.values()) or any(len(g) != 3 for g in triples.values()):
        raise ValueError("incomplete scene or fixed-question group")
    def retained(units):
        old = {k for k, ids in units.items() if all(base[i]["correct"] for i in ids)}
        new = {k for k, ids in units.items() if all(edited[i]["correct"] for i in ids)}
        return {"source_correct": len(old), "edited_correct": len(new), "both_correct": len(old & new), "total": len(units)}
    ids = [r["id"] for r in gold]
    metrics = {"scene": retained(groups), "fixed_query": retained(triples), "row": retained({i: [i] for i in ids})}
    metrics["same_output_tokens_and_stop"] = sum(
        (base[i]["output_ids"], base[i]["finish_reason"]) == (edited[i]["output_ids"], edited[i]["finish_reason"]) for i in ids)
    metrics["format_and_stop"] = sum(edited[i]["format_ok"] and edited[i]["finish_reason"] in ("eos", "newline") for i in ids)
    metrics["mean_three_class_ce"] = fmean(edited[i]["three_class_ce"] for i in ids)
    metrics["mean_full_vocab_first_ce"] = fmean(edited[i]["answer_token_ce"][0] for i in ids)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "original", "cases", "evals", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    gold = rows(args.source)
    reference = json.loads((args.original / "inputs.json").read_bytes())
    gpu, original_sha = read_run(args.original, args.source, reference)
    cpu, check_sha = read_run(args.evals / "reference36", args.source, reference)
    if len(cpu) != 36 or any(cpu[i]["output_ids"] != gpu[i]["output_ids"] or
                              cpu[i]["finish_reason"] != gpu[i]["finish_reason"] for i in cpu):
        raise ValueError("cross-device reference outputs changed")
    base, full_cpu_sha = read_run(args.evals / "reference1440", args.source, reference)
    if len(base) != 1440 or base.keys() != gpu.keys():
        raise ValueError("incomplete same-device reference")
    device_matches = sum((base[i]["output_ids"], base[i]["finish_reason"]) ==
                         (gpu[i]["output_ids"], gpu[i]["finish_reason"]) for i in base)
    result = {"checkpoint": reference["model"], "original_raw_sha256": original_sha,
              "cpu_reference_raw_sha256": check_sha, "matched_reference_rows": len(cpu),
              "cpu_full_reference_raw_sha256": full_cpu_sha, "full_reference_matches": device_matches,
              "full_reference_max_ce_difference": max(abs(base[i]["three_class_ce"] - gpu[i]["three_class_ce"]) for i in base),
              "cases_audit_sha256": sha(args.cases / "audit.json"), "panels": {}}
    for mode in ("original", "query", "others", "both"):
        if mode == "original":
            scores, raw_sha = base, full_cpu_sha
        else:
            scores, raw_sha = read_run(args.evals / mode, args.cases / mode / "fit.jsonl", reference)
        if len(gold) != 1440 or scores.keys() != base.keys() or len(scores) != len(gold):
            raise ValueError("incomplete comparison")
        panel = {"raw_sha256": raw_sha, "all": compare(base, scores, gold)}
        for layout in sorted({case["layout"] for case in gold}):
            panel[layout] = compare(base, scores, [case for case in gold if case["layout"] == layout])
        result["panels"][mode] = panel
    with args.out.open("x", encoding="utf8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    for mode, panel in result["panels"].items():
        print(mode, json.dumps(panel["all"], ensure_ascii=False))


if __name__ == "__main__":
    main()
