#!/usr/bin/env python3
"""校验 data/l0-copy-expand/v1：答案可复算、切分无泄漏、名字池正确、词表全覆盖。"""

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path("data/l0-copy-expand/v1")
VOCAB = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))
DIFFICULTY = {
    "train": "train",
    "dev-same": "same-entity",
    "dev-seen": "new-entity-seen-char",
    "dev-unseen": "new-entity-unseen-char",
}
EXPECTED_ROWS = {
    "t00-train": 4000, "t00-dev-same": 1000, "t00-dev-seen": 500, "t00-dev-unseen": 500,
    "t01-train": 4000, "t01-dev-same": 1000, "t01-dev-seen": 380, "t01-dev-unseen": 380,
    "t02-train": 4000, "t02-dev-same": 1000, "t02-dev-seen": 380, "t02-dev-unseen": 380,
    "t04v-train": 2000, "t04v-dev-same": 1000, "t04v-dev-seen": 200, "t04v-dev-unseen": 200,
    "train-all": 14000, "dev-all": 6920,
}

errors = []


def err(msg):
    errors.append(msg)


def load(name):
    p = ROOT / name
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def check_common(r, task, split, q, a):
    if r.get("task") != f"l0-{task}":
        err(f"{r.get('id')}: task mismatch {r.get('task')}")
    if r.get("difficulty") != DIFFICULTY[split]:
        err(f"{r.get('id')}: difficulty {r.get('difficulty')} != {DIFFICULTY[split]}")
    if r.get("question") != q:
        err(f"{r.get('id')}: question mismatch")
    if r.get("answer") != a:
        err(f"{r.get('id')}: answer {r.get('answer')} != {a}")
    if r.get("messages") != [
        {"role": "user", "content": q},
        {"role": "assistant", "content": f"答案：{a}。"},
    ]:
        err(f"{r.get('id')}: messages mismatch")
    if not r.get("group") or r.get("scene_group") != r.get("group"):
        err(f"{r.get('id')}: group/scene_group invalid")
    for ch in q + a:
        if ch not in VOCAB:
            err(f"{r.get('id')}: OOV char {ch!r}")


def check_t00(name, split, expected_names):
    rows = load(name)
    train_q = check_t00.train_q if split != "train" else None
    seen_q = set()
    for r in rows:
        m = re.fullmatch(r"请重复：(.+)。", r["question"])
        if not m:
            err(f"{r['id']}: bad copy question")
            continue
        s = m.group(1)
        check_common(r, "t00", split, r["question"], s)
        if r.get("support") != [s]:
            err(f"{r['id']}: support mismatch")
        if re.fullmatch(r"-?[1-9]\d*", s):
            pass
        else:
            m1 = re.fullmatch(r"([一-鿿])球", s)
            m2 = re.fullmatch(r"([一-鿿])球([一-鿿])球", s)
            if m1:
                if m1.group(1) not in expected_names:
                    err(f"{r['id']}: name {m1.group(1)} outside {split}")
            elif m2:
                for c in m2.groups():
                    if c not in expected_names:
                        err(f"{r['id']}: concat name {c} outside {split}")
            else:
                err(f"{r['id']}: unrecognized copy string {s!r}")
        if split != "train":
            if r["question"] in check_t00.train_q:
                err(f"{r['id']}: dev question leaked from train")
            if r["question"] in seen_q:
                err(f"{r['id']}: duplicate dev question")
            seen_q.add(r["question"])
    if split == "train":
        check_t00.train_q = {r["question"] for r in rows}
    return rows


def parse_fact(q):
    m = re.fullmatch(r"([一-鿿])球比([一-鿿])球大。(这句话里比较的是哪两个？|谁更大？)", q)
    if not m:
        return None
    return m.group(1), m.group(2), m.group(3)


def check_entity(task, split, expected_names):
    name = f"{task}-{split}.jsonl"
    rows = load(name)
    pairs = {}
    for r in rows:
        p = parse_fact(r["question"])
        if not p:
            err(f"{r['id']}: bad fact question")
            continue
        x, y, suffix = p
        fact = f"{x}球比{y}球大。"
        if x not in expected_names or y not in expected_names:
            err(f"{r['id']}: entity outside {split}")
        if task == "t01":
            if suffix != "这句话里比较的是哪两个？":
                err(f"{r['id']}: t01 suffix")
            ans = f"{x}球和{y}球"
        else:
            if suffix != "谁更大？":
                err(f"{r['id']}: t02 suffix")
            ans = f"{x}球"
        check_common(r, task, split, r["question"], ans)
        if r.get("support") != [fact]:
            err(f"{r['id']}: support mismatch")
        pairs.setdefault(r["group"], set()).add(frozenset((x, y)))
    for g, ps in pairs.items():
        if len(ps) != 1:
            err(f"{name}: group {g} has multiple pairs")
    check_entity.pairs[(task, split)] = {next(iter(s)) for s in pairs.values()}
    return rows


def check_value(split, expected_names):
    name = f"t04v-{split}.jsonl"
    rows = load(name)
    scenes = {}
    for r in rows:
        m = re.fullmatch(
            r"([一-鿿])的数是(-?\d+)，([一-鿿])的数是(-?\d+)。([一-鿿])的数是多少？",
            r["question"])
        if not m:
            err(f"{r['id']}: bad value question")
            continue
        a, x, b, y, q = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        if a not in expected_names or b not in expected_names or q not in expected_names:
            err(f"{r['id']}: name outside {split}")
        if q not in (a, b):
            err(f"{r['id']}: query name not in scene")
            continue
        ans = x if q == a else y
        check_common(r, "t04v", split, r["question"], ans)
        if r.get("support") != [f"{q}的数是{ans}。"]:
            err(f"{r['id']}: support mismatch")
        scenes.setdefault(r["group"], set()).add((q, ans))
        scenes.setdefault(r["group"], set()).add(("__pair__", frozenset((a, b))))
    for g, vals in scenes.items():
        whos = {v[0] for v in vals if v[0] != "__pair__"}
        pairs = {v[1] for v in vals if v[0] == "__pair__"}
        if len(whos) != 2:
            err(f"{name}: group {g} does not ask both fields")
        if len(pairs) != 1:
            err(f"{name}: group {g} has multiple scenes")
    check_value.pairs[split] = {next(iter({v[1] for v in vals if v[0] == "__pair__"})) for vals in scenes.values()}
    return rows


def main():
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    train_names = manifest["names"]["train"]
    seen_names = manifest["names"]["dev-seen"]
    unseen_names = manifest["names"]["dev-unseen"]
    if len(train_names) != 120 or len(seen_names) != 20 or len(unseen_names) != 20:
        err("name pool sizes wrong")
    if set(train_names) & set(seen_names + unseen_names) or set(seen_names) & set(unseen_names):
        err("name pools overlap")
    for c in train_names + seen_names + unseen_names:
        if c not in VOCAB:
            err(f"name char OOV: {c!r}")
    expected = {
        "train": set(train_names),
        "dev-same": set(train_names),
        "dev-seen": set(seen_names),
        "dev-unseen": set(unseen_names),
    }

    # 文件 SHA/行数与 manifest 一致。
    for name, sha in manifest["files"].items():
        p = ROOT / name
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        if got != sha:
            err(f"{name}: sha mismatch")
        rows = sum(1 for _ in p.open(encoding="utf-8"))
        if rows != manifest["rows"][name]:
            err(f"{name}: manifest rows {manifest['rows'][name]} != {rows}")
        if EXPECTED_ROWS.get(name.removesuffix(".jsonl")) != rows:
            err(f"{name}: expected rows {EXPECTED_ROWS.get(name.removesuffix('.jsonl'))} != {rows}")

    check_t00.train_q = set()
    check_entity.pairs = {}
    check_value.pairs = {}

    for split, names in expected.items():
        check_t00(f"t00-{split}.jsonl", split, names)

    for task in ("t01", "t02"):
        for split, names in expected.items():
            check_entity(task, split, names)

    for split, names in expected.items():
        check_value(split, names)

    # 同任务内 train/dev 的实体对不能重叠。
    for task in ("t01", "t02"):
        train_set = check_entity.pairs[(task, "train")]
        for split in ("dev-same", "dev-seen", "dev-unseen"):
            if train_set & check_entity.pairs[(task, split)]:
                err(f"{task}: train/{split} pair overlap")
    train_v = check_value.pairs["train"]
    for split in ("dev-same", "dev-seen", "dev-unseen"):
        if train_v & check_value.pairs[split]:
            err(f"t04v: train/{split} pair overlap")

    # train-all / dev-all 只是重排：ID 集合必须与各分片一致。
    train_ids = set()
    for task in ("t00", "t01", "t02", "t04v"):
        train_ids |= {r["id"] for r in load(f"{task}-train.jsonl")}
    dev_ids = set()
    for task in ("t00", "t01", "t02", "t04v"):
        for split in ("dev-same", "dev-seen", "dev-unseen"):
            dev_ids |= {r["id"] for r in load(f"{task}-{split}.jsonl")}
    if {r["id"] for r in load("train-all.jsonl")} != train_ids:
        err("train-all IDs differ from per-task train unions")
    if {r["id"] for r in load("dev-all.jsonl")} != dev_ids:
        err("dev-all IDs differ from per-task dev unions")

    # 每个分片内 ID 唯一。
    for name in manifest["files"]:
        if name in ("train-all.jsonl", "dev-all.jsonl"):
            continue
        ids = [r["id"] for r in load(name)]
        if len(ids) != len(set(ids)):
            err(f"{name}: duplicate IDs")

    if errors:
        for e in errors:
            print("FAIL:", e)
        raise SystemExit(1)

    print("PASS")
    for name in sorted(manifest["rows"]):
        print(f"  {name}  rows={manifest['rows'][name]}")


if __name__ == "__main__":
    main()
