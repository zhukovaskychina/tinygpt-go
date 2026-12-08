"""Validate emitted curriculum text without importing its generator or labeler."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict, deque
from itertools import groupby
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DIGITS = "一二三四五六七八九十"
FACT = re.compile(r"([^比]+)比([^比]+)([大小])")
QUERY = re.compile(r"([^比]+)比([^比]+)大吗？")


def parse_facts(parts):
    facts = []
    for sentence in parts:
        m = FACT.fullmatch(sentence)
        if not m:
            raise ValueError(f"bad fact {sentence}")
        facts.append(m.groups())
    return facts


def distance(edges, src, dest):
    adj = defaultdict(list)
    for a, b, rel in edges:
        hi, lo = (a, b) if rel == "大" else (b, a)
        adj[hi].append(lo)
    todo, known = deque([(src, 0)]), {src}
    while todo:
        name, d = todo.popleft()
        if name == dest:
            return d
        for other in adj[name]:
            if other not in known:
                known.add(other)
                todo.append((other, d + 1))
    return None


def check(ok, why):
    if not ok:
        raise ValueError(why)


def check_fields(row):
    check(row["messages"] == [{"role": "user", "content": row["question"]},
                              {"role": "assistant", "content": f"答案：{row['answer']}。"}], "message mismatch")
    check(row["group"] == row["counterfactual_group"] and row["split"] == "train", "group or split mismatch")


def binding_check(rows, pool):
    check(set(r["kind"] for r in rows) == {"copy", "ordinal", "left", "right", "larger", "smaller"}
          and len(rows) == 6, "missing binding view")
    for r in rows:
        q = r["question"].removeprefix("【抽取】")
        kind = r["kind"]
        if kind == "copy":
            target = q.split("：")[1].removesuffix("。")
            names = [target]
        elif kind == "ordinal":
            roster, order = q.split("。", 1)
            names = roster.removeprefix("名单：").split("、")
            ordinal = re.fullmatch(r"请写出第([一二三四])个名字。?", order)
            check(ordinal is not None, f"bad order {order}")
            target = names[DIGITS.index(ordinal.group(1))]
        else:
            *statements, request = q.split("。")
            facts = parse_facts(statements)
            at = DIGITS.index(request[1])
            a, b, sign = facts[at]
            names = [n for x, y, _ in facts for n in (x, y)]
            target = {"left": a, "right": b, "larger": a if sign == "大" else b,
                      "smaller": b if sign == "大" else a}[kind]
        check(target == r["answer"] and all(n in pool for n in names), f"binding mismatch {r['id']}")


def relation_check(rows, pool, hop, stats):
    variants = defaultdict(list)
    for r in rows:
        *sentences, query = r["question"].removeprefix("【推理】请根据已知信息回答。").split("。")
        facts = parse_facts(sentences)
        a, b = QUERY.fullmatch(query).groups()
        names = {n for x, y, _ in facts for n in (x, y)}
        check(a != b and {a, b} <= names <= pool, f"query or pool {r['id']}")
        forward = distance(facts, a, b)
        reverse = distance(facts, b, a)
        want = "是" if forward else "否" if reverse else "无法确定"
        check(r["answer"] == want, f"wrong {r['id']}")
        if r["variant"] in ("base", "rename") and want != "无法确定":
            check((forward or reverse) == hop, f"base hop mismatch {r['id']}")
        variants[r["variant"]].append((facts, (a, b), want))
        stats[f"{r['topology']}|{r['variant']}|{want}"] += 1
    check({"base", "flip"} <= variants.keys(), "missing counterfactual")
    for kind, entries in variants.items():
        check(len(entries) == 3 and {e[2] for e in entries} == {"是", "否", "无法确定"}, "unbalanced group")
        check(all(e[0] == entries[0][0] for e in entries), "evidence differs within triplet")
    base, flip = variants["base"], variants["flip"]
    old, new = base[0][0], flip[0][0]
    check(len(old) == len(new) and all(x[:2] == y[:2] for x, y in zip(old, new)), "unmatched edge positions")
    check(sum(x != y for x, y in zip(old, new)) == 1, "not a one-edge counterfactual")
    original_answers = {query: answer for _, query, answer in base}
    check(any(q in original_answers and original_answers[q] != a for _, q, a in flip), "no repeated query flipped")
    if "rename" in variants:
        src, dst = [], []
        for views, tokens in ((base, src), (variants["rename"], dst)):
            for facts, query, _ in views:
                tokens.extend(name for x, y, _ in facts for name in (x, y))
                tokens.extend(query)
        lookup = dict(zip(src, dst, strict=True))
        check([lookup[n] for n in src] == dst and not set(src).intersection(dst)
              and len(lookup) == len(set(dst)), "not a disjoint renaming")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.pack / "manifest.json").read_text(encoding="utf-8"))
    pool = set((ROOT / "data/train-names.txt").read_text(encoding="utf-8").splitlines())
    held = set((ROOT / "data/holdout-names.txt").read_text(encoding="utf-8").splitlines())
    check(not pool.intersection(held), "source pools overlap")
    for file, expected in manifest["stages"].items():
        path = args.pack / file
        with path.open("rb") as src:
            check(hashlib.file_digest(src, "sha256").hexdigest() == expected["sha256"], f"hash mismatch {file}")
        hop = None if file == "train-binding.jsonl" else int(re.fullmatch(r"train-hops(\d+)\.jsonl", file).group(1))
        stats, labels, seen = Counter(), Counter(), set()
        with path.open(encoding="utf-8") as src:
            for scene, members in groupby(map(json.loads, src), key=lambda r: r["scene"]):
                rows = list(members)
                check(scene not in seen and len({r["id"] for r in rows}) == len(rows), f"duplicate {scene}")
                seen.add(scene)
                for r in rows:
                    check_fields(r)
                    labels[r["kind"] if hop is None else r["answer"]] += 1
                if hop is None:
                    binding_check(rows, pool)
                else:
                    relation_check(rows, pool, hop, stats)
        check(len(seen) == manifest["scenes_per_stage"] and labels == expected["counts"]
              and sum(labels.values()) == expected["rows"], "count mismatch")
        print(json.dumps({"file": file, "scenes": len(seen), "verified": sum(labels.values()),
                          "counts": labels, "breakdown": stats}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
