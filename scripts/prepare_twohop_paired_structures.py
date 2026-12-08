"""Offline balanced two-hop worlds with meaning-preserving name and fact-order interventions."""
import argparse
from collections import Counter, defaultdict
import itertools
import json
from pathlib import Path
import random
import re
import subprocess
import sys

from audit_entity_bridge import PREFIX, inspect_question
from audit_held_name_exposure import NameMatcher
from bridge_degree_six import digest, distance, require, write
from prepare_open_rewire import parse as parse_short
from verify_role_expansion import old_data, public_names

ROOT = Path(__file__).resolve().parents[1]
DIAG = ROOT / "data/reasoning-diagnostics"
KINDS = ("path-sham", "gain-loss")
EDITS = ("rename-within", "rename-disjoint", "reverse-facts", "rename-and-shuffle")
WIDTHS = ("1", "2", "3", "4", "mixed")
LABELS = ("是", "否", "无法确定")
INTRO = "请根据已知信息回答。"
LONG = "只按题中的比较回答，不能确定就答无法确定。名单："


def read_rows(p):
    with p.open("rb") as f:
        yield from map(json.loads, f)


def freeze_names():
    protected, hashes = public_names(old_data()[0])
    extra = ROOT / "out/single-fact-role-expansion-verified-20261202-v1/extracted"
    paths = {"I-fit": extra/"eval/train.jsonl", "I-repair": extra/"eval/dev-known.jsonl",
             "mixed-known": DIAG/"one-fact-mixed-length-v1/dev-known.jsonl",
             "mixed-novel": DIAG/"one-fact-mixed-length-v1/dev-novel.jsonl"}
    for tag, p in paths.items():
        protected[tag] = {n for row in read_rows(p) for n in row["pair"]}
        hashes[tag] = digest(p)
    forbidden = set.union(*protected.values())
    matcher = NameMatcher(sorted(forbidden))
    p = DIAG/"one-fact-role-expansion-v1/scene-pairs.jsonl"
    require(digest(p) == "3167e455b5264196ef4fd0532a17afa9545941eeda459f62ad54fdb410930470", "wrong broad-name source")
    names = {n for row in read_rows(p) for n in row["pair"]}
    tiny = ROOT/"out/twohop-whole-scene-h-20261202-v2/degree/tiny-fit/degree-control-fit.jsonl"
    easy = {name for row in read_rows(tiny) if row["name_style"] == "simple" for name in inspect_question(row["question"]).roster}
    allowed = sorted(n for n in names | easy if re.fullmatch("[\u3400-\u9fff]+", n)
                     and not set(n) & set("比大小") and not any(matcher.hits(n)))
    pools = {k: [n for n in allowed if len(n) == k] for k in range(1, 5)}
    require(all(len(v) >= 30 for v in pools.values()), "insufficient distinct safe names")
    return pools, matcher, {**hashes, "I-scenes": digest(p), "H-simple-source": digest(tiny)}


def draw_names(lengths, pools, rng, excluded=()):
    values = {}
    skip = set(excluded)
    for width in sorted(set(lengths)):
        choices = rng.sample([n for n in pools[width] if n not in skip], lengths.count(width))
        values[width] = iter(choices)
    return [next(values[width]) for width in lengths]


def geometry(lanes, extended):
    chains = [list(range(3*i, 3*i+3)) for i in range(lanes)]
    base = [(x, y) for chain in chains for x, y in zip(chain, chain[1:])]
    if extended:
        for i, chain in enumerate(chains):
            base.extend(((3*lanes+2*i, chain[0]), (chain[-1], 3*lanes+2*i+1)))
    a, b = chains[:2]
    cut = list(base)
    cut[0], cut[2] = (a[0], b[1]), (b[0], a[1])
    swap = {a[1]: b[1], b[1]: a[1]}
    sham = [(swap.get(x, x), swap.get(y, y)) for x, y in base]
    return chains, {"base": base, "cut": cut, "sham": sham}


def verify_printed(row):
    q = row["question"]
    if "。名单：" in q:
        p = inspect_question(q)
        edges = p.facts
        x, y = p.anchors
        if q.endswith("小吗？"):
            x, y = y, x
        require(p.gold == row["answer"], "printed roster question oracle disagrees")
    else:
        text = q if q.startswith("【推理】") else "【推理】" + q
        edges, (x, y), _, _ = parse_short(text)
    fwd, back = distance(edges, x, y), distance(edges, y, x)
    require({fwd, back} in ({None}, {None, 2}), "shortcut path, cycle or wrong depth")
    label = "是" if fwd else "否" if back else "无法确定"
    require(label == row["answer"] and row["messages"] == [
        {"role": "user", "content": q}, {"role": "assistant", "content": "答案："+label+"。"}], "wrong labels or messages")
    return (x, y), edges


def make_scene(sid, kind, edit, width, extended, long_form, tagged, rng, pools):
    lanes = 3 if kind == "gain-loss" or rng.randrange(2) else 2
    chains, worlds = geometry(lanes, extended)
    n = lanes * (5 if extended else 3)
    if width == "mixed":
        per_layer = rng.sample([2, 3, 4], 3)
        lengths = per_layer * lanes + ([per_layer[-1], per_layer[0]] * lanes if extended else [])
    else:
        lengths = [int(width)] * n
    names = draw_names(lengths, pools, rng)
    other = names.copy()
    if edit in ("rename-disjoint", "rename-and-shuffle"):
        other = draw_names(lengths, pools, rng, names)
    elif edit == "rename-within":
        for k in sorted(set(lengths)):
            ix = [i for i in range(n) if lengths[i] == k]
            rng.shuffle(ix)
            for j, i in enumerate(ix):
                other[i] = names[ix[(j+1) % len(ix)]]
    if edit != "reverse-facts":
        require(all(a != b and len(a) == len(b) for a, b in zip(names, other)), "ineffective rename")
    # Substring-free rosters keep entity mentions and query offsets unambiguous.
    if any(x in y for ns in (names, other) for x, y in itertools.permutations(ns, 2)):
        return None
    a, b = chains[:2]
    queries = [("forward", (a[0], a[2])), ("reverse", (a[2], a[0]))]
    active = ("base", "cut", "sham")
    if kind == "gain-loss":
        c = chains[2]
        queries = [("loss", (a[0], a[2])), ("gain", (a[0], b[2])), ("stable", (c[2], c[0]))]
        active = ("base", "cut")
    if rng.randrange(2):
        queries = [(key, (v, u)) for key, (u, v) in queries]
    roster = list(range(n)); rng.shuffle(roster)
    order = list(range(len(worlds["base"]))); rng.shuffle(order)
    reorder = order.copy()
    if edit == "reverse-facts":
        reorder.reverse()
    if edit == "rename-and-shuffle":
        while reorder == order:
            rng.shuffle(reorder)
    forms = [i % 2 for i in order]; rng.shuffle(forms)
    small = rng.randrange(2)
    result = []
    for rep, ns, sequence in (("base", names, order), ("augmented", other, reorder)):
        for world in active:
            edges = worlds[world]
            header = ("【推理】" if tagged else "") + (LONG+"、".join(ns[i] for i in roster)+"。" if long_form else INTRO)
            clauses = []
            for i in sequence:
                u, v = edges[i]
                if forms[i]:
                    clauses.append(ns[v]+"比"+ns[u]+"小。")
                else:
                    clauses.append(ns[u]+"比"+ns[v]+"大。")
            body = header + "".join(clauses) + ("由这些比较可知，" if long_form else "")
            for cell, (u, v) in queries:
                yes, no = distance(edges, u, v), distance(edges, v, u)
                answer = "是" if yes else "否" if no else "无法确定"
                x, y = (v, u) if small else (u, v)
                q = body + ns[x]+"比"+ns[y]+("小" if small else "大")+"吗？"
                key = "/".join((sid, rep, world, cell))
                row = {"id": key, "scene": sid, "kind": kind, "representation": rep, "view": rep, "world": world,
                       "direction": cell, "cell": cell, "group": sid+"/"+rep, "edit": edit, "width": width,
                       "tagged": tagged, "long_form": long_form, "extended": extended, "hops": 2, "slot": "label", "style": width,
                       "question": q, "answer": answer, "messages": [{"role": "user", "content": q},
                                                                    {"role": "assistant", "content": "答案："+answer+"。"}]}
                verify_printed(row)
                result.append(row)
    require(len({r["question"] for r in result}) == 12, "duplicate within scene")
    by_world = defaultdict(dict)
    for r in result:
        by_world[r["representation"],r["cell"]][r["world"]] = r
    for item in by_world.values():
        pair = [item[k] for k in ("base", "cut")]
        queries_text = [r["question"].rsplit("。", 1)[-1] for r in pair]
        require(queries_text[0] == queries_text[1], "counterfactual query changed")
        for r in item.values():
            anchors, edges = verify_printed(r)
            ref_anchors, ref_edges = verify_printed(pair[0])
            require(anchors == ref_anchors and all(Counter(x[j] for x in edges) == Counter(x[j] for x in ref_edges)
                    for j in (0, 1)), "node degrees changed")
            for anchor in anchors:
                spans = lambda q: [m.span() for m in re.finditer(anchor, q)]
                require(spans(r["question"]) == spans(pair[0]["question"]), "query occurrence offsets changed")
    check = [(r["cell"], r["world"], r["answer"]) for r in result]
    require(check[:6] == check[6:] and Counter(x[2] for x in check[:6]) == dict.fromkeys(LABELS, 2), "unbalanced cells")
    return result


def produce(split, count, pools, matcher, out, used):
    rng = random.Random(f"paired-structure-k-20261202-v1/{split}")
    features = []
    for values in (KINDS, EDITS, WIDTHS, (False, True), (False, True), (False, True)):
        column = [values[i % len(values)] for i in range(count)]
        rng.shuffle(column)
        features.append(column)
    scenes = []
    protected_rejections = 0
    with (out/(split+".jsonl")).open("xb") as f:
        for i, labels in enumerate(zip(*features)):
            sid = f"k-{split}-{i:04d}"
            for _ in range(100):
                rows = make_scene(sid, *labels, rng, pools)
                if rows is None:
                    continue
                if any(any(matcher.hits(msg["content"])) for r in rows for msg in r["messages"]):
                    protected_rejections += 1
                    continue
                if any(r["question"] in used for r in rows):
                    continue
                break
            else:
                raise ValueError("could not build an isolated scene")
            index = defaultdict(list)
            for off, r in enumerate(rows):
                used.add(r["question"])
                index[r["representation"]].append(i*12+off)
                f.write((json.dumps(r, ensure_ascii=False, separators=(",", ":"))+"\n").encode())
            scenes.append({"scene": sid, "kind": labels[0], "representations": index})
    return scenes, protected_rejections


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    out = a.out.resolve()
    pools, matcher, locks = freeze_names()
    out.mkdir(parents=True, exist_ok=False)
    used = set()
    train, r1 = produce("train", 2048, pools, matcher, out, used)
    opened, r2 = produce("open", 128, pools, matcher, out, used)
    chooser = random.Random("paired-k-fit-20261202-v1")
    selected = {r["scene"] for k in KINDS for r in chooser.sample([x for x in train if x["kind"] == k], 64)}
    with (out/"train.jsonl").open("rb") as src, (out/"fit.jsonl").open("xb") as f:
        for raw in src:
            if json.loads(raw)["scene"] in selected:
                f.write(raw)
    write(out/"scenes.json", train)
    seen = subprocess.run([sys.executable, str(ROOT/"scripts/seal_name_corpus.py"), "--recheck", "train.jsonl", "open.jsonl"],
                          cwd=out, check=True, capture_output=True, text=True, encoding="utf8")
    seal = json.loads(seen.stdout)
    require(seal["matched_reserved_names"] == 0, "reserved name exposure")
    write(out/"reservation-recheck.json", seal)
    files = {s+".jsonl": {"sha256": digest(out/(s+".jsonl")), "rows": n*12, "scenes": n}
             for s, n in (("train",len(train)),("fit",len(selected)),("open",len(opened)))}
    write(out/"manifest.json", {"schema": "twohop-paired-structure-k-v1", "deployment": False, "files": files,
          "scenes_sha256": digest(out/"scenes.json"), "train_sha256": files["train.jsonl"]["sha256"],
          "fit_scene_ids": sorted(selected), "protected_text_regenerations": [r1,r2], "name_source_hashes": locks,
          "safe_pool_counts": {k: len(v) for k,v in pools.items()}, "opaque_screen": digest(out/"reservation-recheck.json"),
          "generator_sha256": digest(Path(__file__)), "open": "new instances on familiar source names; no sealed items"})


if __name__ == "__main__":
    main()
