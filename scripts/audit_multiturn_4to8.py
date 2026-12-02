#!/usr/bin/env python3
"""Audit a multiturn split: regeneration, structure, pools, shortcuts, alignment.

Examples:
  python scripts/audit_multiturn_4to8.py --data data/multiturn-4to8/v1/dev.jsonl \
      --manifest data/multiturn-4to8/v1/dev.manifest.json --out out/multiturn-4to8/dev-audit.json
  python scripts/audit_multiturn_4to8.py --data <train.jsonl> --manifest <train.manifest.json> \
      --train-sample 5000 --dev data/multiturn-4to8/v1/dev.jsonl
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import multiturn_4to8_common as gen  # noqa: E402
import prepare_multiturn_4to8 as prep  # noqa: E402

ALL_NAMES = {
    "train": set(gen.TRAIN_F) | set(gen.TRAIN_M),
    "dev": set(gen.DEV_F) | set(gen.DEV_M),
    "sealed": set(gen.SEALED_F) | set(gen.SEALED_M),
}
INT_RE = re.compile(r"-?\d+")


def read_jsonl(path, limit=0):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rows.append(json.loads(line))
            if limit and len(rows) >= limit:
                break
    return rows


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def question_forms(rows):
    forms = {}
    names = set().union(*ALL_NAMES.values())
    for row in rows:
        for msg in row["messages"]:
            if msg["role"] != "user":
                continue
            text = re.sub(r"-?\d+", "N", msg["content"])
            for name in names:
                text = text.replace(name, "X")
            forms.setdefault(row["category"], set()).add(text)
    return {k: len(v) for k, v in forms.items()}


def copy_baselines(rows):
    """How often the answer is the last number/name already in prior context."""
    stats = collections.defaultdict(lambda: collections.Counter())
    for row in rows:
        for check in row["checks"]:
            # exclude the current user question; it may name the candidate entities
            prior = [m["content"] for m in row["messages"][:max(0, check["turn"] - 1)]]
            if check["answer_type"] == "number":
                nums = INT_RE.findall(" ".join(prior))
                ok = bool(nums) and int(nums[-1]) == check["expected"]
                stats[row["category"]]["number_n"] += 1
                stats[row["category"]]["number_copy"] += int(ok)
            elif check["answer_type"] == "name":
                pool = set().union(*ALL_NAMES.values())
                seen = [n for n in pool if any(n in text for text in prior)]
                # last mentioned candidate name
                last = None
                joined = " ".join(prior)
                for name in sorted(seen, key=lambda n: joined.rfind(n)):
                    if joined.rfind(name) >= 0:
                        last = name
                ok = last == check["expected"]
                stats[row["category"]]["name_n"] += 1
                stats[row["category"]]["name_copy"] += int(ok)
            elif check["answer_type"] == "label":
                stats[row["category"]]["label_n"] += 1
                stats[row["category"]]["label_" + str(check["expected"])] += 1
    out = {}
    for cat, s in stats.items():
        n = s["number_n"]
        ln = s["label_n"]
        majority = max((s[k] for k in s if k.startswith("label_") and k != "label_n"), default=0)
        out[cat] = {
            "number_checks": n,
            "number_copy_rate": round(s["number_copy"] / n, 4) if n else None,
            "name_checks": s["name_n"],
            "name_copy_rate": round(s["name_copy"] / s["name_n"], 4) if s["name_n"] else None,
            "label_checks": ln,
            "label_majority_rate": round(majority / ln, 4) if ln else None,
        }
    return out


def structure(rows):
    cats = collections.Counter(r["category"] for r in rows)
    turns = collections.Counter(r["turns"] for r in rows)
    kinds = collections.Counter(c["kind"] for r in rows for c in r["checks"])
    types = collections.Counter(c["answer_type"] for r in rows for c in r["checks"])
    bad = []
    for row in rows:
        n = len(row["messages"])
        if n % 2 or not (8 <= n <= 16):
            bad.append((row["id"], "turn_count"))
        for i, msg in enumerate(row["messages"]):
            if msg["role"] != ("user" if i % 2 == 0 else "assistant"):
                bad.append((row["id"], "alternation"))
                break
        if not row["checks"]:
            bad.append((row["id"], "no_checks"))
        for check in row["checks"]:
            if check["turn"] % 2 != 1 or check["turn"] >= n:
                bad.append((row["id"], "check_turn"))
                break
    return {"rows": len(rows), "categories": dict(cats), "turns": dict(sorted(turns.items())),
            "check_kinds": dict(kinds), "answer_types": dict(types),
            "max_chars": max(sum(len(m["content"]) for m in r["messages"]) for r in rows),
            "bad": bad[:20], "bad_count": len(bad)}


def pool_isolation(rows, split):
    own = ALL_NAMES[split]
    foreign = set().union(*(v for k, v in ALL_NAMES.items() if k != split))
    leaks = []
    for row in rows:
        text = " ".join(m["content"] for m in row["messages"])
        found = [n for n in foreign if n in text]
        if found:
            leaks.append((row["id"], found))
        for name in own:
            if name not in text:
                continue
    return {"foreign_names": leaks[:20], "foreign_count": len(leaks),
            "own_pool_size": len(own)}


def regenerate(rows, split, seed):
    mismatches = []
    for row in rows:
        seg = prep.build_segment(split, row["category"], row["base"], row["variant"],
                                 row["salt"], split if split != "train" else "train",
                                 seed, row.get("struct_salt", 0))
        if seg["messages"] != row["messages"]:
            mismatches.append((row["id"], "messages"))
            continue
        if split != "train" and (seg["checks"] != row["checks"] or seg["meta"] != row["meta"]):
            mismatches.append((row["id"], "checks"))
    return {"checked": len(rows), "mismatches": mismatches[:20], "mismatch_count": len(mismatches)}


def distribution(rows):
    return {
        "categories": dict(collections.Counter(r["category"] for r in rows)),
        "turns": dict(sorted(collections.Counter(r["turns"] for r in rows).items())),
        "answer_types": dict(collections.Counter(c["answer_type"] for r in rows for c in r["checks"])),
    }


def alignment(train_dist, dev_dist):
    def shares(counter):
        total = sum(counter.values())
        return {k: v / total for k, v in counter.items()} if total else {}
    diffs = {}
    for key in ("categories", "turns", "answer_types"):
        a, b = shares(train_dist[key]), shares(dev_dist[key])
        diffs[key] = {k: round(abs(a.get(k, 0) - b.get(k, 0)), 4) for k in set(a) | set(b)}
    max_diff = {k: max(v.values()) if v else 0.0 for k, v in diffs.items()}
    return {"max_share_gap": max_diff, "details": diffs}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--train-sample", type=int, default=0,
                    help="regenerate only this many rows (0 = all, use for dev/sealed)")
    ap.add_argument("--dev", default="", help="optional dev file for alignment")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    gen.check_pools()
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    split = manifest["split"]
    seed = manifest["seed"]
    rows = read_jsonl(args.data, args.limit)
    vocab = gen.vocab_chars(Path(args.data).parent / "vocabulary.txt") \
        if (Path(args.data).parent / "vocabulary.txt").exists() else None
    if vocab is None:
        vocab = set(open(prep.DEFAULT_VOCAB, encoding="utf-8").read())

    # Training rows omit checks to keep the file small.  Regenerate a sample and
    # attach its checks before scoring structure, shortcuts and alignment.
    audit_rows = rows
    if split == "train" and rows and "checks" not in rows[0]:
        n = args.train_sample or 20000
        stride = max(1, len(rows) // n)
        sampled = rows[::stride][:n]
        audit_rows = []
        for row in sampled:
            seg = prep.build_segment(split, row["category"], row["base"], row["variant"],
                                     row["salt"], "train", seed, row.get("struct_salt", 0))
            item = dict(row)
            item["checks"] = seg["checks"]
            item["meta"] = seg["meta"]
            audit_rows.append(item)

    result = {
        "data": str(args.data),
        "manifest": str(args.manifest),
        "split": split,
        "rows": len(rows),
        "checked_rows": len(audit_rows),
        "data_sha256": sha256_file(Path(args.data)),
        "manifest_data_sha256": manifest.get("data_sha256"),
        "structure": structure(audit_rows),
        "pools": pool_isolation(audit_rows, split),
        "regeneration": regenerate(audit_rows, split, seed),
        "question_forms": question_forms(audit_rows),
        "shortcut_baselines": copy_baselines(audit_rows),
    }
    result["vocab_missing"] = sorted({ch for r in audit_rows for m in r["messages"]
                                      for ch in m["content"] if ch not in vocab})[:50]
    if args.dev:
        dev_rows = read_jsonl(args.dev)
        result["alignment_vs_dev"] = alignment(distribution(audit_rows), distribution(dev_rows))

    failures = []
    if len(rows) != manifest["rows"]:
        failures.append(f"row count {len(rows)} != manifest {manifest['rows']}")
    if result["data_sha256"] != manifest.get("data_sha256"):
        failures.append("data sha256 != manifest")
    if result["structure"]["bad_count"]:
        failures.append(f"structure errors {result['structure']['bad_count']}")
    if result["pools"]["foreign_count"]:
        failures.append(f"foreign names {result['pools']['foreign_count']}")
    if result["regeneration"]["mismatch_count"]:
        failures.append(f"regeneration mismatches {result['regeneration']['mismatch_count']}")
    if result["vocab_missing"]:
        failures.append(f"out-of-vocab chars {result['vocab_missing']}")
    if split != "train":
        shares = result["structure"]["categories"].values()
        if max(shares) - min(shares) > 1:
            failures.append("category counts are not balanced")
        low = {k: v for k, v in result["question_forms"].items() if v < 8}
        if low:
            failures.append(f"categories with <8 question forms: {low}")
        for cat, s in result["shortcut_baselines"].items():
            limit = 0.62 if cat == "correction" else 0.25
            if s["number_copy_rate"] is not None and s["number_copy_rate"] > limit:
                failures.append(f"{cat} number copy rate {s['number_copy_rate']} > {limit}")
            if s["label_majority_rate"] is not None and s["label_majority_rate"] > 0.6:
                failures.append(f"{cat} label majority {s['label_majority_rate']} > 0.6")
    result["failures"] = failures
    result["status"] = "pass" if not failures else "fail"
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("split", "rows", "status", "failures")},
                     ensure_ascii=False, indent=2))
    print(json.dumps({"shortcuts": result["shortcut_baselines"],
                      "question_forms": result["question_forms"]}, ensure_ascii=False, indent=2))
    raise SystemExit(0 if not failures else 1)


if __name__ == "__main__":
    main()
