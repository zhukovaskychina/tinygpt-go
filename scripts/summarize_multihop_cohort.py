#!/usr/bin/env python3
"""Re-score complete, SHA-verified free-generation outputs for a frozen group cohort."""
import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from eval_binding_multihop import LABELS, load_rows, sha, summarize

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "out/held-name-exposure-20261201-v1/strict-cohorts/cohorts.json"
IDENTITY = ("group", "view", "slot", "style", "hops", "question", "answer")


def checked_file(path, expected, label):
    actual = sha(path)
    if actual != expected:
        raise ValueError(f"{label} SHA256 mismatch: expected {expected}, actual {actual}")
    return actual


def load_group_ids(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    ids = set(lines)
    if not ids or any(not x or x != x.strip() for x in ids) or len(ids) != len(lines):
        raise ValueError("empty, duplicate, or whitespace-padded group ID")
    return ids


def check_record(raw, case):
    if any(raw[k] != case[k] for k in IDENTITY):
        raise ValueError(f"raw row disagrees with frozen case: {case['id']}")
    label_task = case["slot"] in ("yes", "no", "unknown", "flip", "label")
    ce = raw["three_class_ce"]
    pred = raw["three_class_pred"]
    if label_task:
        if pred not in LABELS or ce is None or not math.isfinite(ce) or ce < 0:
            raise ValueError(f"invalid three-class score at {case['id']}")
    elif pred is not None or ce is not None:
        raise ValueError(f"unexpected label score at {case['id']}")
    if any(not math.isfinite(raw[k]) or raw[k] < 0 for k in ("gold_newline_ce", "gold_eos_after_newline_ce")):
        raise ValueError(f"invalid stop CE at {case['id']}")
    stop = raw["finish_reason"]
    gold = raw["gold_ids"]
    if stop not in ("eos", "newline", "length") or len(gold) < 3:
        raise ValueError(f"invalid generation record at {case['id']}")
    correct = raw["output_ids"] == gold[:-2] and stop != "length"
    if raw["correct"] is not correct or type(raw["format_ok"]) is not bool:
        raise ValueError(f"invalid exact/format flags at {case['id']}")
    if correct and (not raw["format_ok"] or raw["raw"] != case["messages"][1]["content"]):
        raise ValueError(f"incorrect generated text for exact row at {case['id']}")


def compute(eval_dir, cases_path, ids, cases_hash, frozen_total=None, frozen_support=None):
    policy = json.loads((eval_dir / "inputs.json").read_bytes())
    source_summary = json.loads((eval_dir / "summary.json").read_bytes())
    pack = policy["pack"]
    if pack not in ("paired", "binding") or policy["sha256"]["cases"] != cases_hash:
        raise ValueError("eval inputs do not match the frozen cases/pack")
    checked_file(cases_path, cases_hash, "cases")
    raw_path = eval_dir / "raw.jsonl"
    raw_hash = checked_file(raw_path, source_summary["raw_sha256"], "raw")
    # The evaluator normalizes paired views and validates the full group shape.
    cases = load_rows(cases_path, pack, set(), 0)
    by_id = {c["id"]: c for c in cases}
    if len(cases) != len(by_id):
        raise ValueError("duplicate ID in frozen cases")
    available = {c["group"] for c in cases}
    if not ids or ids - available or frozen_total is not None and len(available) != frozen_total:
        raise ValueError("missing cohort groups or frozen group-count mismatch")

    records = {}
    with raw_path.open(encoding="utf-8") as fh:
        for line in fh:
            item = json.loads(line)
            rid = item["id"]
            if rid not in by_id or rid in records:
                raise ValueError(f"unrecognized or duplicate raw ID: {rid}")
            check_record(item, by_id[rid])
            records[rid] = item
    if len(records) != len(by_id):
        raise ValueError(f"incomplete raw set: {len(by_id)-len(records)} missing rows")
    cells = defaultdict(set)
    for c in cases:
        cells[(c["hops"], c["style"])].add(c["group"])
    support = []
    selected_styles = Counter()
    for (hops, style), groups in sorted(cells.items()):
        count = len(groups & ids)
        selected_styles[style] += count
        support.append({"hops": hops, "style": style, "selected_groups": count, "full_groups": len(groups)})
    if frozen_support is not None:
        # Exposure registry calls the paired source "paired"; the decoder calls the same style "plain".
        actual = {"paired": len(ids)} if pack == "paired" else dict(+selected_styles)
        if actual != frozen_support:
            raise ValueError("frozen group list differs from registered style support")
    selected = [records[c["id"]] for c in cases if c["group"] in ids]
    return {"pack": pack, "eval_policy": policy, "full_rows": len(cases), "full_groups": len(available),
            "selected_rows": len(selected), "selected_groups": len(ids), "support_by_hops_style": support,
            "sha256": {"cases": cases_hash, "raw": raw_hash, "inputs": sha(eval_dir / "inputs.json"),
                       "source_summary": sha(eval_dir / "summary.json"), "summarizer": sha(Path(__file__)),
                       "metric_code": sha(Path(__file__).with_name("eval_binding_multihop.py"))},
            "metrics": summarize(selected, pack)}


def run(args):
    group_path = args.group_list
    total, support, registry_hash = None, None, None
    if args.cohort:
        registry_hash = sha(args.registry)
        if args.registry_sha256:
            checked_file(args.registry, args.registry_sha256, "registry")
        registry = json.loads(args.registry.read_bytes())
        pack = json.loads((args.eval_dir / "inputs.json").read_bytes())["pack"]
        entry = registry[{"paired": "twohop", "binding": "binding"}[pack]]
        registered = entry[args.cohort]
        listing = registered["all_entities_unseen_groups"]
        group_path = args.registry.parent / listing["file"]
        expected_groups, expected_cases = listing["sha256"], entry["sha256"]
        total, support = entry["all_groups"], registered["by_style"]
    else:
        if not args.group_list_sha256 or not args.cases_sha256:
            raise ValueError("supply --group-list-sha256 and --cases-sha256 for a custom cohort")
        expected_groups, expected_cases = args.group_list_sha256, args.cases_sha256
    checked_file(group_path, expected_groups, "group list")
    ids = load_group_ids(group_path)
    if args.cohort and len(ids) != listing["count"]:
        raise ValueError("registered group count mismatch")
    result = compute(args.eval_dir, args.cases, ids, expected_cases, total, support)
    result.update(cohort=args.cohort or "custom", group_list=group_path.name)
    result["sha256"]["group_list"] = expected_groups
    if registry_hash:
        result["sha256"]["registry"] = registry_hash
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--eval-dir", type=Path, required=True, help="full raw.jsonl, inputs.json and summary.json directory")
    ap.add_argument("--cases", type=Path, required=True)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--cohort", choices=("clean-only", "run1", "run1-and-clean"))
    mode.add_argument("--group-list", type=Path)
    ap.add_argument("--registry", type=Path, default=REGISTRY)
    ap.add_argument("--registry-sha256")
    ap.add_argument("--group-list-sha256")
    ap.add_argument("--cases-sha256")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    result = run(args)
    encoded = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with args.out.open("x", encoding="utf-8", newline="\n") as fh:
        fh.write(encoded)
    print(f"{result['cohort']} groups={result['selected_groups']}/{result['full_groups']} rows={result['selected_rows']}")


if __name__ == "__main__":
    main()
