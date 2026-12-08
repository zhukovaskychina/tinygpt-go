"""Verify I's binary draw trace by independent row-ID accounting at every saved 1k checkpoint."""
import argparse
from array import array
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import struct


def read(p):
    return json.loads(p.read_bytes())


def lines(p):
    with p.open("rb") as f:
        yield from map(json.loads, f)


def sha(p):
    with p.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def verify(audit, pack):
    inputs = read(audit / "inputs.json")
    course_keys = inputs["source_order"]
    contract = read(pack / "files.json")
    check(sha(pack / "files.json") == inputs["pack_lock"], "evaluation contract SHA")
    for file in ("train.jsonl", "eval/train.jsonl", "eval/dev-known.jsonl"):
        check(sha(pack / file) == contract["files"][file], "course or panel SHA")
    fit_groups = {r["group"] for r in lines(pack / "eval/train.jsonl")}
    diagonals = {r["group"]: r["pair"] for r in lines(pack / "eval/dev-known.jsonl")}
    tracked = {n for pair in diagonals.values() for n in pair}
    fit_rows = defaultdict(dict)
    partners = defaultdict(lambda: defaultdict(list))
    for i, r in enumerate(lines(pack / "train.jsonl")):
        is_role = r["slot"] in ("larger", "smaller")
        if r["group"] in fit_groups:
            fit_rows[r["group"]][r["id"]] = (i, is_role)
        for n, other in zip(r["pair"], reversed(r["pair"])):
            if n in tracked:
                partners[n][other].append((i, is_role and n == r["answer"]))
    check(len(fit_rows) == 128 and all(len(r) == 24 for r in fit_rows.values())
          and len(tracked) == 512 and all(len(e) == 2 for e in partners.values()), "panel structure")
    sizes = [s[3] for s in inputs["new_sources"]] + [24600, 1634]
    visits = [array("I", [0]) * size for size in sizes]
    draws, unique = [0] * len(sizes), [0] * len(sizes)
    digest, checkpoints = hashlib.sha256(), {}
    with (audit / "I-ordered-draws.bin").open("rb") as f:
        for step in range(1, 24001):
            raw = f.read(600)
            check(len(raw) == 600, "short trace")
            digest.update(raw)
            batch = list(struct.iter_unpack("<BI", raw))
            check(all(batch[i][0] == batch[i+1][0] < 14 for i in range(0, 66, 2))
                  and all(s == 14 for s, _ in batch[66:114])
                  and all(s == 15 for s, _ in batch[114:]), "source quotas changed")
            for s, i in batch:
                check(i < sizes[s], "source row outside corpus")
                draws[s] += 1
                unique[s] += visits[s][i] == 0
                visits[s][i] += 1
            if step % 1000:
                continue
            exp = visits[0]
            fit_counts, role_counts = Counter(), Counter()
            for records in fit_rows.values():
                fit_counts[sum(bool(exp[i]) for i, _ in records.values())] += 1
                role_counts[sum(bool(exp[i]) and role for i, role in records.values())] += 1
            partner_counts = {n: sum(any(exp[i] for i, _ in rs) for rs in edges.values())
                              for n, edges in partners.items()}
            summary = {"ordered_prefix_sha256": digest.hexdigest(), "by_source": {
                k: {"pool_rows": sizes[s], "draws": draws[s], "distinct_rows": unique[s], "epochs": draws[s]/sizes[s]}
                for s, k in enumerate(course_keys)}, "fit_distinct24_distribution": dict(sorted(fit_counts.items())),
                "fit_distinct_role8_distribution": dict(sorted(role_counts.items())),
                "diagonal_name_observed_partner_count_distribution": dict(sorted(Counter(partner_counts.values()).items())),
                "diagonal_pairs_both_names_saw_two_partners": sum(all(partner_counts[n] == 2 for n in pair)
                                                                 for pair in diagonals.values())}
            checkpoints[step] = summary
            if step not in inputs["stages"]:
                continue
            folder = audit / f"step-{step}"
            ref = read(folder / "exposure.json")
            check(summary["ordered_prefix_sha256"] == ref["ordered_sha256"] and summary["by_source"] == ref["by_source"],
                  "trace and first-pass source counts differ")
            for key in ("fit_distinct24_distribution", "fit_distinct_role8_distribution",
                        "diagonal_name_observed_partner_count_distribution"):
                check({str(k): v for k, v in summary[key].items()} == ref[key], "inconsistent " + key)
            saved_fit = read(folder / "fit-128.json")
            for group, records in fit_rows.items():
                check({ident: exp[i] for ident, (i, _) in records.items()} == saved_fit[group]["visits"],
                      "per-item optimizer count differs")
            saved_diag = read(folder / "new-combinations-256.json")
            for group, pair in diagonals.items():
                for n in pair:
                    for other, rs in partners[n].items():
                        saved = saved_diag[group]["names"][n]["expanded_source_partners"][other]
                        check((sum(exp[i] for i, _ in rs), sum(bool(exp[i]) for i, _ in rs),
                               sum(exp[i] for i, role in rs if role)) ==
                              (saved["draws"], saved["distinct24"], saved["role_gold_draws"]),
                              "per-name actual partner exposure differs")
        check(f.read(1) == b"", "trace contains extra steps")
    return {"registry_sha256": sha(audit / "inputs.json"), "trace_sha256": digest.hexdigest(),
            "checked_prefixes_against_first_pass": inputs["stages"], "checkpoints": checkpoints}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("audit", "pack", "out"):
        p.add_argument("--" + name, required=True, type=Path)
    args = p.parse_args()
    report = verify(args.audit, args.pack)
    with args.out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    print(f"saved_steps={len(report['checkpoints'])} trace_sha256={report['trace_sha256']}")
