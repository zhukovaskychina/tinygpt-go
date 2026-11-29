"""Create small evaluation-only, same-query one-edge counterfactual controls."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-expansion/v4-all-kinds-v2"
OUT = ROOT / "data/reasoning-expansion/fact-flip-minimal-v1"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def load(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig") as source:
        return [json.loads(line) for line in source if line.strip()]


def write(path: Path, rows: list[dict]) -> None:
    if path.exists():
        raise FileExistsError(f"preserve existing diagnostic file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as target:
        for row in rows:
            target.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def message_row(task: str, question: str, answer: str, group: str, facts: list[str], rules: list[str], variant: str) -> dict:
    record_id = f"minimal-{task}-{digest(group + '|' + variant)[:20]}"
    assistant = "推导：根据已知信息判断；答案：" + answer + "。"
    return {
        "id": record_id,
        "task": task,
        "category": task + "/direct-control",
        "difficulty": "direct-control",
        "question": question,
        "answer": answer,
        "group": group,
        "scene_group": group,
        "variant": variant,
        "facts": facts,
        "rules": rules,
        "proof_depth": 0 if answer == "无法确定" else 1,
        "source": "evaluation-only-counterfactual-derived-from-v4-test-query-v1",
        "split": "diagnostic",
        "messages": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": assistant},
        ],
    }


def size_rows() -> list[dict]:
    source = load(SOURCE / "size-test.proof.jsonl")
    entities = sorted({row[key] for row in source for key in ("query_a", "query_b") if row.get(key)})
    pairs = sorted({(row["query_a"], row["query_b"]) for row in source if row.get("query_a") and row.get("query_b")})
    rows = []
    for a, b in pairs:
        c = next((name for name in entities if name not in (a, b)), None)
        if c is None:
            raise ValueError(f"cannot find a third size entity for {a}>{b}")
        query = f"请根据已知信息回答。{a}比{b}大吗？"
        group = "minimal-size/" + digest(a + ">" + b)
        rows.extend([
            message_row("size", query, "是", group, [f"{a}比{b}大"], [], "yes"),
            message_row("size", query, "否", group, [f"{b}比{a}大"], [], "no"),
            message_row("size", query, "无法确定", group, [f"{a}比{c}大"], [], "unknown"),
        ])
    return rows


def information_rows() -> list[dict]:
    source = load(SOURCE / "information-test.proof.jsonl")
    people = sorted({row[key] for row in source for key in ("query_a",) if row.get(key)})
    places = sorted({row["query_b"] for row in source if row.get("query_b")})
    queries = sorted({(row["query_a"], row["query_b"]) for row in source if row.get("query_a") and row.get("query_b")})
    rows = []
    for person, place in queries:
        other_place = next((value for value in places if value != place), None)
        other_person = next((value for value in people if value != person), None)
        if other_place is None or other_person is None:
            raise ValueError(f"cannot construct an information counterfactual for {person}@{place}")
        rule = "每个人只能在一个地方"
        query = f"请根据已知信息回答。{rule}。{person}在{place}吗？"
        group = "minimal-information/" + digest(person + "@" + place)
        rows.extend([
            message_row("information", query, "是", group, [f"{person}在{place}"], [rule], "yes"),
            message_row("information", query, "否", group, [f"{person}在{other_place}"], [rule], "no"),
            message_row("information", query, "无法确定", group, [f"{other_person}在{place}"], [rule], "unknown"),
        ])
    return rows


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"preserve existing diagnostic directory: {OUT}")
    sizes, information = size_rows(), information_rows()
    write(OUT / "size.direct.jsonl", sizes)
    write(OUT / "information.direct.jsonl", information)
    manifest = {
        "schema": "minimal-one-edge-counterfactual-diagnostic-v1",
        "purpose": "evaluation only: keep the final query identical and change only one relation/assignment statement across yes/no/unknown variants",
        "source_test_files": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (SOURCE / "size-test.proof.jsonl", SOURCE / "information-test.proof.jsonl")
        },
        "files": {
            "size.direct.jsonl": {"rows": len(sizes), "sha256": hashlib.sha256((OUT / "size.direct.jsonl").read_bytes()).hexdigest()},
            "information.direct.jsonl": {"rows": len(information), "sha256": hashlib.sha256((OUT / "information.direct.jsonl").read_bytes()).hexdigest()},
        },
        "source_query_pairs": {"size": len(sizes) // 3, "information": len(information) // 3},
        "single_changed_statement_contract": {
            "size": "three one-edge worlds: A>B, B>A, or A>C; question A>B is byte-for-byte identical",
            "information": "one-place-per-person rule and question are fixed; only one person's location statement changes across yes/no/unknown",
        },
        "limitations": [
            "This is an evaluation-only minimal direct-retrieval diagnostic derived from query symbols in the already opened v4 test; it is not a blind or independent benchmark.",
            "Passing direct one-edge cases would not prove multi-step relational reasoning.",
            "The offline generator encodes stipulated relation/assignment semantics only to define diagnostic labels; it is never called at model runtime.",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
