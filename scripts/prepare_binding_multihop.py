#!/usr/bin/env python3
"""Build open, counterbalanced name-binding and graph diagnostics; never overwrite a pack."""
import argparse
import hashlib
import json
import random
import re
from collections import Counter, defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "【推理】请根据已知信息回答。"
FIELD = "【抽取】"
SLOTS = ("yes", "no", "unknown", "flip", "copy", "subject", "object")
LABELS = ("是", "否", "无法确定")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class NamePool:
    def __init__(self, path):
        self.names = [n for n in path.read_text(encoding="utf-8").splitlines()
                      if 2 <= len(n) <= 4 and not set("比大吗？。；：\n") & set(n)]
        self.allowed = set(self.names)
        if len(self.allowed) != len(self.names):
            raise ValueError(f"duplicate names in {path}")
        by_initial = defaultdict(list)
        self.prefix_pairs = []
        for n in self.names:
            by_initial[n[0]].append(n)
            self.prefix_pairs.extend((n[:k], n) for k in range(2, len(n)) if n[:k] in self.allowed)
        self.initial_buckets = [v for v in by_initial.values() if len(v) >= 2]

    def pick(self, rng, count, style, forbidden):
        for _ in range(10000):
            if style == "proper-prefix":
                a, b = rng.choice(self.prefix_pairs)
            elif style == "shared-initial":
                a, b = rng.sample(rng.choice(self.initial_buckets), 2)
                if a.startswith(b) or b.startswith(a):
                    continue
            else:
                a, b = rng.sample(self.names, 2)
                if set(a) & set(b):
                    continue
            if not {a, b} & forbidden:
                break
        else:
            raise ValueError(f"no disjoint pair for {style}")
        if rng.randrange(2):
            a, b = b, a
        names = [a, b]
        while len(names) < count:
            n = rng.choice(self.names)
            if n not in names and n not in forbidden:
                names.append(n)
        return names


def make_view(group, view, style, hops, names, order, index, reverse_unknown):
    # Endpoint answers are a minimal pair of names in the collision styles.
    path = [names[0], *names[2:hops + 2]]
    distractor = [names[1], *names[hops + 2:]]
    edges = list(zip(path, path[1:])) + list(zip(distractor, distractor[1:]))
    edges = [edges[k] for k in order]
    start, end, other = path[0], path[-1], distractor[-1]
    unknown = (other, start) if reverse_unknown else (start, other)
    for slot in SLOTS:
        facts = list(edges)
        if slot == "flip":
            at = order.index(index)
            facts[at] = facts[at][::-1]
        evidence = "".join(f"{a}比{b}大。" for a, b in facts)
        if slot in ("yes", "no", "unknown", "flip"):
            lhs, rhs = (end, start) if slot == "no" else unknown if slot == "unknown" else (start, end)
            ans = {"yes": "是", "no": "否", "unknown": "无法确定",
                   "flip": "否" if hops == 1 else "无法确定"}[slot]
            question = PREFIX + evidence + f"{lhs}比{rhs}大吗？"
        elif slot == "copy":
            question = FIELD + f"请抄写这个名字：{start}。"
            ans = start
        elif slot == "subject":
            question = FIELD + evidence + f"哪一个名字直接比{path[1]}大？"
            ans = start
        else:
            question = FIELD + evidence + f"{path[0]}直接比哪一个名字大？"
            ans = path[1]
        yield {"id": f"{group}/{view}/{slot}", "group": group, "view": view, "slot": slot,
               "style": style, "hops": hops, "question": question, "answer": ans,
               "messages": [{"role": "user", "content": question},
                            {"role": "assistant", "content": f"答案：{ans}。"}]}


def parse_row(row):
    """Recover entities from the actual rendered prompt; compute an independent shortest path."""
    q = row["question"]
    if q.startswith(FIELD + "请抄写这个名字："):
        name = q.removeprefix(FIELD + "请抄写这个名字：").removesuffix("。")
        return [], [name], name, None
    body = q.removeprefix(PREFIX).removeprefix(FIELD)
    *facts, query = body.split("。")
    edges = [re.fullmatch(r"([^比]+)比([^比]+)大", s).groups() for s in facts]
    if query.startswith("哪一个名字直接比"):
        n = query.removeprefix("哪一个名字直接比").removesuffix("大？")
        who, = [a for a, b in edges if b == n]
        return edges, [n], who, None
    if query.endswith("直接比哪一个名字大？"):
        n = query.removesuffix("直接比哪一个名字大？")
        who, = [b for a, b in edges if a == n]
        return edges, [n], who, None
    a, b = re.fullmatch(r"([^比]+)比([^比]+)大吗？", query).groups()
    def distance(src, dst):
        queue, used = deque([(src, 0)]), {src}
        while queue:
            cur, d = queue.popleft()
            if cur == dst:
                return d
            for lhs, rhs in edges:
                if lhs == cur and rhs not in used:
                    queue.append((rhs, d+1))
                    used.add(rhs)
        return None
    forward, back = distance(a, b), distance(b, a)
    label = "是" if forward else "否" if back else "无法确定"
    return edges, [a, b], label, forward or back


def audit_scene(rows, pool):
    def check(condition):
        if not condition:
            raise ValueError(f"bad scene at {rows[0]['group']}")
    all_names, canonical = set(), {}
    for view in ("base", "rename"):
        parts = [r for r in rows if r["view"] == view]
        check(len(parts) == len(SLOTS) and {r["slot"] for r in parts} == set(SLOTS))
        parsed, view_names, tokens = {}, set(), []
        for r in parts:
            edges, query, expected, distance = parse_row(r)
            flat = [x for e in edges for x in e] + query
            view_names.update(flat)
            tokens.extend(flat)
            check(expected == r["answer"] and r["messages"][0]["content"] == r["question"]
                  and r["messages"][1]["content"] == f"答案：{expected}。")
            if r["slot"] in ("yes", "no", "unknown", "flip"):
                check(set(query) <= {x for edge in edges for x in edge})
            if r["slot"] in ("yes", "no"):
                check(distance == r["hops"])
            parsed[r["slot"]] = edges, query, expected
        tri = [parsed[k] for k in ("yes", "no", "unknown")]
        check(all(k[0] == tri[0][0] for k in tri) and {k[2] for k in tri} == set(LABELS))
        orig, flipped = parsed["yes"], parsed["flip"]
        changed = [(x,y) for x,y in zip(orig[0], flipped[0]) if x != y]
        check(len(changed) == 1 and changed[0][0] == changed[0][1][::-1]
              and orig[1] == flipped[1] and orig[2] != flipped[2])
        check(view_names <= pool.allowed and not (view_names & all_names))
        all_names.update(view_names)
        numbered = {}
        canonical[view] = [numbered.setdefault(t, len(numbered)) for t in tokens]
    check(canonical["base"] == canonical["rename"])
    return all_names


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=70231201)
    ap.add_argument("--scenes", type=int, default=12, help="independent contexts per depth and name style")
    ap.add_argument("--hops", default="1,2,3,4,5,6,7,8,9")
    ap.add_argument("--train-names", type=Path, default=ROOT/"data/train-names.txt")
    ap.add_argument("--holdout-names", type=Path, default=ROOT/"data/holdout-names.txt")
    args = ap.parse_args()
    depths = [int(i) for i in args.hops.split(",")]
    if args.scenes < 1 or not depths or len(depths) != len(set(depths)) or min(depths) < 1:
        ap.error("invalid depths or scene count")
    rng = random.Random(args.seed)
    files = {"train-pool": args.train_names, "holdout-pool": args.holdout_names}
    pools = {k: NamePool(v) for k, v in files.items()}
    if pools["train-pool"].allowed & pools["holdout-pool"].allowed:
        raise ValueError("pool definitions overlap")
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = {"status": "open-development-diagnostic", "seed":args.seed, "depths":depths,
                "scenes_per_style_depth":args.scenes, "generator_sha256":sha(Path(__file__)),
                "pool_sha256":{k:sha(v) for k,v in files.items()}, "splits":{}}
    used_before = set()
    for split, pool in pools.items():
        path = args.out/f"{split}.jsonl"
        used, counts = set(), Counter()
        with path.open("w", encoding="utf-8", newline="\n") as f:
            for hops in depths:
                for i in range(args.scenes):
                    for style in ("disjoint-characters", "shared-initial", "proper-prefix"):
                        count = (hops+1)*2
                        base = pool.pick(rng, count, style, set())
                        rename = pool.pick(rng, count, style, set(base))
                        order = list(range(2*hops))
                        rng.shuffle(order)
                        edge,rev = rng.randrange(hops), bool(rng.randrange(2))
                        group = f"{split}-{hops:02}-{style}-{i:04}"
                        rows = [r for v, ns in (("base",base),("rename",rename))
                                for r in make_view(group,v,style,hops,ns,order,edge,rev)]
                        used.update(audit_scene(rows, pool))
                        for r in rows:
                            f.write(json.dumps(r,ensure_ascii=False,separators=(",", ":")) + "\n")
                            counts[r["slot"]] += 1
        if used & used_before:
            raise ValueError("actual split entity overlap")
        used_before |= used
        manifest["splits"][split] = {"rows":sum(counts.values()), "scenes":sum(counts.values())//14,
                                     "by_slot":dict(counts), "distinct_actual_names":len(used),
                                     "eligible_prefix_pairs":len(pool.prefix_pairs), "sha256":sha(path)}
    (args.out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(manifest,ensure_ascii=False))


if __name__ == "__main__":
    main()

