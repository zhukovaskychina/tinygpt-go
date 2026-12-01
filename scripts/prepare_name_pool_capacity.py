#!/usr/bin/env python3
"""Build the above-capacity variant: 20,000 balanced rows per arm.

The previous 1,600-row course could be fitted to 96/96 by every arm, so a large
name pool only made memorisation cheaper. Here the row count is raised past what
this model can fit, and labels are balanced so the positive comparisons also
exceed the memorisation budget.

Arms: 8 source names, a 3200-name synthetic pool, and real person/place/org
names mined from externally downloaded Chinese NER corpora (MSRA, CLUENER,
Boson, Resume, Weibo, People's Daily NER).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "data/reasoning-diagnostics/name-pool-scaling-v2"
SOURCE = ROOT / "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"
OUT = ROOT / "data/reasoning-diagnostics/name-pool-capacity-v1"
ROWS = 20_000
SEED = 20261130
PREFIX = "请根据已知信息回答。"
BLOCK = set("请根据已知信息回答。答案：比大吗是否无法确定在，；？0123456789 "
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz《》�")
PERSON = {"PER", "PERSON", "NAME", "person_name", "name"}
PLACE = {"LOC", "GPE", "LOCATION", "location", "address"}
ORG = {"ORG", "ORGANIZATION", "organization", "company", "company_name", "org_name", "government"}
ARMS = ("pool008", "pool3200", "real")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def split_pair(part: str) -> tuple[str, str]:
    for suffix in ("吗？", "？", "。"):
        if part.endswith(suffix):
            part = part[:-len(suffix)]
            break
    if part.endswith("大"):
        part = part[:-1]
    left, right = part.split("比", 1)
    return left, right


def names_in(question: str) -> set[str]:
    body = question[len(PREFIX):] if question.startswith(PREFIX) else question
    found: set[str] = set()
    for part in body.split("。"):
        found |= set(split_pair(part))
    return found


def relation(question: str) -> str:
    body = question[len(PREFIX):]
    fact, query = body.split("。")
    fa, fb = split_pair(fact)
    qa, qb = split_pair(query)
    if (fa, fb) == (qa, qb):
        return "是"
    if (fa, fb) == (qb, qa):
        return "否"
    return "无法确定"


def usable(name: str, vocab: set[str]) -> bool:
    return (len(name) == 2 and all("一" <= ch <= "鿿" for ch in name)
            and set(name) <= vocab and not (set(name) & BLOCK))


def mine_core(paths: list[Path], vocab: set[str], banned: set[str]) -> set[str]:
    names: set[str] = set()
    for path in paths:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            for ent in row.get("entity_list") or []:
                name = ent.get("entity") or ""
                etype = ent.get("entity_type") or ""
                if etype in PERSON | PLACE | ORG and usable(name, vocab) and name not in banned:
                    names.add(name)
    return names


def pool_from(arm: str) -> list[str]:
    names: set[str] = set()
    for row in read_jsonl(V2 / f"train.{arm}.jsonl"):
        names |= names_in(row["question"])
    return sorted(names)


def generate(pool: list[str], labels: list[str]) -> list[dict]:
    rows: list[dict] = []
    for index, label in enumerate(labels):
        rng = random.Random(SEED * 1_000_003 + index)
        a, b, c = rng.sample(pool, 3)
        fact = f"{a}比{b}大。"
        if label == "是":
            query = f"{a}比{b}大吗？"
        elif label == "否":
            query = f"{b}比{a}大吗？"
        else:
            query = f"{a}比{c}大吗？" if index % 2 == 0 else f"{c}比{a}大吗？"
        question = PREFIX + fact + query
        if relation(question) != label:
            raise ValueError(f"label mismatch at row {index}")
        group = f"cap-scene-{index:05d}"
        rows.append({
            "id": f"cap-{index:05d}", "task": "size", "category": f"size-label-{label}",
            "difficulty": "basic", "answer": label, "question": question,
            "group": group, "scene_group": group,
            "messages": [{"role": "user", "content": question},
                         {"role": "assistant", "content": f"答案：{label}。"}],
        })
    return rows


def fit_probe(rows: list[dict], per_label: int = 32) -> list[dict]:
    by_label: dict[str, list[dict]] = {}
    for row in rows:
        by_label.setdefault(row["answer"], []).append(row)
    picked: list[dict] = []
    for label in sorted(by_label):
        pool = by_label[label]
        step = len(pool) / per_label
        picked.extend(pool[int(i * step)] for i in range(per_label))
    return picked


def make_holdout(names: list[str], prefix: str) -> list[dict]:
    rows: list[dict] = []
    for group_index in range(8):
        a, b, c = names[group_index * 3: group_index * 3 + 3]
        cases = [
            (a, b, a, b, "是"), (a, b, b, a, "否"),
            (b, a, a, b, "否"), (b, a, b, a, "是"),
            (a, b, a, c, "无法确定"), (a, b, c, a, "无法确定"),
        ]
        for direction, (fa, fb, qa, qb, answer) in enumerate(cases):
            question = f"{PREFIX}{fa}比{fb}大。{qa}比{qb}大吗？"
            group = f"{prefix}-triple-{group_index:02d}"
            rows.append({
                "id": f"{prefix}-{group_index:02d}-{direction}", "task": "size",
                "category": f"size-label-{answer}", "difficulty": "basic", "answer": answer,
                "question": question, "group": group, "scene_group": group,
                "messages": [{"role": "user", "content": question},
                             {"role": "assistant", "content": f"答案：{answer}。"}],
            })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpora", nargs="+", required=True,
                        help="JSONL NER files with text/entity_list fields")
    args = parser.parse_args()
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")

    init = json.loads((ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json").read_text(encoding="utf-8-sig"))
    vocab = set(init["vocabulary"])
    source = read_jsonl(SOURCE)
    source_names = set().union(*(names_in(row["question"]) for row in source))
    if len(source_names) != 8:
        raise ValueError(f"expected eight source names, got {sorted(source_names)}")

    synthetic_holdout_rows = read_jsonl(V2 / "new-name-holdout.direct.jsonl")
    synthetic_holdout = set().union(*(names_in(row["question"]) for row in synthetic_holdout_rows))
    pool3200 = pool_from("pool3200")
    if len(pool3200) != 3200:
        raise ValueError(f"expected 3200 synthetic names, got {len(pool3200)}")
    banned = source_names | synthetic_holdout | set(pool3200)
    core = sorted(mine_core([Path(path) for path in args.corpora], vocab, banned))
    random.Random(SEED).shuffle(core)
    if len(core) < 48:
        raise ValueError(f"need at least 48 real names, mined {len(core)}")
    real_holdout = core[:24]
    real_pool = core[24:]
    real_holdout_rows = make_holdout(real_holdout, "unseen-real-name")

    labels = ["是"] * 6_666 + ["否"] * 6_667 + ["无法确定"] * 6_667
    random.Random(SEED).shuffle(labels)
    pools = {"pool008": sorted(source_names), "pool3200": pool3200, "real": sorted(real_pool)}
    for arm, pool in pools.items():
        if len(pool) < 3:
            raise ValueError(f"pool too small: {arm} {len(pool)}")

    OUT.mkdir(parents=True)
    files: dict[str, str] = {}
    arm_info: dict[str, dict] = {}
    for arm in ARMS:
        rows = generate(pools[arm], labels)
        files[f"train.{arm}.jsonl"] = write_jsonl(OUT / f"train.{arm}.jsonl", rows)
        files[f"fit-probe.{arm}.jsonl"] = write_jsonl(OUT / f"fit-probe.{arm}.jsonl", fit_probe(rows))
        distinct = len({n for row in rows for n in names_in(row["question"])})
        arm_info[arm] = {"pool_size": len(pools[arm]), "distinct_names_in_rows": distinct,
                         "distinct_questions": len({row["question"] for row in rows})}
    files["real-name-holdout.direct.jsonl"] = write_jsonl(OUT / "real-name-holdout.direct.jsonl", real_holdout_rows)

    manifest = {
        "schema": "name-pool-capacity-v1",
        "status": "frozen-before-training",
        "hypothesis": "Once the training set exceeds what the model can fit, a large entity-name pool can no longer be solved by memorisation and must be solved by structural binding.",
        "intervention": "Same template, balanced labels and update budget across arms; only the entity name pool differs. Row count is 20,000, ten times the previous course.",
        "seed": SEED,
        "rows_per_arm": ROWS,
        "label_counts": {"是": 6666, "否": 6667, "无法确定": 6667},
        "source_names": sorted(source_names),
        "arms": arm_info,
        "holdouts": {
            "synthetic": str((V2 / "new-name-holdout.direct.jsonl").relative_to(ROOT)).replace("\\", "/"),
            "synthetic_sha256": sha((V2 / "new-name-holdout.direct.jsonl").read_bytes()),
            "real": str((OUT / "real-name-holdout.direct.jsonl").relative_to(ROOT)).replace("\\", "/"),
            "real_sha256": sha((OUT / "real-name-holdout.direct.jsonl").read_bytes()),
            "real_holdout_names": sorted(real_holdout),
        },
        "pool_sources": {
            "pool008": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
            "pool3200": str((V2 / "train.pool3200.jsonl").relative_to(ROOT)).replace("\\", "/"),
            "real": [str(Path(path)) for path in args.corpora],
        },
        "real_corpora": {str(Path(path)): sha(Path(path).read_bytes()) for path in args.corpora},
        "real_names_mined": len(core),
        "file_hashes": files,
        "limitations": [
            "labels are balanced here, unlike the 95% unknown source course; this is necessary so positive comparisons also exceed the memorisation budget",
            "pool008 has far fewer distinct questions than the other arms, so pool size and distinct-surface count co-vary",
            "the source NER corpora carry their own upstream licences, which this repository does not restate; the corpora are not committed",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": ROWS, "arms": arm_info, "real_mined": len(core),
                      "real_pool": len(real_pool), "real_holdout": len(real_holdout)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
