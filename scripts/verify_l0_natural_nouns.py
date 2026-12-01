#!/usr/bin/env python3
"""校验 data/l0-natural-nouns/v1：答案可复算、切分无泄漏、风格/类别/词表一致。"""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path("data/l0-natural-nouns/v1")
VOCAB = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))
CATS = set("花鸟鱼虫兽")
EXPECTED = {
    ("bare", "t00", "train"): 2000, ("bare", "t00", "dev-same"): 400, ("bare", "t00", "dev-new"): 400,
    ("bare", "t01", "train"): 1600, ("bare", "t01", "dev-same"): 400, ("bare", "t01", "dev-new"): 380,
    ("bare", "t02", "train"): 1600, ("bare", "t02", "dev-same"): 400, ("bare", "t02", "dev-new"): 380,
    ("suffix", "t00", "train"): 2000, ("suffix", "t00", "dev-same"): 400, ("suffix", "t00", "dev-new"): 400,
    ("suffix", "t01", "train"): 1600, ("suffix", "t01", "dev-same"): 400, ("suffix", "t01", "dev-new"): 380,
    ("suffix", "t02", "train"): 1600, ("suffix", "t02", "dev-same"): 400, ("suffix", "t02", "dev-new"): 380,
}

errors = []


def err(msg):
    errors.append(msg)


def load(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def check_common(r, task, style, split, q, a, difficulty, support):
    if r.get("task") != f"l0-{task}": err(f"{r.get('id')}: task")
    if r.get("category") != f"l0-{task}": err(f"{r.get('id')}: category")
    if r.get("style") != style: err(f"{r.get('id')}: style {r.get('style')} != {style}")
    if r.get("difficulty") != difficulty: err(f"{r.get('id')}: difficulty")
    if r.get("question") != q: err(f"{r.get('id')}: question")
    if r.get("answer") != a: err(f"{r.get('id')}: answer {r.get('answer')} != {a}")
    if r.get("support") != support: err(f"{r.get('id')}: support")
    if r.get("messages") != [
        {"role": "user", "content": q},
        {"role": "assistant", "content": f"答案：{a}。"},
    ]:
        err(f"{r.get('id')}: messages")
    if not r.get("group") or r.get("scene_group") != r.get("group"): err(f"{r.get('id')}: group")
    for ch in q + a + "".join(support):
        if ch not in VOCAB: err(f"{r.get('id')}: OOV {ch!r}")


def strip_entity(s, style):
    if style == "suffix":
        if not s.endswith("球"): return None
        return s[:-1]
    return s


def check_copy(style, split, expected_nouns, rows):
    entities = {n + ("球" if style == "suffix" else "") for n in expected_nouns}
    seen_q = set()
    kinds = {"single": 0, "concat": 0}
    for r in rows:
        m = re.fullmatch(r"请重复：(.+)。", r["question"])
        if not m:
            err(f"{r['id']}: bad copy question")
            continue
        s = m.group(1)
        check_common(r, "t00", style, split, r["question"], s, r["difficulty"], [s])
        if s in entities:
            kinds["single"] += 1
        else:
            splits = [(e, s[len(e):]) for e in entities if s.startswith(e) and s[len(e):] in entities]
            if len(splits) != 1:
                err(f"{r['id']}: cannot parse copy string {s!r} (splits={splits})")
            else:
                kinds["concat"] += 1
        if style == "bare" and "球" in s:
            err(f"{r['id']}: bare copy contains 球")
        if split != "train":
            if r["question"] in seen_q: err(f"{r['id']}: duplicate dev question")
            seen_q.add(r["question"])
    return kinds


def check_entity(style, task, split, expected_nouns, rows):
    pairs = {}
    for r in rows:
        m = re.fullmatch(r"([^比]+)比([^大]+)大。(这句话里比较的是哪两个？|谁更大？)", r["question"])
        if not m:
            err(f"{r['id']}: bad fact question")
            continue
        x, y, suffix = m.group(1), m.group(2), m.group(3)
        xn, yn = strip_entity(x, style), strip_entity(y, style)
        if xn not in expected_nouns or yn not in expected_nouns:
            err(f"{r['id']}: noun outside {split}")
        fact = f"{x}比{y}大。"
        if task == "t01":
            if suffix != "这句话里比较的是哪两个？": err(f"{r['id']}: t01 suffix")
            ans = f"{x}和{y}"
        else:
            if suffix != "谁更大？": err(f"{r['id']}: t02 suffix")
            ans = x
        check_common(r, task, style, split, r["question"], ans, r["difficulty"], [fact])
        pairs.setdefault(r["group"], set()).add(frozenset((xn, yn)))
    for g, ps in pairs.items():
        if len(ps) != 1: err(f"{style}/{task}/{split}: group {g} multiple pairs")
    return {next(iter(p)) for p in pairs.values()}


def main():
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    train_nouns = set(manifest["nouns"]["train"])
    dev_nouns = set(manifest["nouns"]["dev"])
    if len(train_nouns) != 50 or len(dev_nouns) != 20 or train_nouns & dev_nouns:
        err("noun pool sizes/overlap")
    all_nouns = train_nouns | dev_nouns
    for n in all_nouns:
        if not (2 <= len(n) <= 3) or any(c not in VOCAB for c in n):
            err(f"noun vocab/length: {n}")
        if "球" in n or "比" in n or "大" in n or "和" in n:
            err(f"noun forbidden char: {n}")
    for a in all_nouns:
        for b in all_nouns:
            if a != b and a in b:
                err(f"noun containment: {a} in {b}")

    train_chars = set("".join(train_nouns))
    for n, info in manifest.get("dev_char_overlap", {}).items():
        miss = [c for c in n if c not in train_chars]
        if info.get("all_chars_seen") != (not miss) or info.get("missing") != miss:
            err(f"dev_char_overlap mismatch: {n}")

    # 文件 SHA/行数。
    for name, sha in manifest["files"].items():
        p = ROOT / name
        if not p.exists(): err(f"missing {name}"); continue
        if hashlib.sha256(p.read_bytes()).hexdigest() != sha: err(f"{name}: sha")
        if manifest["rows"][name] != sum(1 for _ in p.open(encoding="utf-8")): err(f"{name}: rows")

    copy_kinds = {}
    entity_pairs = {}
    for style in ("bare", "suffix"):
        expected = {"train": train_nouns, "dev-same": train_nouns, "dev-new": dev_nouns}
        for split, nouns in expected.items():
            rows = load(ROOT / style / f"t00-{split}.jsonl")
            if len(rows) != EXPECTED[(style, "t00", split)]: err(f"{style}/t00/{split}: count")
            copy_kinds[(style, split)] = check_copy(style, split, nouns, rows)
        for task in ("t01", "t02"):
            for split, nouns in expected.items():
                rows = load(ROOT / style / f"{task}-{split}.jsonl")
                if len(rows) != EXPECTED[(style, task, split)]: err(f"{style}/{task}/{split}: count")
                entity_pairs[(style, task, split)] = check_entity(style, task, split, nouns, rows)

    for style in ("bare", "suffix"):
        if copy_kinds[(style, "train")] != {"single": 1000, "concat": 1000}:
            err(f"{style}/t00/train kinds {copy_kinds[(style,'train')]}")
        if copy_kinds[(style, "dev-same")] != {"single": 0, "concat": 400}:
            err(f"{style}/t00/dev-same kinds {copy_kinds[(style,'dev-same')]}")
        if copy_kinds[(style, "dev-new")] != {"single": 20, "concat": 380}:
            err(f"{style}/t00/dev-new kinds {copy_kinds[(style,'dev-new')]}")
        for task in ("t01", "t02"):
            train_pairs = entity_pairs[(style, task, "train")]
            for split in ("dev-same", "dev-new"):
                if train_pairs & entity_pairs[(style, task, split)]:
                    err(f"{style}/{task}: train/{split} pair overlap")

    # 精确题面不能从 train 泄漏到 dev（t05 dev-seen 是显式的拟合检查，不在此列）。
    for style in ("bare", "suffix"):
        for task in ("t00", "t01", "t02"):
            train_q = {r["question"] for r in load(ROOT / style / f"{task}-train.jsonl")}
            for split in ("dev-same", "dev-new"):
                for r in load(ROOT / style / f"{task}-{split}.jsonl"):
                    if r["question"] in train_q:
                        err(f"{style}/{task}/{split}: exact question leaked from train")

    # train-all/dev-all 是重排视图。
    for style in ("bare", "suffix"):
        train_ids = set()
        for task in ("t00", "t01", "t02"):
            train_ids |= {r["id"] for r in load(ROOT / style / f"{task}-train.jsonl")}
        if {r["id"] for r in load(ROOT / style / "train-all.jsonl")} != train_ids:
            err(f"{style}/train-all IDs")
        dev_ids = set()
        for split in ("dev-same", "dev-new"):
            for task in ("t00", "t01", "t02"):
                dev_ids |= {r["id"] for r in load(ROOT / style / f"{task}-{split}.jsonl")}
        if {r["id"] for r in load(ROOT / style / "dev-all.jsonl")} != dev_ids:
            err(f"{style}/dev-all IDs")

    # category 探针。
    cat_map = {}
    for cat, ns in manifest["nouns"]["categories"].items():
        for n in ns["train"]: cat_map[n] = cat
        for n in ns["dev"]: cat_map[n] = cat
    for split, nouns, difficulty in (
        ("train", train_nouns, "train"),
        ("dev-seen", train_nouns, "same-entity"),
        ("dev-new", dev_nouns, "new-entity"),
    ):
        rows = load(ROOT / "category" / f"t05-{split}.jsonl")
        if len(rows) != len(nouns): err(f"t05/{split}: count")
        got = []
        for r in rows:
            m = re.fullmatch(r"(.+)属于哪一类？花、鸟、鱼、虫、兽。", r["question"])
            if not m:
                err(f"{r['id']}: bad category question"); continue
            noun = m.group(1)
            cat = cat_map.get(noun)
            if noun not in nouns or cat is None:
                err(f"{r['id']}: noun/category outside {split}"); continue
            got.append(noun)
            check_common(r, "t05", "category", split, r["question"], cat, difficulty, [f"{noun}属于{cat}。"])
            if r.get("noun_category") != cat: err(f"{r['id']}: noun_category")
        if set(got) != set(nouns) or len(got) != len(set(got)):
            err(f"t05/{split}: noun set")

    # 每个分片内 ID 唯一（合并视图除外）。
    for name in manifest["files"]:
        if name.endswith("train-all.jsonl") or name.endswith("dev-all.jsonl"):
            continue
        ids = [r["id"] for r in load(ROOT / name)]
        if len(ids) != len(set(ids)): err(f"{name}: duplicate IDs")

    if errors:
        for e in errors:
            print("FAIL:", e)
        raise SystemExit(1)
    print("PASS")
    for k in sorted(manifest["rows"]):
        print(f"  {k}  rows={manifest['rows'][k]}")


if __name__ == "__main__":
    main()
