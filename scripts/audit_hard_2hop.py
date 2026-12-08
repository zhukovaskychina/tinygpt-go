#!/usr/bin/env python3
"""Independent audit for the hard-negative 2-hop training set.

Checks hashes, closure labels, base/rename pairing, name-pool isolation and the
claimed hard-negative structure (two disconnected components, both query names
present in the evidence, look-alike names).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POOL_DIR = ROOT / "data/reasoning-diagnostics/rule-megapool-probe-v1"
PREFIX = "【推理】请根据已知信息回答。"
FORBIDDEN = set("比大吗？。")


def parse_question(question: str) -> tuple[list[tuple[str, str]], str, str]:
    if not question.startswith(PREFIX):
        raise ValueError(f"bad prefix: {question[:20]}")
    body = question[len(PREFIX):]
    facts_body, query = body.rsplit("。", 1)
    facts = []
    for part in facts_body.split("。"):
        if not part.endswith("大"):
            raise ValueError(f"bad fact: {part}")
        left, right = part[:-1].split("比", 1)
        facts.append((left, right))
    if not query.endswith("吗？") or not query[-3:-2] == "大":
        raise ValueError(f"bad query: {query}")
    q_body = query[:-2]
    qa, qb = q_body[:-1].split("比", 1)
    return facts, qa, qb


def reachable(edges: list[tuple[str, str]], src: str) -> set[str]:
    graph: dict[str, set[str]] = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)
    seen: set[str] = set()
    stack = [src]
    while stack:
        node = stack.pop()
        for nxt in graph.get(node, ()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def path_len(edges: list[tuple[str, str]], src: str, dst: str) -> int | None:
    graph: dict[str, list[str]] = defaultdict(list)
    for a, b in edges:
        graph[a].append(b)
    dist = {src: 0}
    queue = [src]
    for node in queue:
        if node == dst:
            return dist[node]
        for nxt in graph.get(node, ()):
            if nxt not in dist:
                dist[nxt] = dist[node] + 1
                queue.append(nxt)
    return None


def components(edges: list[tuple[str, str]]) -> dict[str, int]:
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for a, b in edges:
        union(a, b)
    return {node: find(node) for node in parent}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    args = ap.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    raw = args.file.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    want = manifest["file_hashes"][args.file.name]
    if got != want:
        raise ValueError(f"hash mismatch: {got} != {want}")

    train_pool = {x.strip() for x in (POOL_DIR / "train-names.txt").read_text(encoding="utf-8").splitlines() if x.strip()}
    holdout_pool = {x.strip() for x in (POOL_DIR / "holdout-names.txt").read_text(encoding="utf-8").splitlines() if x.strip()}
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    labels = Counter()
    kinds = Counter()
    facts_len = Counter()
    groups: dict[str, list[dict]] = defaultdict(list)
    bad = []
    look_first = 0
    unknown = 0
    both_present = 0
    disjoint = 0
    short_path = 0
    names_seen: set[str] = set()
    for row in rows:
        labels[row["answer"]] += 1
        kinds[row["kind"]] += 1
        groups[row["group"]].append(row)
        facts, qa, qb = parse_question(row["question"])
        facts_len[(row["answer"], len(facts))] += 1
        names_seen.update([n for edge in facts for n in edge] + [qa, qb])
        edges = reachable(facts, qa)
        if qb in edges:
            expected = "是"
        elif qa in reachable(facts, qb):
            expected = "否"
        else:
            expected = "无法确定"
        if expected != row["answer"]:
            bad.append((row["id"], "label", expected, row["answer"]))
            continue
        if expected in ("是", "否"):
            plen = path_len(facts, qa, qb) if expected == "是" else path_len(facts, qb, qa)
            if plen != 2 or len(facts) != 2:
                bad.append((row["id"], "not-2hop", plen, len(facts)))
            continue
        unknown += 1
        comp = components(facts)
        if qa in comp and qb in comp and comp[qa] == comp[qb]:
            bad.append((row["id"], "unknown-connected"))
            continue
        disjoint += 1
        endpoints = {n for edge in facts for n in edge}
        if qa in endpoints and qb in endpoints:
            both_present += 1
        else:
            bad.append((row["id"], "unknown-query-name-missing"))
        other = {n for n in endpoints - {qa, qb} if comp.get(n) != comp.get(qa)}
        if any(n[0] == qa[0] or n[0] == qb[0] for n in other):
            look_first += 1
    for group, members in groups.items():
        if len(members) != 2 or {m["kind"] for m in members} != {"base", "rename"}:
            bad.append((group, "group-shape", len(members)))
            continue
        if len({m["answer"] for m in members}) != 1:
            bad.append((group, "group-answer"))
        base_names = set()
        rename_names = set()
        for m in members:
            facts, qa, qb = parse_question(m["question"])
            target = base_names if m["kind"] == "base" else rename_names
            target.update([n for edge in facts for n in edge])
            target.update({qa, qb})
        if base_names & rename_names:
            bad.append((group, "group-name-overlap"))
    outside_pool = {n for n in names_seen if n not in train_pool}
    holdout_leak = {n for n in names_seen if n in holdout_pool}
    forbidden = {n for n in names_seen if set(n) & FORBIDDEN}
    too_long = {n for n in names_seen if not 2 <= len(n) <= 4}
    dup_q = len(rows) - len({r["question"] for r in rows})
    print(json.dumps({
        "rows": len(rows),
        "hash_ok": True,
        "labels": dict(labels),
        "label_rate": {k: round(v / len(rows), 4) for k, v in labels.items()},
        "kinds": dict(kinds),
        "facts_lengths": {f"{k[0]}|{k[1]}": v for k, v in sorted(facts_len.items())},
        "unknown_rows": unknown,
        "unknown_disjoint_components": disjoint,
        "unknown_both_query_names_in_evidence": both_present,
        "unknown_lookalike_first_char": f"{look_first}/{unknown}",
        "groups": len(groups),
        "names_seen": len(names_seen),
        "names_outside_train_pool": len(outside_pool),
        "holdout_names_leaked": len(holdout_leak),
        "names_with_forbidden_chars": len(forbidden),
        "names_bad_length": len(too_long),
        "duplicate_questions": dup_q,
        "violations": len(bad),
        "first_violations": bad[:5],
    }, ensure_ascii=False))
    if bad:
        raise ValueError(f"{len(bad)} violations")


if __name__ == "__main__":
    main()
