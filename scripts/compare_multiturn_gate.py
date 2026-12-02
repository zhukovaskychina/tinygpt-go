#!/usr/bin/env python3
"""Compare a candidate gate against the frozen zero-step parent gate.

Hard failures:
  - six ability: any case count drops > 5 (out of 100)
  - hops2/hops3: overall, per-class, or whole-group accuracy drops > 5 pp
  - final gate only: multiturn acceptance thresholds
Answer-position CE is reported but not used as a hard failure.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def frac(pair):
    return pair[0] / pair[1] if pair[1] else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline-ret", required=True)
    ap.add_argument("--candidate-ret", required=True)
    ap.add_argument("--baseline-mt", required=True)
    ap.add_argument("--candidate-mt", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--final", action="store_true")
    args = ap.parse_args()

    b = load(args.baseline_ret)
    c = load(args.candidate_ret)
    bm = load(args.baseline_mt)
    cm = load(args.candidate_mt)
    result = {"six": {}, "reasoning": {}, "multiturn": {}, "failures": []}

    for ability, cand in c["six_ability"].items():
        base = b["six_ability"].get(ability)
        if base is None:
            result["six"][ability] = {"candidate_cases": cand["cases_correct"],
                                      "baseline": None}
            continue
        drop = base["cases_correct"] - cand["cases_correct"]
        result["six"][ability] = {
            "baseline_cases": base["cases_correct"],
            "candidate_cases": cand["cases_correct"],
            "drop": drop,
            "threshold": 5,
            "pass": drop <= 5,
        }
        if drop > 5:
            result["failures"].append(f"six/{ability} drop {drop} > 5")

    for panel in ("hops2", "hops3"):
        base = b["reasoning"][panel]
        cand = c["reasoning"][panel]
        overall_drop = (base["accuracy"] - cand["accuracy"]) * 100
        group_base = base["groups_all_correct"] / base["groups"]
        group_cand = cand["groups_all_correct"] / cand["groups"]
        group_drop = (group_base - group_cand) * 100
        classes = {}
        for cls, (bc, bn) in base["by_class"].items():
            cc, cn = cand["by_class"].get(cls, (0, 1))
            drop = (bc / bn - cc / cn) * 100 if bn and cn else None
            classes[cls] = {"baseline": round(bc / bn, 4) if bn else None,
                            "candidate": round(cc / cn, 4) if cn else None,
                            "drop_pp": round(drop, 2) if drop is not None else None,
                            "pass": drop is None or drop <= 5}
            if drop is not None and drop > 5:
                result["failures"].append(f"{panel}/{cls} drop {drop:.2f}pp > 5")
        ce = {}
        for cls, base_ce in base["answer_ce"].items():
            cand_ce = cand["answer_ce"].get(cls, {})
            ce[cls] = {"baseline": base_ce["ce"], "candidate": cand_ce.get("ce"),
                       "delta": round(cand_ce.get("ce", 0) - base_ce["ce"], 4)
                       if cand_ce.get("ce") is not None else None}
        result["reasoning"][panel] = {
            "baseline_accuracy": base["accuracy"], "candidate_accuracy": cand["accuracy"],
            "overall_drop_pp": round(overall_drop, 2), "overall_pass": overall_drop <= 5,
            "baseline_group_all": round(group_base, 4), "candidate_group_all": round(group_cand, 4),
            "group_drop_pp": round(group_drop, 2), "group_pass": group_drop <= 5,
            "by_class": classes, "answer_ce": ce,
            "strict_format": [cand["strict_format"], cand["rows"]],
        }
        if overall_drop > 5:
            result["failures"].append(f"{panel} overall drop {overall_drop:.2f}pp > 5")
        if group_drop > 5:
            result["failures"].append(f"{panel} group all-correct drop {group_drop:.2f}pp > 5")

    for cat in cm["categories"]:
        cand = cm["categories"][cat]
        base = bm["categories"].get(cat)
        seg_rate = cand["segments_all_correct"] / cand["segments"] if cand["segments"] else 0
        entry = {
            "baseline_seg_all": base["segments_all_correct"] if base else None,
            "candidate_seg_all": cand["segments_all_correct"],
            "segments": cand["segments"], "seg_all_rate": round(seg_rate, 4),
            "check_accuracy": cand["check_accuracy"],
            "anaphora_accuracy": cand["anaphora_accuracy"],
            "state_recall_accuracy": cand["state_recall_accuracy"],
            "correction_correct_rate": cand["correction_correct_rate"],
            "correction_stale_free_rate": cand["correction_stale_free_rate"],
        }
        result["multiturn"][cat] = entry

    if args.final:
        state = result["multiturn"].get("state", {})
        if state.get("seg_all_rate", 0) < 0.80:
            result["failures"].append(f"state seg_all {state.get('seg_all_rate')} < 0.80")
        ana = result["multiturn"].get("anaphora", {}).get("anaphora_accuracy")
        if ana is None or ana < 0.85:
            result["failures"].append(f"anaphora {ana} < 0.85")
        ell = result["multiturn"].get("ellipsis", {}).get("check_accuracy")
        if ell is None or ell < 0.85:
            result["failures"].append(f"ellipsis {ell} < 0.85")
        corr = result["multiturn"].get("correction", {})
        if corr.get("correction_correct_rate") != 1.0:
            result["failures"].append(
                f"correction correct {corr.get('correction_correct_rate')} != 1.0")
        if corr.get("correction_stale_free_rate") != 1.0:
            result["failures"].append(
                f"correction stale-free {corr.get('correction_stale_free_rate')} != 1.0")

    result["status"] = "pass" if not result["failures"] else "fail"
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps({"status": result["status"], "failures": result["failures"]},
                     ensure_ascii=False, indent=2))
    raise SystemExit(0 if not result["failures"] else 1)


if __name__ == "__main__":
    main()
