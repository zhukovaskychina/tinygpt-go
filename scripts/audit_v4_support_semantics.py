"""Independently audit labels and support references in the fixed v4 corpus."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/reasoning-expansion/v4-all-kinds-v2"
OUT = ROOT / "out/reasoning-expansion/v4-support-semantics-audit-v1.json"
LABELS = {"是", "否", "无法确定"}
SIZE_FACT = re.compile(r"^(.+?)比(.+?)大。$")
LOCATION_ONLY = re.compile(r"^(.+?)只能在(.+)。$")
LOCATION_NOT = re.compile(r"^(.+?)不在(.+)。$")
LOCATION_IN = re.compile(r"^(.+?)在(.+)。$")


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def shortest_path(edges: list[tuple[str, str, int]], start: str, end: str) -> list[int] | None:
    if start == end:
        return None
    queue: list[tuple[str, list[int]]] = [(start, [])]
    visited = {start}
    cursor = 0
    while cursor < len(queue):
        node, path = queue[cursor]
        cursor += 1
        for greater, lesser, index in edges:
            if greater != node or lesser in visited:
                continue
            next_path = path + [index]
            if lesser == end:
                return next_path
            visited.add(lesser)
            queue.append((lesser, next_path))
    return None


def judge_info(row: dict) -> tuple[str, int, set[int]]:
    facts = row["facts"]
    person, place = row["query_a"], row["query_b"]
    known: dict[str, tuple[str, int]] = {}
    excluded: dict[str, dict[str, int]] = {}
    candidates: dict[str, tuple[list[str], int]] = {}
    for index, fact in enumerate(facts):
        if match := LOCATION_ONLY.fullmatch(fact):
            who, values = match.groups()
            candidates[who] = (values.split("或"), index)
        elif match := LOCATION_NOT.fullmatch(fact):
            who, location = match.groups()
            excluded.setdefault(who, {})[location] = index
        elif match := LOCATION_IN.fullmatch(fact):
            who, location = match.groups()
            known[who] = (location, index)
        else:
            raise ValueError(f"unparsed information fact: {fact!r}")

    answer, depth, support = "无法确定", 0, set()
    if place in excluded.get(person, {}):
        answer, depth = "否", 1
        support = {excluded[person][place]}
    elif person in known:
        known_place, fact_index = known[person]
        answer = "是" if known_place == place else "否"
        depth = 1 if answer == "是" else 2
        support = {fact_index}
    elif person in candidates:
        options, clause_index = candidates[person]
        remaining = [option for option in options if option not in excluded.get(person, {})]
        if place not in options:
            answer, depth, support = "否", 1, {clause_index}
        elif len(remaining) == 1:
            answer, depth = "是", len(options)
            support = {clause_index}
            support.update(excluded.get(person, {}).get(option) for option in options if option != place)
        else:
            support = set()

    if row.get("query_negated"):
        answer = {"是": "否", "否": "是"}.get(answer, answer)
    return answer, depth, {index for index in support if index is not None}


def audit_task(task: str, split: str) -> dict:
    path = DATA / f"{task}-{split}.proof.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    bad_labels: list[dict] = []
    bad_support: list[dict] = []
    bad_depth: list[dict] = []
    labels = Counter()

    for row in rows:
        labels[row["answer"]] += 1
        if row["answer"] not in LABELS:
            bad_labels.append({"id": row["id"], "error": "invalid label"})
            continue
        if task == "size":
            edges = []
            parse_error = None
            for index, fact in enumerate(row["facts"]):
                match = SIZE_FACT.fullmatch(fact)
                if not match:
                    parse_error = f"unparsed size fact {fact!r}"
                    break
                greater, lesser = match.groups()
                edges.append((greater, lesser, index))
            if parse_error:
                bad_labels.append({"id": row["id"], "error": parse_error})
                continue
            forward = shortest_path(edges, row["query_a"], row["query_b"])
            reverse = shortest_path(edges, row["query_b"], row["query_a"])
            if forward is not None:
                expected, proof = "是", set(forward)
            elif reverse is not None:
                expected, proof = "否", set(reverse)
            else:
                expected, proof = "无法确定", set()
            expected_depth = len(proof)
        else:
            expected, expected_depth, proof = judge_info(row)
            if row.get("rules") != ["每个人只能在一个地方。"]:
                bad_labels.append({"id": row["id"], "error": "missing or changed exclusivity rule"})

        declared = {int(ref[1:]) - 1 for ref in (row.get("support") or []) if ref.startswith("f") and ref[1:].isdigit()}
        if expected != row["answer"]:
            bad_labels.append({"id": row["id"], "expected": expected, "actual": row["answer"]})
        if declared != proof:
            bad_support.append({"id": row["id"], "expected_fact_indices": sorted(proof), "actual_fact_indices": sorted(declared)})
        if row.get("proof_depth") != expected_depth:
            bad_depth.append({"id": row["id"], "expected": expected_depth, "actual": row.get("proof_depth")})

    return {
        "path": str(path.relative_to(ROOT)).replace("\\", "/"),
        "sha256": sha(path),
        "rows": len(rows),
        "label_counts": {label: labels.get(label, 0) for label in ("是", "否", "无法确定")},
        "label_errors": len(bad_labels),
        "support_errors": len(bad_support),
        "proof_depth_errors": len(bad_depth),
        "examples": {
            "label": bad_labels[:8],
            "support": bad_support[:8],
            "proof_depth": bad_depth[:8],
        },
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing audit result: {OUT}")
    result = {
        "schema": "independent-v4-label-and-support-semantics-audit-v1",
        "method": "independent Python parsing and graph BFS for size; independent candidate/negative/known-location inference for information; exact support fact index and depth checks",
        "oracle_used_at_runtime": False,
        "splits": {f"{task}/{split}": audit_task(task, split) for task in ("size", "information") for split in ("train", "dev", "test")},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUT)
    errors = sum(
        metrics[key]
        for metrics in result["splits"].values()
        for key in ("label_errors", "support_errors", "proof_depth_errors")
    )
    if errors:
        raise SystemExit(f"audit found {errors} label/support/depth issues; inspect {OUT}")


if __name__ == "__main__":
    main()
