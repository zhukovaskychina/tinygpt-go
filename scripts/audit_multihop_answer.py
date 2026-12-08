#!/usr/bin/env python3
"""Audit answer-only multihop JSONL, including paired renames and actual name exposure."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "【推理】请根据已知信息回答。"
FORBIDDEN = set("比大吗？。")
LABELS = {"是", "否", "无法确定"}


def parse_question(question: str, *, numbered: bool = False):
    if not question.startswith(PREFIX):
        raise ValueError("unexpected prompt prefix")
    *clauses, query = question[len(PREFIX):].split("。")
    if not clauses or not query.endswith("大吗？"):
        raise ValueError("missing facts or malformed query")

    def pair(clause):
        names = clause.split("比")
        if len(names) != 2 or not all(names):
            raise ValueError(f"malformed relation {clause!r}")
        return tuple(names)

    facts = []
    for index, clause in enumerate(clauses, 1):
        if numbered:
            clause = clause.removeprefix(f"F{index}：")
        if not clause.endswith("大"):
            raise ValueError(f"malformed fact {clause!r}")
        facts.append(pair(clause[:-1]))
    return facts, *pair(query[:-3])


def reachable(facts, src):
    graph = {}
    for a, b in facts:
        graph.setdefault(a, []).append(b)
    seen, stack = set(), [src]
    while stack:
        for nxt in graph.get(stack.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def signature(names):
    """Canonical equality pattern of ordered fact endpoints and the query."""
    ids = {}
    return tuple(ids.setdefault(n, len(ids)) for n in names)


def pool_files(pool_dir):
    pools, hashes = {}, {}
    for role in ("train", "holdout"):
        raw = (pool_dir / f"{role}-names.txt").read_bytes()
        hashes[role] = hashlib.sha256(raw).hexdigest()
        pools[role] = {n.strip() for n in raw.decode("utf-8").splitlines() if n.strip()}
    if pools["train"] & pools["holdout"]:
        raise ValueError("name pool files overlap")
    return pools, hashes


def audit_file(path, pool, other_pool, expected_split=None, skip_groups=False):
    sha = hashlib.sha256()
    labels, kinds, lengths, scene_lengths = Counter(), Counter(), Counter(), Counter()
    problems, examples = Counter(), []
    names_seen, groups, ids, questions, scenes = set(), set(), set(), set(), set()
    pending = {}
    rows = 0
    cross_endpoints = 0

    def fault(kind, detail):
        problems[kind] += 1
        if len(examples) < 8:
            examples.append([kind, detail])

    with path.open("rb") as fh:
        for raw in fh:
            sha.update(raw)
            rows += 1
            row = json.loads(raw)
            q, label, group, kind = (row[k] for k in ("question", "answer", "group", "kind"))
            rid = row["id"]
            if not rid or rid in ids:
                fault("row-id", rid)
            ids.add(rid)
            if not group or (expected_split and row["split"] != expected_split):
                fault("split-or-group", rid)
            messages = [{"role": "user", "content": q}, {"role": "assistant", "content": f"答案：{label}。"}]
            if row["messages"] != messages:
                fault("training-messages", rid)
            facts, qa, qb = parse_question(q)
            if len(facts) != len(set(facts)) or qa == qb:
                fault("duplicate-fact-or-self-query", rid)
            ent = tuple(n for edge in facts for n in edge) + (qa, qb)
            names = set(ent)
            names_seen.update(names)
            cross_endpoints += sum(n in other_pool for n in ent)
            labels[label] += 1
            kinds[kind] += 1
            lengths[f"{label}|{len(facts)}"] += 1
            forward = qb in reachable(facts, qa)
            backward = qa in reachable(facts, qb)
            expected = "是" if forward else "否" if backward else "无法确定"
            if forward and backward or expected != label:
                fault("closure-label", rid)
            if q in questions:
                fault("duplicate-question", rid)
            questions.add(q)
            # Sorting removes fact presentation order from the evidence identity.
            fact_key = tuple(sorted(facts))
            scene = hashlib.sha256(repr(fact_key).encode()).digest()
            if scene in scenes:
                fault("reused-evidence-scene", rid)
            scenes.add(scene)
            if group in groups:
                fault("reused-group", group)
            elif skip_groups:
                # Historical base-only files have one row per group.
                groups.add(group)
                scene_lengths[len(facts)] += 1
            elif group in pending:
                k0, seq0, lbl0 = pending.pop(group)
                if {kind, k0} != {"base", "rename"} or lbl0 != label:
                    fault("group-views", group)
                if len(seq0) != len(ent) or signature(seq0) != signature(ent) or set(seq0) & names:
                    fault("rename-not-fresh-bijection", group)
                groups.add(group)
                scene_lengths[len(facts)] += 1
            else:
                pending[group] = kind, ent, label
    for group in pending:
        fault("unpaired-group", group)
    outside = names_seen - pool
    cross = names_seen & other_pool
    bad_names = {n for n in names_seen if not 2 <= len(n) <= 4 or set(n) & FORBIDDEN}
    for kind, values in (("outside-pool", outside), ("cross-pool", cross), ("bad-names", bad_names)):
        if values:
            problems[kind] = len(values)
    if not rows or set(labels) != LABELS:
        fault("missing-answer-class", sorted(labels))
    result = {"file": str(path), "sha256": sha.hexdigest(), "rows": rows, "labels": dict(labels),
              "kinds": dict(kinds), "groups": len(groups), "facts_lengths": dict(lengths),
              "scenes_per_hop": dict(scene_lengths), "names_seen": len(names_seen),
              "outside_declared_pool": len(outside), "cross_pool_names": len(cross),
              "cross_pool_endpoint_occurrences": cross_endpoints, "violations": dict(problems),
              "examples": examples}
    return result, {"names": names_seen, "groups": groups, "questions": questions, "scenes": scenes}


def check_manifest(report, manifest, filename, split):
    if manifest["file_hashes"].get(filename) != report["sha256"]:
        report["violations"]["manifest-sha256"] = 1
    if split:
        count_key = "train" if split == "train" else f"eval_{split}"
        if manifest["counts"].get(count_key) != report["rows"]:
            report["violations"]["manifest-count"] = 1


def audit_pack(pack, pools, pool_hashes, min_eval_groups):
    manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    reports, sets, issues = {}, {}, {}
    for split, filename in (("train", "train.jsonl"), ("seen", "eval-seen.jsonl"), ("holdout", "eval-holdout.jsonl")):
        p, other = ("holdout", "train") if split == "holdout" else ("train", "holdout")
        report, observed = audit_file(pack / filename, pools[p], pools[other], split)
        check_manifest(report, manifest, filename, split)
        if set(report["scenes_per_hop"]) != set(manifest["hop_lengths"]):
            report["violations"]["unexpected-hop-lengths"] = 1
        if split != "train" and any(v < min_eval_groups for v in report["scenes_per_hop"].values()):
            report["violations"]["too-few-independent-scenes-per-hop"] = 1
        reports[split], sets[split] = report, observed
    compared = {}
    for a, b in (("train", "seen"), ("train", "holdout"), ("seen", "holdout")):
        counts = {key: len(sets[a][key] & sets[b][key]) for key in ("groups", "questions", "scenes")}
        compared[f"{a}/{b}"] = counts
        for key, count in counts.items():
            if count:
                issues[f"{a}/{b}:{key}-overlap"] = count
    if manifest["schema"] == "reasoning-multihop-pool-v2":
        for role in pools:
            if pool_hashes[role] != manifest["source_hashes"].get(f"{role}-names.txt"):
                issues[f"{role}-source-hash"] = 1
        if manifest["exposed_train_names"] != len(sets["train"]["names"]):
            issues["manifest-exposure-count"] = 1
    exposure = {"seen_names_absent_from_actual_train": len(sets["seen"]["names"] - sets["train"]["names"]),
                "holdout_names_present_in_actual_train": len(sets["holdout"]["names"] & sets["train"]["names"])}
    issues.update({key: n for key, n in exposure.items() if n})
    return {"schema": "multihop-pack-audit-v1", "passed": not issues and all(not r["violations"] for r in reports.values()),
            "pool_sha256": pool_hashes, "minimum_eval_scenes_per_hop": min_eval_groups,
            "files": reports, "between_splits": compared, "actual_name_exposure": exposure, "violations": issues}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--file", type=Path)
    mode.add_argument("--pack", type=Path)
    ap.add_argument("--pool-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--manifest", type=Path)
    ap.add_argument("--names", choices=["train", "holdout"], default="train")
    ap.add_argument("--skip-groups", action="store_true")
    ap.add_argument("--min-eval-groups", type=int, default=2000)
    args = ap.parse_args()
    pools, pool_hashes = pool_files(args.pool_dir)
    if args.pack:
        if args.skip_groups or args.min_eval_groups < 1:
            ap.error("pack audit requires paired groups and a positive minimum")
        result = audit_pack(args.pack, pools, pool_hashes, args.min_eval_groups)
    else:
        other = "holdout" if args.names == "train" else "train"
        result, _ = audit_file(args.file, pools[args.names], pools[other], skip_groups=args.skip_groups)
        if args.manifest:
            check_manifest(result, json.loads(args.manifest.read_text(encoding="utf-8")), args.file.name, None)
        result["passed"] = not result["violations"]
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
