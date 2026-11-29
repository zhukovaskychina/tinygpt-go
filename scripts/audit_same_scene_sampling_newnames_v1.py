#!/usr/bin/env python3
"""Independently audit the sealed 40-pair name holdout and its local corpus scan."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/reasoning-diagnostics/same-scene-sampling-newnames-v1"
MANIFEST = DATA / "manifest.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    m_bytes = MANIFEST.read_bytes()
    manifest = json.loads(m_bytes)
    cases_path = ROOT / manifest["case_file"]
    cases_bytes = cases_path.read_bytes()
    if sha(cases_bytes) != manifest["cases_sha256"]:
        raise SystemExit("case file hash differs from sealed manifest")
    vocab = set(json.loads((ROOT / manifest["starting_checkpoint"]).read_text(encoding="utf-8"))["vocabulary"])
    names = manifest["names"]
    # Use the ordered source vocabulary, not set iteration, for stable token IDs.
    ordered_vocab = json.loads((ROOT / manifest["starting_checkpoint"]).read_text(encoding="utf-8"))["vocabulary"]
    direct_token_ids = {name: [ordered_vocab.index(ch) + 2 for ch in name] for name in names}
    sources = manifest["scanned_sources"]
    text_blobs: list[bytes] = []
    for source in sources:
        data = (ROOT / source["path"]).read_bytes()
        if len(data) != source["bytes"] or sha(data) != source["sha256"]:
            raise SystemExit(f"scanned corpus source changed since sealing: {source['path']}")
        text_blobs.append(data)

    char_occurrences = {ch: sum(blob.count(ch.encode("utf-8")) for blob in text_blobs) for name in names for ch in name}
    unique_chars = set(char_occurrences)
    names_absent = {name: sum(blob.count(name.encode("utf-8")) for blob in text_blobs) for name in names}
    if len(names) != 80 or len(set(names)) != 80 or any(len(name) != 2 for name in names):
        raise SystemExit("expected exactly 80 unique two-codepoint names")
    if any(ch not in vocab for ch in unique_chars) or any(count == 0 for count in char_occurrences.values()):
        raise SystemExit("name character missing from vocabulary or scanned local corpus")
    if any(names_absent.values()):
        raise SystemExit("a selected full name occurs in the sealed corpus scan")
    if any(len(ids) != 2 for ids in direct_token_ids.values()):
        raise SystemExit("name does not tokenize as two direct character IDs")

    rows = [json.loads(line) for line in cases_bytes.decode("utf-8").splitlines() if line]
    if len(rows) != 160 or len({row["id"] for row in rows}) != 160:
        raise SystemExit("expected 160 unique case rows")
    by_group = defaultdict(list)
    for row in rows:
        by_group[row["group"]].append(row)
        scene = json.loads(row["fact_scene"])
        if len(scene) != 2 or scene[0] != "size" or len(scene[1]) != 1 or len(scene[1][0]) != 2:
            raise SystemExit(f"bad fact scene in {row['id']}")
        fact_a, fact_b = scene[1][0]
        query_a, query_b = row["query_subject"], row["query_object"]
        expected = "是" if (query_a, query_b) == (fact_a, fact_b) else "否" if (query_a, query_b) == (fact_b, fact_a) else None
        if expected is None or row["answer"] != expected:
            raise SystemExit(f"independent fact/query label check failed for {row['id']}")
        user_text = row["messages"][0]["content"]
        assistant_text = row["messages"][1]["content"]
        if row["question"] != user_text or assistant_text != f"答案：{expected}。":
            raise SystemExit(f"question or answer serialization mismatch in {row['id']}")
    if len(by_group) != 40:
        raise SystemExit(f"expected 40 groups, got {len(by_group)}")
    group_report = {}
    for group, group_rows in sorted(by_group.items()):
        if len(group_rows) != 4:
            raise SystemExit(f"group {group} has {len(group_rows)} rows")
        pair_names = set()
        signatures = set()
        for row in group_rows:
            fact_a, fact_b = json.loads(row["fact_scene"])[1][0]
            pair_names.update((fact_a, fact_b))
            signatures.add((fact_a, fact_b, row["query_subject"], row["query_object"], row["answer"]))
        if len(pair_names) != 2 or len(signatures) != 4 or sum(r["answer"] == "是" for r in group_rows) != 2 or sum(r["answer"] == "否" for r in group_rows) != 2:
            raise SystemExit(f"group {group} does not contain the complete four-direction matrix")
        group_report[group] = {"a": sorted(pair_names)[0], "b": sorted(pair_names)[1], "rows": 4, "yes": 2, "no": 2}

    result = {
        "schema": "same-scene-sampling-newnames-independent-audit-v1",
        "manifest_sha256": sha(m_bytes),
        "cases_sha256": sha(cases_bytes),
        "scanned_files_reverified": len(sources),
        "unique_names": len(names),
        "unique_character_count": len(unique_chars),
        "each_name_two_direct_tokens": True,
        "full_name_occurrences_in_scanned_corpus": names_absent,
        "character_occurrences_in_scanned_corpus": {ch: char_occurrences[ch] for ch in sorted(unique_chars)},
        "direct_token_ids": direct_token_ids,
        "cases": len(rows),
        "groups": group_report,
        "labels": {label: sum(row["answer"] == label for row in rows) for label in ("是", "否")},
        "all_labels_independently_recomputed_from_fact_and_query": True,
        "limitations": manifest["limitations"],
    }
    out = DATA / "audit-independent.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: {len(rows)} rows, 40 four-direction groups, 80 full names absent in {len(sources)} sealed files; SHA256={sha(out.read_bytes())}")


if __name__ == "__main__":
    main()
