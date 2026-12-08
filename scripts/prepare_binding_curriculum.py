"""Training-only Chinese entity-binding and 1–6-hop comparison curriculum."""
import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from prepare_multihop_pool import PREFIX, ROOT, TRAIN_NAMES, load_names


OUT = ROOT / "data/reasoning-diagnostics/entity-binding-curriculum-v1"
PROFILES = ("repeated", "broad", "same-first", "same-last", "whole-prefix")
DIGITS = "一二三四五六七八九十"


class TrainingNames:
    def __init__(self):
        self.names = [name for name in load_names(TRAIN_NAMES)
                      if not set(name).intersection("小，：、；")]
        # Keep the 1,024-name control independent of a run's scene seed.
        self.frequent = random.Random(20261212).sample(self.names, 1024)
        first, last = defaultdict(list), defaultdict(list)
        name_set = set(self.names)
        self.prefix_pairs = []
        for name in self.names:
            first[name[0]].append(name)
            last[name[-1]].append(name)
            for j in range(2, len(name)):
                if name[:j] in name_set:
                    self.prefix_pairs.append((name[:j], name))
        self.buckets = {p: [v for v in b.values() if len(v) >= 2]
                        for p, b in (("same-first", first), ("same-last", last))}

    def sample(self, rng, n, profile, avoid=()):
        pool = self.frequent if profile == "repeated" else self.names
        avoid = set(avoid)
        picked = []
        if profile in self.buckets or profile == "whole-prefix":
            while not picked:
                pair = (rng.choice(self.prefix_pairs) if profile == "whole-prefix"
                        else rng.sample(rng.choice(self.buckets[profile]), 2))
                if not avoid.intersection(pair):
                    picked.extend(pair)
        unavailable = avoid.union(picked)
        while len(picked) < n:
            name = rng.choice(pool)
            if name not in unavailable:
                unavailable.add(name)
                picked.append(name)
        return picked


def row(scene, group, view, task, profile, question, answer, **meta):
    return {
        "id": f"{group}-{view}", "group": group, "counterfactual_group": group,
        "scene": scene, "split": "train", "kind": view, "task": task,
        "profile": profile, "question": question, "answer": answer, **meta,
        "messages": [{"role": "user", "content": question},
                     {"role": "assistant", "content": f"答案：{answer}。"}],
    }


def fact_text(facts, reverse_text, names, flipped=-1):
    rendered = []
    for i, ((hi, lo), inverse) in enumerate(zip(facts, reverse_text, strict=True)):
        if inverse:
            hi, lo = lo, hi
        word = "小" if inverse ^ (i == flipped) else "大"
        rendered.append(f"{names[hi]}比{names[lo]}{word}。")
    return "".join(rendered)


def binding_scene(idx, rng, pool):
    profile = PROFILES[idx % len(PROFILES)]
    scene = f"bind-{idx:06d}"
    names = pool.sample(rng, 4, profile)
    # The two deliberately similar names share the selected comparison. Each
    # appears as the correct output in two views; lengths/locations cannot pick it.
    if rng.randrange(2):
        names[0], names[1] = names[1], names[0]
    facts = [(0, 1), (2, 3)]
    rng.shuffle(facts)
    signs = [bool(rng.randrange(2)) for _ in facts]
    at = facts.index((0, 1))
    left, right = ((1, 0) if signs[at] else (0, 1))
    evidence = fact_text(facts, signs, names)
    order = list(range(len(names)))
    rng.shuffle(order)
    ordinal = DIGITS[order.index(1)]
    roster = "、".join(names[i] for i in order)
    tasks = [
        ("copy", rng.choice(("请照抄这个名字：", "请原样写出名字：")) + names[0] + "。", names[0]),
        ("ordinal", f"名单：{roster}。请写出第{ordinal}个名字。", names[1]),
        ("left", evidence + f"第{DIGITS[at]}条比较的左边是谁？", names[left]),
        ("right", evidence + f"第{DIGITS[at]}条比较的右边是谁？", names[right]),
        ("larger", evidence + f"第{DIGITS[at]}条比较中，谁更大？", names[0]),
        ("smaller", evidence + f"第{DIGITS[at]}条比较中，谁更小？", names[1]),
    ]
    for view, prompt, answer in tasks:
        yield row(scene, scene, view, "binding", profile, "【抽取】" + prompt, answer)


def relation_scene(idx, hops, rng, pool):
    profile = PROFILES[idx % len(PROFILES)]
    scene = f"h{hops}-{idx:06d}"
    # Compact scenes add one foil edge to the target path. In extended scenes
    # B is a second chain and Z makes an incomparable pair inside A's component.
    a = list(range(hops + 1))
    shape = ("disconnected", "fork", "extended")[idx % 3]
    if hops == 1 and shape == "fork":
        shape = "extended"  # Reversing a lone fork edge makes a total order.
    n_b = {"disconnected": 2, "fork": 0, "extended": hops + 1}[shape]
    b = list(range(len(a), len(a) + n_b))
    z = len(a) + len(b)
    n = z + (shape != "disconnected")
    focus = rng.randrange(hops)
    focus_edge = (a[focus], a[focus + 1])
    orientation = bool(rng.randrange(2))
    branch = (z, a[focus + 1]) if orientation else (a[focus], z)
    fork_peer = a[0] if orientation else a[-1]
    edges = list(zip(a, a[1:])) + list(zip(b, b[1:]))
    if shape != "disconnected":
        edges.append(branch)
    rng.shuffle(edges)
    flip_at = edges.index(focus_edge)
    mixed_phrasing = rng.random() < 0.5
    forms = [mixed_phrasing and bool(rng.randrange(2)) for _ in edges]
    names = pool.sample(rng, n, profile)
    # Put the two confusable entities in roles that affect a query, not only
    # in distractor facts. The remaining entity positions are random.
    close_pairs = [(a[0], a[-1])]
    if b:
        close_pairs.append((a[0], b[0]))
    if shape != "disconnected":
        close_pairs.append((fork_peer, z))
    pair_slots = rng.choice(close_pairs)
    slots = list(pair_slots) + rng.sample([i for i in range(n) if i not in pair_slots], n - 2)
    assign = dict(zip(slots, names))
    use_fork = shape == "fork" or (shape == "extended" and rng.randrange(2))
    unknown = (fork_peer, z) if use_fork else (rng.choice(a), rng.choice(b))
    if rng.randrange(2):
        unknown = unknown[::-1]
    yes, no = (a[0], a[-1]), (a[-1], a[0])
    base = [("yes", yes, "是"), ("no", no, "否"), ("unknown", unknown, "无法确定")]
    previous = rng.choice((yes, no))
    if hops == 1:
        changed = [("yes", no, "是"), ("no", yes, "否"), ("unknown", (a[0], b[0]), "无法确定")]
    else:
        if shape == "extended":
            other = (b[0], b[-1])
        else:
            other = rng.choice([edge for edge in edges if edge != focus_edge])
        changed = [("yes", other, "是"), ("no", other[::-1], "否"),
                   ("unknown", previous, "无法确定")]

    def views(kind, mapping, flip, queries):
        evidence = fact_text(edges, forms, mapping, flip)
        group = scene + "-" + kind
        for label, (left, right), answer in queries:
            question = PREFIX + evidence + f"{mapping[left]}比{mapping[right]}大吗？"
            yield row(scene, group, label, "comparison", profile, question, answer,
                      hops=hops, variant=kind, topology=shape)

    yield from views("base", assign, -1, base)
    yield from views("flip", assign, flip_at, changed)
    if idx % 4 == 0:
        fresh = pool.sample(rng, n, profile, avoid=names)
        yield from views("rename", dict(zip(slots, fresh)), -1, base)
    if idx % 4 == 1 and hops >= 2:
        # A common-evidence triplet with a strictly shorter positive/negative path.
        distance = rng.randint(1, hops - 1)
        start = rng.randint(0, hops - distance)
        short = (a[start], a[start + distance])
        local = [("yes", short, "是"), ("no", short[::-1], "否"), ("unknown", unknown[::-1], "无法确定")]
        yield from views("short", assign, -1, local)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--scenes-per-stage", type=int, default=8000)
    parser.add_argument("--seed", type=int, default=20261213)
    args = parser.parse_args()
    if args.scenes_per_stage <= 0:
        parser.error("scenes per stage must be positive")
    args.out.mkdir(parents=True, exist_ok=False)
    pool = TrainingNames()
    manifest = {"seed": args.seed, "split": "train", "deployment": False,
                "scenes_per_stage": args.scenes_per_stage,
                "source_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                  for path in [TRAIN_NAMES, Path(__file__), Path(__file__).with_name("prepare_multihop_pool.py")]},
                "prefix_pairs_in_train_pool": len(pool.prefix_pairs), "stages": {}}
    for hops in range(7):
        stage = "binding" if hops == 0 else f"hops{hops}"
        path = args.out / f"train-{stage}.jsonl"
        digest = hashlib.sha256()
        counts = Counter()
        rng = random.Random(args.seed + 1009 * hops)
        with path.open("xb") as out:
            for idx in range(args.scenes_per_stage):
                rows = binding_scene(idx, rng, pool) if not hops else relation_scene(idx, hops, rng, pool)
                for sample in rows:
                    raw = (json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                    digest.update(raw)
                    out.write(raw)
                    counts[sample["answer"] if hops else sample["kind"]] += 1
        manifest["stages"][path.name] = {"rows": sum(counts.values()), "sha256": digest.hexdigest(), "counts": counts}
        print(path.name, sum(counts.values()), digest.hexdigest(), flush=True)
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
