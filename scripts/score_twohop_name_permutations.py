"""Summarize matched H name/roster edits from native full-vocabulary generations."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ("pack", "result", "out"):
        ap.add_argument("--" + k, required=True, type=Path)
    a = ap.parse_args()
    read = lambda p: json.loads(p.read_bytes())
    native = read(a.result / "inputs.json")
    manifest = read(a.pack / "manifest.json")
    source = a.pack / "degree-control-dev.jsonl"
    raw = a.result / "raw.jsonl"
    if not (native["cases"] == manifest["files"][source.name]["sha256"] == sha(source)
            and sha(raw) == read(a.result / "summary.json")["raw_sha256"]):
        raise ValueError("raw or cases hash differs")
    cases = {r["id"]: r for r in map(json.loads, source.read_bytes().splitlines())}
    cells = defaultdict(dict)
    for r in map(json.loads, raw.read_bytes().splitlines()):
        row = cases.pop(r["id"])
        origin, cond = row["scene"].split("/")
        key = (origin, row["view"], row["facet"])
        ok = r["output_ids"] == r["gold_ids"][:-2] and r["finish_reason"] in ("newline", "eos")
        if (cond not in manifest["conditions"] or key in cells[cond] or r["correct"] != ok
                or (row["question"], row["answer"]) != (r["question"], r["answer"])):
            raise ValueError("repetition, bad alignment or changed stopping criterion")
        cells[cond][key] = r
    if cases or set(cells) != set(manifest["conditions"]):
        raise ValueError("incomplete matrix")
    ref = cells["original"]
    result = {}
    for cond, items in cells.items():
        if len(items) != 96 or items.keys() != ref.keys():
            raise ValueError("incomplete contrast")
        stats, examples = Counter(), []
        for key, r in items.items():
            baseline = ref[key]
            stats["correct"] += r["correct"]
            stats["strict_format_stop"] += r["format_ok"] and r["finish_reason"] in ("newline", "eos")
            stats["output_changed"] += r["output_ids"] != baseline["output_ids"]
            stats["lost_correct"] += baseline["correct"] and not r["correct"]
            stats["gained_correct"] += r["correct"] and not baseline["correct"]
            if r["output_ids"] != baseline["output_ids"]:
                examples.append({"id": r["id"], "ref_id": baseline["id"], "orig": baseline["raw"], "after": r["raw"]})
        solved = {sc for sc in manifest["scenes"] if all(r["correct"] for (s, _, _), r in items.items() if s == sc)}
        ref_solved = {sc for sc in manifest["scenes"] if all(r["correct"] for (s, _, _), r in ref.items() if s == sc)}
        stats.update(all_six=len(solved), all_six_both=len(solved & ref_solved))
        by_label = {}
        for label in ("是", "否", "无法确定"):
            group = [r for r in items.values() if r["answer"] == label]
            if len(group) != 32:
                raise ValueError("unbalanced label")
            by_label[label] = {"correct": sum(r["correct"] for r in group), "n": 32,
                               "mean_conditional_CE": sum(r["three_class_ce"] for r in group) / len(group)}
        result[cond] = {"scenes": 16, "rows": 96, "counts": stats, "by_label": by_label,
                        "examples": examples, "solved_scene_ids": sorted(solved)}
    with a.out.open("x", encoding="utf8") as f:
        json.dump({"model_sha256": native["model"], "raw_sha256": sha(raw), "manifest_sha256": sha(a.pack / "manifest.json"),
                   "cases_sha256": sha(source), "conditions": result}, f, indent=2, ensure_ascii=False)
    print({c: s["counts"]["all_six"] for c, s in result.items()})


if __name__ == "__main__":
    main()
