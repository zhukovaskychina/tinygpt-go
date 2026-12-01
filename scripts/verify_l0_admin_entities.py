#!/usr/bin/env python3
"""校验 data/l0-admin-entities/v1：实体、类型、隶属、层级、风格与切分。"""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path("data/l0-admin-entities/v1")
VOCAB = set(Path("data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8"))
LEVELS = ["国家", "省份", "城市", "县区", "乡镇"]
ORDER = {x: i for i, x in enumerate(LEVELS)}
EXPECTED = {
    ("t10", "train"): 33, ("t10", "dev-same"): 33, ("t10", "dev-new"): 9,
    ("t11", "train"): 33, ("t11", "dev-same"): 33, ("t11", "dev-new"): 9,
    ("t12", "train"): 25, ("t12", "dev-same"): 25, ("t12", "dev-new"): 7,
    ("t13", "train"): 25, ("t13", "dev-same"): 25, ("t13", "dev-new"): 7,
    ("t14", "train"): 8, ("t14", "dev-same"): 8,
    ("t15", "train"): 33, ("t15", "dev-same"): 33, ("t15", "dev-new"): 9,
}
TYPE_RE = re.compile(r"^(?:【(.+)】|(.+))是一个(国家|省份|城市|县区|乡镇)。$")
PARENT_RE = re.compile(r"^(?:【(.+)】|(.+))属于(?:【(.+)】|(.+))。$")
errors = []


def err(msg):
    errors.append(msg)


def load(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def check_common(r, task, style, split, q, a, difficulty, support):
    if r.get("task") != f"l0-{task}": err(f"{r.get('id')}: task")
    if r.get("category") != f"l0-{task}": err(f"{r.get('id')}: category")
    if r.get("style") != style: err(f"{r.get('id')}: style")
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


def split_fact(q, prefix=None):
    if prefix and q.startswith(prefix):
        q = q[len(prefix):]
    if "。" not in q:
        return None, None
    fact, rest = q.split("。", 1)
    return fact + "。", rest


def parse_type_fact(f):
    m = TYPE_RE.fullmatch(f)
    if not m:
        return None, None
    return (m.group(1) or m.group(2)), m.group(3)


def parse_parent_fact(f):
    m = PARENT_RE.fullmatch(f)
    if not m:
        return None, None
    return (m.group(1) or m.group(2)), (m.group(3) or m.group(4))


def check_entity_style(style, text, entities):
    if style == "marked":
        for n in entities:
            if f"【{n}】" not in text: err(f"marked text missing 【{n}】: {text}")
        if "【" not in text or "】" not in text: err(f"marked text missing brackets: {text}")
    else:
        if "【" in text or "】" in text: err(f"plain text contains brackets: {text}")


def check_t10(style, split, entities, difficulty):
    rows = load(ROOT / style / f"t10-{split}.jsonl")
    if len(rows) != EXPECTED[("t10", split)]: err(f"t10/{style}/{split}: count")
    for r in rows:
        fact, rest = split_fact(r["question"], "请找出句子里的实体：")
        if fact is None: err(f"{r['id']}: t10 fact"); continue
        n, lv = parse_type_fact(fact)
        if n not in entities or lv != ENTITIES_TYPE.get(n): err(f"{r['id']}: t10 entity/type")
        if split == "dev-same" and rest != "": err(f"{r['id']}: t10 dev-same rest")
        if split != "dev-same" and rest != "这句话里的实体是什么？": err(f"{r['id']}: t10 rest {rest!r}")
        check_entity_style(style, fact, [n])
        check_common(r, "t10", style, split, r["question"], n, difficulty, [fact])


def check_t11(style, split, entities, difficulty):
    rows = load(ROOT / style / f"t11-{split}.jsonl")
    if len(rows) != EXPECTED[("t11", split)]: err(f"t11/{style}/{split}: count")
    for r in rows:
        fact, rest = split_fact(r["question"])
        if fact is None: err(f"{r['id']}: t11 fact"); continue
        n, lv = parse_type_fact(fact)
        if n not in entities or lv != ENTITIES_TYPE.get(n): err(f"{r['id']}: t11 entity/type")
        want = f"{n}的级别是什么？" if split == "dev-same" else f"{n}是什么级别？"
        if rest != want: err(f"{r['id']}: t11 rest {rest!r} != {want!r}")
        check_entity_style(style, fact, [n])
        check_common(r, "t11", style, split, r["question"], lv, difficulty, [fact])


def check_t12(style, split, entities, difficulty):
    rows = load(ROOT / style / f"t12-{split}.jsonl")
    if len(rows) != EXPECTED[("t12", split)]: err(f"t12/{style}/{split}: count")
    for r in rows:
        fact, rest = split_fact(r["question"], "请找出句子里的两个实体：")
        if fact is None: err(f"{r['id']}: t12 fact"); continue
        n, p = parse_parent_fact(fact)
        if n not in entities or PARENTS.get(n) != p: err(f"{r['id']}: t12 parent")
        if split == "dev-same" and rest != "": err(f"{r['id']}: t12 dev-same rest")
        if split != "dev-same" and rest != "这句话里有哪两个实体？": err(f"{r['id']}: t12 rest {rest!r}")
        check_entity_style(style, fact, [n, p])
        check_common(r, "t12", style, split, r["question"], f"{n}和{p}", difficulty, [fact])


def check_t13(style, split, entities, difficulty):
    rows = load(ROOT / style / f"t13-{split}.jsonl")
    if len(rows) != EXPECTED[("t13", split)]: err(f"t13/{style}/{split}: count")
    for r in rows:
        fact, rest = split_fact(r["question"])
        if fact is None: err(f"{r['id']}: t13 fact"); continue
        n, p = parse_parent_fact(fact)
        if n not in entities or PARENTS.get(n) != p: err(f"{r['id']}: t13 parent")
        want = f"{n}的上一级是什么？" if split == "dev-same" else f"{n}属于哪里？"
        if rest != want: err(f"{r['id']}: t13 rest {rest!r} != {want!r}")
        check_entity_style(style, fact, [n, p])
        check_common(r, "t13", style, split, r["question"], p, difficulty, [fact])


def check_t14(style, split):
    rows = load(ROOT / style / f"t14-{split}.jsonl")
    if len(rows) != EXPECTED[("t14", split)]: err(f"t14/{style}/{split}: count")
    for r in rows:
        m = re.fullmatch(r"(?:请比较：)?(.+)和(.+)，哪个级别更高？", r["question"])
        if not m:
            err(f"{r['id']}: t14 question"); continue
        a, b = m.group(1), m.group(2)
        if a not in ORDER or b not in ORDER or a == b: err(f"{r['id']}: t14 levels")
        hi = a if ORDER[a] < ORDER[b] else b
        lo = b if hi == a else a
        check_common(r, "t14", style, split, r["question"], hi, "train", [f"{hi}高于{lo}。"])
        if split == "dev-same" and not r["question"].startswith("请比较："): err(f"{r['id']}: t14 dev-same prefix")


def check_t15(style, split, entities, difficulty):
    rows = load(ROOT / style / f"t15-{split}.jsonl")
    if len(rows) != EXPECTED[("t15", split)]: err(f"t15/{style}/{split}: count")
    for r in rows:
        m = re.fullmatch(r"(?:【(.+)】|(.+))(?:是什么级别？|属于哪一级？)", r["question"])
        if not m:
            err(f"{r['id']}: t15 question"); continue
        n = m.group(1) or m.group(2)
        if n not in entities: err(f"{r['id']}: t15 entity")
        if split == "dev-same" and not r["question"].endswith("属于哪一级？"): err(f"{r['id']}: t15 dev-same suffix")
        if split != "dev-same" and not r["question"].endswith("是什么级别？"): err(f"{r['id']}: t15 suffix")
        check_entity_style(style, r["question"], [n])
        check_common(r, "t15", style, split, r["question"], ENTITIES_TYPE[n], difficulty,
                     [f"{n}是一个{ENTITIES_TYPE[n]}。"])


def main():
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    global ENTITIES_TYPE, PARENTS
    ENTITIES_TYPE = manifest["types"]
    PARENTS = manifest["parents"]
    train = set(manifest["entities"]["train"])
    dev = set(manifest["entities"]["dev"])
    if len(train) != 33 or len(dev) != 9 or train & dev: err("entity split")
    if set(ENTITIES_TYPE) != train | dev: err("types set")
    alln = train | dev
    for n in alln:
        if not (2 <= len(n) <= 4) or any(c not in VOCAB for c in n): err(f"entity vocab/len: {n}")
        if any(c in n for c in "是属和于。？：【】"): err(f"entity forbidden: {n}")
    for a in alln:
        for b in alln:
            if a != b and a in b: err(f"entity containment: {a} in {b}")
    for n, p in PARENTS.items():
        if p not in train: err(f"parent not in train: {n}->{p}")
        if ENTITIES_TYPE[n] == "国家": err(f"country has parent: {n}")

    for name, sha in manifest["files"].items():
        p = ROOT / name
        if not p.exists(): err(f"missing {name}"); continue
        if hashlib.sha256(p.read_bytes()).hexdigest() != sha: err(f"{name}: sha")
        if manifest["rows"][name] != sum(1 for _ in p.open(encoding="utf-8")): err(f"{name}: rows")

    for style in ("plain", "marked"):
        check_t10(style, "train", train, "train")
        check_t10(style, "dev-same", train, "same-entity")
        check_t10(style, "dev-new", dev, "new-entity")
        check_t11(style, "train", train, "train")
        check_t11(style, "dev-same", train, "same-entity")
        check_t11(style, "dev-new", dev, "new-entity")
        check_t12(style, "train", train, "train")
        check_t12(style, "dev-same", train, "same-entity")
        check_t12(style, "dev-new", dev, "new-entity")
        check_t13(style, "train", train, "train")
        check_t13(style, "dev-same", train, "same-entity")
        check_t13(style, "dev-new", dev, "new-entity")
        check_t14(style, "train")
        check_t14(style, "dev-same")
        check_t15(style, "train", train, "train")
        check_t15(style, "dev-same", train, "same-entity")
        check_t15(style, "dev-new", dev, "new-entity")

        train_q = set()
        for task in ("t10", "t11", "t12", "t13", "t14", "t15"):
            p = ROOT / style / f"{task}-train.jsonl"
            if p.exists(): train_q |= {r["question"] for r in load(p)}
        for split in ("dev-same", "dev-new"):
            for task in ("t10", "t11", "t12", "t13", "t14", "t15"):
                p = ROOT / style / f"{task}-{split}.jsonl"
                if p.exists():
                    for r in load(p):
                        if r["question"] in train_q: err(f"{style}/{task}/{split}: exact leakage")

        train_ids = {r["id"] for r in load(ROOT / style / "train-all.jsonl")}
        union = set()
        for task in ("t10", "t11", "t12", "t13", "t14", "t15"):
            union |= {r["id"] for r in load(ROOT / style / f"{task}-train.jsonl")}
        if train_ids != union: err(f"{style}/train-all IDs")
        dev_ids = {r["id"] for r in load(ROOT / style / "dev-all.jsonl")}
        union = set()
        for split in ("dev-same", "dev-new"):
            for task in ("t10", "t11", "t12", "t13", "t14", "t15"):
                p = ROOT / style / f"{task}-{split}.jsonl"
                if p.exists(): union |= {r["id"] for r in load(p)}
        if dev_ids != union: err(f"{style}/dev-all IDs")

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
