#!/usr/bin/env python3
"""Heuristic baselines per task family: a family with a strong baseline cannot
be evidence of rule learning.

Numeric answers  : sum of all integers, first integer, last integer,
                   sum of integers that follow 多/高/远/重/大
Three-class     : constant 是 / 否 / 无法确定
Name answers    : first name, last name, first integer
"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

NUM = re.compile(r"\d+")
DIFF = re.compile(r"(?:多|高|远|重|大)(\d+)")
NAME = re.compile(r"[一-鿿]{2}")


def numeric(text):
    m = re.match(r"(\d+)", text)
    return int(m.group(1)) if m else None


def audit(path):
    stats = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        q, ans = row["messages"][0]["content"], row["answer"]
        nums = [int(x) for x in NUM.findall(q)]
        diffs = [int(x) for x in DIFF.findall(q)]
        key = f"{row['task']}/{row['category']}"
        guesses = {}
        want = numeric(ans)
        if want is not None:
            guesses["sum_all"] = sum(nums) if nums else None
            guesses["first_num"] = nums[0] if nums else None
            guesses["last_num"] = nums[-1] if nums else None
            guesses["sum_diffs"] = sum(diffs) if diffs else None
            for name, g in guesses.items():
                if g is not None:
                    stats[key][name][0] += int(g == want)
                    stats[key][name][1] += 1
        elif ans in ("是", "否", "无法确定"):
            for c in ("是", "否", "无法确定"):
                stats[key][f"const_{c}"][0] += int(ans == c)
                stats[key][f"const_{c}"][1] += 1
        else:
            names = NAME.findall(q)
            guesses = {"first_name": names[0] if names else None,
                       "last_name": names[-1] if names else None}
            for name, g in guesses.items():
                if g is not None:
                    stats[key][name][0] += int(g == ans)
                    stats[key][name][1] += 1
            if nums:
                stats[key]["first_num"][0] += int(nums[0] == numeric(ans) if numeric(ans) else 0)
                stats[key]["first_num"][1] += 1
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus", help="directory holding dev.jsonl / holdout.jsonl")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    root = Path(args.corpus)
    for split in ("dev", "holdout"):
        path = root / f"{split}.jsonl"
        if not path.exists():
            continue
        print(f"== {split}")
        stats = audit(path)
        for key in sorted(stats):
            parts = []
            for name, (hit, n) in sorted(stats[key].items()):
                if n:
                    parts.append(f"{name}={hit}/{n}({hit/n:.0%})")
            flag = ""
            for name, (hit, n) in stats[key].items():
                if n >= 20 and hit / n > 0.5 and name != "const_是":
                    flag = "  <-- shortcut"
                    break
            print(f"{key:34s} " + " ".join(parts) + flag)
    if args.out:
        Path(args.out).write_text("see stdout\n", encoding="utf-8")


if __name__ == "__main__":
    main()
