#!/usr/bin/env python3
"""Prepare non-concluding, support-only prefixes for a fixed-checkpoint probe."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-expansion/v4-all-kinds-v2"
OUT = ROOT / "data/reasoning-expansion/v4-support-prefix-probe-v1"
CHECKPOINT = ROOT / "out/reasoning-expansion/v4-compositional-trace-target-v1/step001000.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evidence_prefix(row: dict) -> str:
    facts = row.get("facts") or []
    rules = row.get("rules") or []
    support = row.get("support") or []
    if support:
        selected: list[int] = []
        for item in support:
            if not item.startswith("f") or not item[1:].isdigit():
                raise ValueError(f"invalid support index {item!r} in {row['id']}")
            index = int(item[1:]) - 1
            if index < 0 or index >= len(facts):
                raise ValueError(f"support index outside facts in {row['id']}")
            selected.append(index)
        evidence = [facts[index] for index in selected]
    else:
        # Unknown examples need their actual given evidence, with no textual
        # statement that the answer is unknown.
        evidence = list(facts)
    evidence.extend(rules)
    if not evidence:
        raise ValueError(f"no evidence supplied in {row['id']}")
    prefix = "推导：" + "；".join(text.rstrip("。；") for text in evidence) + "；"
    if any(term in prefix for term in ("答案：", "无法确定", "不成立", "成立", "所以")):
        raise ValueError(f"support prefix leaks a conclusion in {row['id']}: {prefix}")
    return prefix


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing support probe data: {OUT}")
    OUT.mkdir(parents=True)
    files: dict[str, dict[str, object]] = {}
    for task in ("size", "information"):
        source = SOURCE / f"{task}-dev.proof.jsonl"
        rows = [json.loads(line) for line in source.read_text(encoding="utf-8-sig").splitlines() if line]
        out_rows = []
        for row in rows:
            item = dict(row)
            item["question"] = f"{row['question']}\n答：{evidence_prefix(row)}"
            out_rows.append(item)
        out = OUT / f"{task}-dev.support-prefix.jsonl"
        out.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in out_rows), encoding="utf-8", newline="\n")
        files[out.name] = {"rows": len(out_rows), "sha256": sha(out), "source_sha256": sha(source)}
    checkpoint_data = CHECKPOINT.read_bytes()
    contract = {
        "schema": "v4-support-prefix-probe-v1",
        "hypothesis": "If a verified support-only prefix is supplied without a conclusion, answer selection should improve if the remaining error mainly comes from generating/grounding the derivation.",
        "checkpoint": str(CHECKPOINT.relative_to(ROOT)).replace("\\", "/"),
        "checkpoint_sha256": hashlib.sha256(checkpoint_data).hexdigest(),
        "source_dev_sha256": {f"{task}-dev.proof.jsonl": sha(SOURCE / f"{task}-dev.proof.jsonl") for task in ("size", "information")},
        "method": "Append only support facts and declared rules to the assistant prefix, without a conclusion/label; generate the answer field greedily.",
        "counts": {f"{task}-dev": files[f"{task}-dev.support-prefix.jsonl"]["rows"] for task in ("size", "information")},
        "files": files,
        "limits": [
            "The model is given facts/rules a second time; this is a diagnostic conditioning intervention, not end-to-end reasoning.",
            "For unknown labels, all supplied facts/rules are repeated but no statement that evidence is insufficient is injected.",
            "Development questions have been opened for diagnosis; this is not blind generalization evidence.",
            "No training, weight changes, runtime solver, or test split use.",
        ],
    }
    path = OUT / "contract.json"
    path.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"contract_sha256": sha(path), "counts": contract["counts"], "files": files}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
