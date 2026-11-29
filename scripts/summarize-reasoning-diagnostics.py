"""Optional offline report client. Does not train, generate, or alter a checkpoint."""
import argparse
import hashlib
import itertools
import json
from collections import defaultdict
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def score(rows):
    counts = defaultdict(lambda: {"correct": 0, "total": 0})
    for row in rows:
        case = row["case"]
        for key in ("all", "family/" + case["difficulty"],
                    "depth/" + str(case["proof_depth"]),
                    "family-depth/" + case["difficulty"] + "/" + str(case["proof_depth"]),
                    "label/" + case["answer"]):
            counts[key]["total"] += 1
            counts[key]["correct"] += int(row["correct"])
    return dict(counts)


def counterfactuals(report_path, input_path):
    metadata = {row["id"]: row for row in
                (json.loads(line) for line in Path(input_path).read_text(encoding="utf-8-sig").splitlines())}
    groups = defaultdict(list)
    for row in load(report_path)["results"]:
        case = metadata[row["case"]["id"]]
        groups[(case["group"], case["query_a"], case["query_b"], case["query_negated"])].append(row)
    pairs = []
    for siblings in groups.values():
        for a, b in itertools.combinations(siblings, 2):
            if a["case"]["fact_scene"] != b["case"]["fact_scene"] and a["case"]["answer"] != b["case"]["answer"]:
                pairs.append((a, b))
    return {"pairs": len(pairs), "both_correct": sum(a["correct"] and b["correct"] for a, b in pairs),
            "same_valid_prediction": sum(not a.get("error") and not b.get("error") and
                                         a["predicted"] == b["predicted"] for a, b in pairs)}


def paired(base_rows, variant_rows):
    base = {row["case"]["id"]: row for row in base_rows}
    if len(base) != len(base_rows) or len(variant_rows) != len(base_rows):
        raise ValueError("Paired evaluation has duplicate or missing rows")
    counts = defaultdict(lambda: {"total": 0, "base_correct": 0, "variant_correct": 0,
                                  "both_correct": 0, "same_valid_prediction": 0,
                                  "identical_output": 0})
    seen = set()
    for row in variant_rows:
        parent = row["case"]["parent_id"]
        if parent in seen:
            raise ValueError("Duplicate paired parent")
        seen.add(parent)
        original = base[parent]
        changed = original["case"]["question"] != row["case"]["question"]
        if changed != row["case"]["input_changed"] or original["case"]["answer"] != row["case"]["answer"]:
            raise ValueError("Paired lineage or answer mismatch")
        identical = all(original[key] == row[key] for key in
                        ("generated", "predicted", "correct", "stop_reason", "generated_tokens"))
        if not changed and not identical:
            raise ValueError("Identical-input greedy control changed its output")
        for key in ("all", "changed_inputs" if changed else "exact_controls"):
            entry = counts[key]
            entry["total"] += 1
            entry["base_correct"] += int(original["correct"])
            entry["variant_correct"] += int(row["correct"])
            entry["both_correct"] += int(original["correct"] and row["correct"])
            entry["same_valid_prediction"] += int(not original.get("error") and not row.get("error") and
                                                   original["predicted"] == row["predicted"])
            entry["identical_output"] += int(identical)
    if seen != set(base):
        raise ValueError("Paired parent set differs from base")
    return dict(counts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="out/reasoning-expansion/v2")
    args = parser.parse_args()
    root = Path(args.root)
    selection = load(root / "selection.json")
    evaluation = load(root / "sealed/evaluation.json")
    if evaluation["status"] != "completed" or len(evaluation["jobs"]) != 8:
        raise ValueError("Wait for all eight sealed evaluations")
    digest = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest(root / "selection.json") != evaluation["selection_sha256"]:
        raise ValueError("Selection changed after testing")
    for job in evaluation["jobs"]:
        if digest(job["report"]) != job["sha256"]:
            raise ValueError("Raw evaluation report changed")
    output = {"selection_sha256": evaluation["selection_sha256"], "tasks": {}}
    for task in ("size", "information"):
        selected = selection["selected"][task]
        winner = selected["candidate"]
        directory = root / winner["trial"]
        prefix = "step" + str(winner["selected_step"]).zfill(6)
        base = load(root / "sealed" / (task + "-base.json"))
        entry = {"trial": winner["trial"], "step": winner["selected_step"],
                 "foundation_gate": selected["foundation_gate"], "train": winner["train"], "dev": winner["dev"],
                 "sealed": score(base["results"]), "confusion": base["confusion"],
                 "scene_consistency": base["scene_consistency"],
                 "format_valid": sum(not row.get("error") for row in base["results"]),
                 "unknown_chars": sum(row["unknown_chars"] for row in base["results"]),
                 "stop_reasons": {}, "counterfactuals": {}, "paired": {}}
        for row in base["results"]:
            reason = row["stop_reason"]
            entry["stop_reasons"][reason] = entry["stop_reasons"].get(reason, 0) + 1
        for split, input_key in (("train", "training_data"), ("dev", "dev_data")):
            entry["counterfactuals"][split] = counterfactuals(directory / (prefix + "." + split + ".json"), winner[input_key])
        entry["counterfactuals"]["sealed"] = counterfactuals(root / "sealed" / (task + "-base.json"), base["cases"])
        for variant in ("reordered", "no-noise", "renamed"):
            entry["paired"][variant] = paired(base["results"], load(root / "sealed" / (task + "-" + variant + ".json"))["results"])
        output["tasks"][task] = entry
    destination = root / "sealed/summary.json"
    destination.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
