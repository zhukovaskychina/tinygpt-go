"""Replace generic v4 rationales with auditable task-specific derivations.

This is a target-only intervention. It preserves every training prompt, row,
answer label, metadata field, order, tokenizer, checkpoint, and split.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"
INIT = ROOT / "out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json"
OUT = ROOT / "data/reasoning-expansion/v4-compositional-trace-target-v1"
EXPECTED_SOURCE_SHA = "8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd"
EXPECTED_ROWS = 4032
UNKNOWN = "无法确定"
SIZE_FACT = re.compile(r"^(.+?)比(.+?)大。$")
LOCATION_ONLY = re.compile(r"^(.+?)只能在(.+)。$")
LOCATION_NOT = re.compile(r"^(.+?)不在(.+)。$")
LOCATION_IN = re.compile(r"^(.+?)在(.+)。$")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def support_indices(row: dict) -> list[int]:
    indices = []
    for ref in row.get("support") or []:
        if not ref.startswith("f") or not ref[1:].isdigit():
            raise ValueError(f"invalid support ref in {row['id']}: {ref!r}")
        index = int(ref[1:]) - 1
        if not 0 <= index < len(row.get("facts") or []):
            raise ValueError(f"support ref outside facts in {row['id']}: {ref!r}")
        indices.append(index)
    return indices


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
            next_path = [*path, index]
            if lesser == end:
                return next_path
            visited.add(lesser)
            queue.append((lesser, next_path))
    return None


def size_target(row: dict) -> tuple[str, str]:
    facts = row.get("facts") or []
    edges = []
    for index, fact in enumerate(facts):
        match = SIZE_FACT.fullmatch(fact)
        if not match:
            raise ValueError(f"bad size fact in {row['id']}: {fact!r}")
        edges.append((*match.groups(), index))
    qa, qb = row["query_a"], row["query_b"]
    forward = shortest_path(edges, qa, qb)
    reverse = shortest_path(edges, qb, qa)
    declared = set(support_indices(row))
    if forward is not None:
        answer, path = "是", forward
        conclusion = f"所以{qa}比{qb}大。"
    elif reverse is not None:
        answer, path = "否", reverse
        conclusion = f"所以{qb}比{qa}大，{qa}比{qb}大不成立。"
    else:
        answer, path = UNKNOWN, []
        conclusion = f"已知信息没有说明{qa}与{qb}的大小关系，也没有说明{qb}与{qa}的关系。"
    if answer != row["answer"] or set(path) != declared:
        raise ValueError(f"independent size proof/label mismatch in {row['id']}")
    if path:
        evidence = "；".join(facts[index].rstrip("。；") for index in path)
        rationale = f"{evidence}，{conclusion}"
    else:
        rationale = conclusion
    return rationale, answer


def parse_info_world(row: dict) -> tuple[dict[str, tuple[str, int]], dict[str, dict[str, int]], dict[str, tuple[list[str], int]]]:
    known: dict[str, tuple[str, int]] = {}
    excluded: dict[str, dict[str, int]] = {}
    candidates: dict[str, tuple[list[str], int]] = {}
    for index, fact in enumerate(row.get("facts") or []):
        if match := LOCATION_ONLY.fullmatch(fact):
            who, values = match.groups()
            candidates[who] = (values.split("或"), index)
        elif match := LOCATION_NOT.fullmatch(fact):
            who, place = match.groups()
            excluded.setdefault(who, {})[place] = index
        elif match := LOCATION_IN.fullmatch(fact):
            who, place = match.groups()
            known[who] = (place, index)
        else:
            raise ValueError(f"bad information fact in {row['id']}: {fact!r}")
    return known, excluded, candidates


def information_target(row: dict) -> tuple[str, str]:
    facts = row.get("facts") or []
    rules = row.get("rules") or []
    if rules != ["每个人只能在一个地方。"]:
        raise ValueError(f"missing fixed exclusivity rule in {row['id']}")
    person, place = row["query_a"], row["query_b"]
    known, excluded, candidates = parse_info_world(row)
    declared = set(support_indices(row))

    base: bool | None = None  # whether the unnegated proposition X is in Y is true
    evidence: list[str] = []
    if place in excluded.get(person, {}):
        base = False
        index = excluded[person][place]
        evidence = [facts[index]]
    elif person in known:
        known_place, index = known[person]
        if known_place == place:
            base = True
            evidence = [facts[index]]
        else:
            base = False
            evidence = [facts[index], rules[0]]
    elif person in candidates:
        options, clause_index = candidates[person]
        remaining = [option for option in options if option not in excluded.get(person, {})]
        if place not in options:
            base = False
            evidence = [facts[clause_index]]
        elif len(remaining) == 1:
            if remaining[0] == place:
                base = True
                evidence = [facts[clause_index]]
                evidence.extend(
                    facts[excluded[person][option]]
                    for option in options
                    if option != place and option in excluded.get(person, {})
                )
                evidence.append(rules[0])
            else:
                base = False
                evidence = [facts[clause_index]]
        else:
            base = None

    negated = bool(row.get("query_negated"))
    expected = UNKNOWN if base is None else ("是" if (base != negated) else "否")
    if expected != row["answer"]:
        raise ValueError(f"independent information proof/label mismatch in {row['id']}: {expected} != {row['answer']}")

    declared_evidence = set()
    for text in evidence:
        if text in facts:
            declared_evidence.add(facts.index(text))
        elif text not in rules:
            raise ValueError(f"proof cites unsupported text in {row['id']}: {text!r}")
    if base is None:
        if declared:
            raise ValueError(f"unknown row unexpectedly declares support in {row['id']}")
        if person in candidates:
            options = candidates[person][0]
            rationale = f"{person}只能在{'或'.join(options)}，现有信息没有说明具体地点，所以无法确定{person}是否在{place}。"
        else:
            rationale = f"已知信息没有说明{person}在{place}，也没有说明{person}不在{place}。"
    else:
        if declared != declared_evidence:
            raise ValueError(f"support proof mismatch in {row['id']}: {declared} != {declared_evidence}")
        fact_evidence = [text.rstrip("。；") for text in evidence if text in facts]
        rule_evidence = [text.rstrip("。；") for text in evidence if text in rules]
        evidence_text = "；".join([*fact_evidence, *rule_evidence])
        relation = f"{person}在{place}" if base else f"{person}不在{place}"
        if negated:
            asked = f"题目问{person}不在{place}"
            conclusion = f"所以{relation}，{asked}{'成立' if expected == '是' else '不成立'}。"
        else:
            conclusion = f"所以{relation}。"
        rationale = f"{evidence_text}，{conclusion}" if evidence_text else conclusion
    return rationale, expected


def make_target(row: dict) -> str:
    rationale, answer = size_target(row) if row["task"] == "size" else information_target(row)
    return f"推导：{rationale}；答案：{answer}。"


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing data directory: {OUT}")
    source_raw = SOURCE.read_bytes()
    source_sha = sha(source_raw)
    if source_sha != EXPECTED_SOURCE_SHA:
        raise SystemExit(f"source SHA mismatch: {source_sha}")
    source_rows = [json.loads(line) for line in source_raw.decode("utf-8-sig").splitlines() if line.strip()]
    if len(source_rows) != EXPECTED_ROWS:
        raise SystemExit(f"expected {EXPECTED_ROWS} rows, got {len(source_rows)}")
    checkpoint_raw = INIT.read_bytes()
    checkpoint = json.loads(checkpoint_raw)
    vocabulary = set(checkpoint["vocabulary"])
    out_rows = []
    counts: Counter[tuple[str, int, str]] = Counter()
    max_codepoints = 0
    max_bytes = 0
    total_target_codepoints = 0
    rationale_samples = {}
    for row in source_rows:
        old = "推导：根据已知信息判断；答案：" + row["answer"] + "。"
        if row["messages"][1] != {"role": "assistant", "content": old}:
            raise ValueError(f"unexpected original target for {row['id']}")
        target = make_target(row)
        oov = sorted(set(target) - vocabulary)
        if oov:
            raise ValueError(f"OOV target chars in {row['id']}: {oov}")
        codepoints = len(target)
        max_codepoints = max(max_codepoints, codepoints)
        max_bytes = max(max_bytes, len(target.encode("utf-8")))
        total_target_codepoints += codepoints
        depth = int(row.get("proof_depth") or 0)
        counts[(row["task"], depth, row["answer"])] += 1
        rationale_samples.setdefault((row["task"], depth, row["answer"]), target)
        updated = json.loads(json.dumps(row, ensure_ascii=False))
        updated["messages"][1]["content"] = target
        out_rows.append(updated)

    OUT.mkdir(parents=True)
    target_path = OUT / "combined-train.compositional-trace.proof.jsonl"
    output = b"\n".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode("utf-8") for row in out_rows) + b"\n"
    target_path.write_bytes(output)

    # Verify the intervention boundary after serialization.
    reread = [json.loads(line) for line in output.splitlines()]
    for index, (before, after) in enumerate(zip(source_rows, reread, strict=True), 1):
        expected_target = make_target(before)
        if after["messages"][1] != {"role": "assistant", "content": expected_target}:
            raise ValueError(f"target serialization mismatch at row {index}")
        after_messages = after.pop("messages")
        before_messages = before.pop("messages")
        if after_messages[0] != before_messages[0] or after != before:
            raise ValueError(f"non-target field changed at row {index}")
        before["messages"] = before_messages

    manifest = {
        "schema": "v4-fixed-rows-compositional-trace-target-v1",
        "intervention": "only assistant rationale text is replaced by a support-verified derivation; prompts, gold labels, metadata, row order, sample count and split stay fixed",
        "source": {"path": str(SOURCE.relative_to(ROOT)).replace("\\", "/"), "sha256": source_sha, "rows": len(source_rows)},
        "initial_checkpoint": {
            "path": str(INIT.relative_to(ROOT)).replace("\\", "/"),
            "sha256": sha(checkpoint_raw),
            "model_vocab_size": checkpoint["config"]["vocab_size"],
            "direct_characters": len(vocabulary),
        },
        "output": {
            "path": str(target_path.relative_to(ROOT)).replace("\\", "/"),
            "sha256": sha(output),
            "rows": len(out_rows),
            "max_target_codepoints": max_codepoints,
            "max_target_utf8_bytes": max_bytes,
            "mean_target_codepoints": total_target_codepoints / len(out_rows),
            "rationale_counts": {f"{task}/depth-{depth}/{label}": count for (task, depth, label), count in sorted(counts.items())},
            "vocabulary_oov_characters": 0,
        },
        "sample_targets": {f"{task}/depth-{depth}/{label}": text for (task, depth, label), text in sorted(rationale_samples.items())},
        "invariants": {
            "same_row_ids_and_order": True,
            "same_questions_and_user_messages": True,
            "same_answer_labels_and_metadata": True,
            "only_assistant_target_changed": True,
            "every_label_recomputed_by_independent_graph_or_constraint_logic": True,
            "every_known_trace_uses_declared_support_facts": True,
            "all_unknown_traces_have_no_support_path_or_status_proof": True,
            "all_target_characters_in_pinned_checkpoint_vocabulary": True,
            "no_new_examples": True,
            "test_data_used": False,
            "runtime_solver": False,
        },
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
