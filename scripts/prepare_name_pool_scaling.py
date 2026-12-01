#!/usr/bin/env python3
"""Build four frozen name-pool views of the same 1600-row size course.

Arm A (pool008)  : exact source rows, 8 entity names.
Arm B (pool0160) : one consistent 8-name world per counterfactual group, 160 names total.
Arm C (pool3200) : a fresh mapping per row drawn from a 3200-name synthetic pool.
Arm D (real173)  : row-level mapping from 173 real two-character names mined from the
                   1998 People's Daily POS corpus (nr person / ns place).

Only entity surface strings change. Row count, ids, labels, categories, order and
question templates stay identical.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reasoning-diagnostics/name-pool-scaling-v2"
SOURCE = ROOT / "data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl"
INIT = ROOT / "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json"
DEFAULT_REAL = Path("C:/Users/zx187/Downloads/renmin.txt")
SEED = 20261130

LEAD_CHARS = (
    "甲乙丙丁戊己庚辛"
    "春夏秋冬东西南北中上下大小新古老少"
    "天地山水火土石金木雨雪风云日月星辰"
)
TAIL_CHARS = (
    "球杯盒桌灯书窗门笔纸帽衣花草木果杏橙苹蕉"
    "猫鸟兔蝶蜂石河雨水火土金木星天地海城塔桥楼"
    "房室厅园廊家田林森沙岛岸峰谷洞井泉溪湖潮"
    "钟铃鼓琴笛筐篮箱柜架床椅垫毯镜锁钥匙钉锤"
    "针线绳布绢丝绸皮革陶瓷铜铁银铅锡玻璃珠玉"
    "米面豆菜瓜桃梨枣栗松柏柳杨槐桂菊兰竹梅荷"
)
BLOCK = set("请根据已知信息回答。答案：比大吗是否无法确定在，；？0123456789 "
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz《》�")
PREFIX = "请根据已知信息回答。"
NAME_RE = re.compile(r"([一-鿿]{2})比|比([一-鿿]{2})大")
TAGGED = re.compile(r"([^/\s]+)/(\w+)")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> str:
    raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return sha(raw)


def is_cjk(ch: str) -> bool:
    return "一" <= ch <= "鿿"


def usable(name: str, vocab: set[str], banned: set[str]) -> bool:
    return (len(name) == 2 and name not in banned and set(name) <= vocab and not (set(name) & BLOCK)
            and is_cjk(name[0]) and is_cjk(name[1]))


def build_synthetic(vocab: set[str], banned: set[str]) -> list[str]:
    lead = [c for c in dict.fromkeys(LEAD_CHARS) if c in vocab and c not in BLOCK and is_cjk(c)]
    tail = [c for c in dict.fromkeys(TAIL_CHARS) if c in vocab and c not in BLOCK and is_cjk(c)]
    names = [a + b for a in lead for b in tail] + [b + a for a in lead for b in tail]
    seen: set[str] = set()
    out: list[str] = []
    for name in names:
        if name in seen or not usable(name, vocab, banned):
            continue
        seen.add(name)
        out.append(name)
    return out


def mine_real_names(path: Path, vocab: set[str], banned: set[str]) -> list[tuple[str, int]]:
    """Merge consecutive nr/ns/nt tokens, keep two-character mentions fully inside the vocab."""
    counts: dict[tuple[str, str], int] = {}

    def flush(buf: list[str], tag: str) -> None:
        if tag in ("nr", "ns", "nt") and buf:
            key = (tag, "".join(buf))
            counts[key] = counts.get(key, 0) + 1

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        buf: list[str] = []
        tag = ""
        for word, cur in TAGGED.findall(line):
            if cur == tag and tag in ("nr", "ns", "nt"):
                buf.append(word)
            else:
                flush(buf, tag)
                buf, tag = [word], cur
        flush(buf, tag)
    best: dict[str, int] = {}
    for (tag, name), freq in counts.items():
        if not usable(name, vocab, banned):
            continue
        best[name] = max(best.get(name, 0), freq)
    return sorted(best.items(), key=lambda item: (-item[1], item[0]))


def part_names(part: str) -> set[str]:
    for suffix in ("吗？", "？", "。"):
        if part.endswith(suffix):
            part = part[:-len(suffix)]
            break
    if part.endswith("大"):
        part = part[:-1]
    if "比" not in part:
        return set()
    left, right = part.split("比", 1)
    return {left, right}


def row_names(row: dict) -> list[str]:
    """Structural parse; a regex with an alternation would consume 比 and miss right-hand names."""
    names: set[str] = set()
    body = row["question"]
    if body.startswith(PREFIX):
        body = body[len(PREFIX):]
    for part in body.split("。"):
        names |= part_names(part)
    for key in ("query_subject", "query_object"):
        if row.get(key):
            names.add(row[key])
    return sorted(names)


def rename_row(row: dict, mapping: dict[str, str]) -> dict:
    ordered = sorted(mapping.items(), key=lambda kv: (-len(kv[0]), kv[0]))

    def rename(text: str) -> str:
        for old, new in ordered:
            text = text.replace(old, new)
        return text

    out = dict(row)
    out["question"] = rename(row["question"])
    out["messages"] = [{"role": m["role"], "content": rename(m["content"])} for m in row["messages"]]
    for key in ("facts", "support"):
        if row.get(key) is not None:
            out[key] = [rename(text) for text in row[key]]
    for key in ("query_subject", "query_object"):
        if row.get(key):
            out[key] = rename(row[key])
    out["source_version"] = "name-pool-scaling-v2"
    if out["messages"][0]["content"] != out["question"]:
        raise ValueError(f"renamed question mismatch: {row['id']}")
    return out


def rename_sequential(rows: list[dict], pool: list[str], seed: int) -> tuple[list[dict], int]:
    order = pool.copy()
    random.Random(seed).shuffle(order)
    cursor = 0
    out: list[dict] = []
    for row in rows:
        names = row_names(row)
        picked = [order[(cursor + offset) % len(order)] for offset in range(len(names))]
        cursor = (cursor + len(names)) % len(order)
        out.append(rename_row(row, dict(zip(names, picked, strict=True))))
    return out, cursor


def make_fit_probe(rows: list[dict], per_label: int = 32) -> list[dict]:
    by_label: dict[str, list[dict]] = {}
    for row in rows:
        by_label.setdefault(row["answer"], []).append(row)
    picked: list[dict] = []
    for label in sorted(by_label):
        pool = by_label[label]
        if len(pool) <= per_label:
            picked.extend(pool)
            continue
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
            question = f"请根据已知信息回答。{fa}比{fb}大。{qa}比{qb}大吗？"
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
    parser.add_argument("--real-corpus", default=str(DEFAULT_REAL))
    args = parser.parse_args()
    real_path = Path(args.real_corpus)
    if not real_path.exists():
        raise FileNotFoundError(f"People's Daily corpus not found: {real_path}")
    if OUT.exists():
        raise FileExistsError(f"preserving frozen package: {OUT}")

    source = read_jsonl(SOURCE)
    init = json.loads(INIT.read_text(encoding="utf-8-sig"))
    vocab = set(init["vocabulary"])
    source_names: set[str] = set()
    for row in source:
        source_names |= set(row_names(row))
    if len(source_names) != 8 or any(len(n) != 2 for n in source_names):
        raise ValueError(f"expected exactly eight two-rune source names, got {sorted(source_names)}")

    real_mentions = mine_real_names(real_path, vocab, banned=source_names)
    if len(real_mentions) < 197:
        raise ValueError(f"need 197 real names (173 pool + 24 holdout), mined {len(real_mentions)}")
    real_holdout_names = [name for name, _ in real_mentions[-24:]]
    real_pool_names = [name for name, _ in real_mentions[:-24]]

    banned = source_names | set(real_pool_names) | set(real_holdout_names)
    synthetic = build_synthetic(vocab, banned)
    if len(synthetic) < 3224:
        raise ValueError(f"need at least 3224 synthetic candidates, built {len(synthetic)}")
    random.Random(SEED).shuffle(synthetic)
    pool_c = synthetic[:3200]
    pool_b = synthetic[:160]
    synthetic_holdout_names = synthetic[3200:3224]

    groups = sorted({row["counterfactual_group"] for row in source})
    if len(groups) != 20:
        raise ValueError(f"expected 20 counterfactual groups, got {len(groups)}")
    group_mapping: dict[str, dict[str, str]] = {}
    for index, group in enumerate(groups):
        world = pool_b[index * 8: index * 8 + 8]
        random.Random(SEED * 1_000_003 + index).shuffle(world)
        group_mapping[group] = dict(zip(sorted(source_names), world, strict=True))

    arm_a = [dict(row) for row in source]
    arm_b = [rename_row(row, group_mapping[row["counterfactual_group"]]) for row in source]
    arm_c, _ = rename_sequential(source, pool_c, SEED * 7 + 1)
    arm_d, _ = rename_sequential(source, real_pool_names, SEED * 7 + 2)

    holdout_synthetic = make_holdout(synthetic_holdout_names, "unseen-name")
    holdout_real = make_holdout(real_holdout_names, "unseen-real-name")

    OUT.mkdir(parents=True)
    arms = {"pool008": arm_a, "pool0160": arm_b, "pool3200": arm_c, "real173": arm_d}
    files: dict[str, str] = {}
    for arm, rows in arms.items():
        files[f"train.{arm}.jsonl"] = write_jsonl(OUT / f"train.{arm}.jsonl", rows)
        files[f"fit-probe.{arm}.jsonl"] = write_jsonl(OUT / f"fit-probe.{arm}.jsonl", make_fit_probe(rows))
    files["new-name-holdout.direct.jsonl"] = write_jsonl(OUT / "new-name-holdout.direct.jsonl", holdout_synthetic)
    files["real-name-holdout.direct.jsonl"] = write_jsonl(OUT / "real-name-holdout.direct.jsonl", holdout_real)
    real_source_rows = [{"name": name, "frequency": freq} for name, freq in real_mentions]
    files["real-name-source.jsonl"] = write_jsonl(OUT / "real-name-source.jsonl", real_source_rows)

    manifest = {
        "schema": "name-pool-scaling-v2",
        "status": "frozen-before-training",
        "hypothesis": "Scaling the entity-name pool past the point where its combinations can be memorised forces the model to bind fact/query pairs by structure instead of by name identity.",
        "intervention": "Same 1600 source rows, ids, labels, categories, order, question template and update budget. Only entity surface strings differ: A keeps 8 names, B gives each counterfactual group its own 8-name world (160 names), C draws a per-row mapping from a 3200-name synthetic pool, D draws a per-row mapping from 173 real two-character People's Daily names.",
        "seed": SEED,
        "training_source": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
        "training_source_sha256": sha(SOURCE.read_bytes()),
        "training_source_rows": len(source),
        "source_names": sorted(source_names),
        "counterfactual_groups": len(groups),
        "real_name_source": {
            "path": str(real_path),
            "sha256": sha(real_path.read_bytes()),
            "extraction": "merge consecutive nr/ns/nt tokens from the 1998 People's Daily POS corpus; keep two-character mentions whose characters are all in the init checkpoint vocabulary and none in the prompt/parser blocklist; rank by frequency",
            "distinct_usable_names": len(real_mentions),
            "note": "the 10 MB corpus is not committed; extracted names with frequencies are stored in real-name-source.jsonl, and the corpus path plus SHA256 pin the input",
        },
        "arms": {
            "pool008": {"pool_size": 8, "renaming_unit": "none (source rows)", "distinct_names": 8},
            "pool0160": {"pool_size": 160, "renaming_unit": "counterfactual_group", "distinct_names": len(pool_b)},
            "pool3200": {"pool_size": 3200, "renaming_unit": "row",
                         "distinct_names": len({n for row in arm_c for n in row_names(row)})},
            "real173": {"pool_size": len(real_pool_names), "renaming_unit": "row",
                        "distinct_names": len({n for row in arm_d for n in row_names(row)})},
        },
        "holdouts": {
            "synthetic": {"names": sorted(synthetic_holdout_names), "rows": len(holdout_synthetic)},
            "real": {"names": sorted(real_holdout_names), "rows": len(holdout_real)},
        },
        "holdout_names_absent_from_all_arms": all(
            not any(n in json.dumps(r, ensure_ascii=False) for r in rows)
            for n in synthetic_holdout_names + real_holdout_names for rows in arms.values()
        ),
        "init_checkpoint": str(INIT.relative_to(ROOT)).replace("\\", "/"),
        "init_sha256": sha(INIT.read_bytes()),
        "vocabulary_source": "embedded in init checkpoint",
        "file_hashes": files,
        "limitations": [
            "arm C changes renaming grain as well as pool size, because 20 counterfactual groups is the maximum group-level granularity",
            "arm D reuses 173 real names across rows; its distinct-string count matches C but its name set is much smaller",
            "fit-probe files are samples of each arm's own training rows and measure fit, not generalization",
            "one seed and one fixed update budget cannot establish broad generalization",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("arms", "holdouts", "file_hashes")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
