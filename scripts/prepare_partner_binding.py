"""Create direct-partner retrieval scenes for training, familiar-name dev and held names."""
import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from prepare_multihop_pool import ROOT, TRAIN_NAMES, HOLDOUT_NAMES, load_names


OUT = ROOT / "data/reasoning-diagnostics/name-partner-binding-v1"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
PROFILES = ("broad", "same-first", "same-last", "whole-prefix")
POLICIES = (
    "只看直接比较。没有唯一答案就答无法确定。",
    "请按原文的直接关系回答。找不到或有多个答案时答无法确定。",
    "根据直接写出的事实回答，若没有唯一的名字，就答无法确定。",
)


class Partners:
    def __init__(self, names):
        self.names = names
        first, last = defaultdict(list), defaultdict(list)
        self.prefix = []
        allowed = set(names)
        for n in names:
            first[n[0]].append(n)
            last[n[-1]].append(n)
            for j in range(2, len(n)):
                if n[:j] in allowed:
                    self.prefix.append((n[:j], n))
        self.shared = {p: [lst for lst in d.values() if len(lst) >= 2]
                       for p, d in (("same-first", first), ("same-last", last))}

    def sample(self, rng, profile):
        if profile == "broad":
            pair = rng.sample(self.names, 2)
        elif profile == "whole-prefix":
            pair = list(rng.choice(self.prefix))
        else:
            pair = rng.sample(rng.choice(self.shared[profile]), 2)
        rng.shuffle(pair)
        names = list(pair)
        while len(names) < 8:
            candidate = rng.choice(self.names)
            if candidate not in names:
                names.append(candidate)
        return names


def ask(anchor, larger, style):
    op = "大" if larger else "小"
    inverse = "小" if larger else "大"
    return (
        f"谁比{anchor}{op}？",
        f"比{anchor}{op}的是谁？",
        f"{anchor}直接比谁{inverse}？",
        f"哪个对象直接比{anchor}{op}？",
    )[style]


def emit_scene(idx, split, rng, pool, vocab, exposed=None):
    profile = PROFILES[idx % len(PROFILES)]
    sampled = pool.sample(rng, profile)
    if exposed is not None:
        # Seven names are written as facts and the eighth as the absent query anchor.
        exposed.update(sampled)
    # The two confusable names either occupy the same query role, are candidate
    # answers to two competing facts, or differ in whether they occur in facts.
    slots = rng.choice(((0, 2), (1, 3), (0, 7)))
    order = list(slots) + rng.sample([i for i in range(8) if i not in slots], 6)
    names = dict(zip(order, sampled))
    ids = list(range(4))
    rng.shuffle(ids)
    surface = [rng.choice((False, True)) for _ in ids]
    fork_out = rng.choice((False, True))
    third = [(4, 5), (4, 6)] if fork_out else [(5, 4), (6, 4)]
    # query bit: True = retrieve an explicitly larger neighbour of the anchor
    queries = [(0, False), (1, True), (2, False), (3, True), (5, not fork_out),
               (4, not fork_out), (7, rng.choice((False, True)))]
    policy = rng.choice(POLICIES)
    styles = [rng.randrange(4) for _ in queries]
    scene = f"{split}-lookup-{idx:06d}"
    for variant in ("base", "swap", "flip"):
        pairs = {"base": [(0, 1), (2, 3)], "swap": [(0, 3), (2, 1)],
                 "flip": [(1, 0), (2, 3)]}[variant] + third
        facts = []
        for i in ids:
            hi, lo = pairs[i]
            facts.append(f"{names[lo]}比{names[hi]}小。" if surface[i] else f"{names[hi]}比{names[lo]}大。")
        evidence = "".join(facts)
        for qi, (anchor, larger) in enumerate(queries):
            choices = [names[hi] for hi, lo in pairs if lo == anchor] if larger else [
                names[lo] for hi, lo in pairs if hi == anchor]
            answer = choices[0] if len(choices) == 1 else "无法确定"
            state = ("unique" if len(choices) == 1 else "ambiguous" if choices else
                     "anchor-absent" if anchor == 7 else "missing-direction")
            body = policy + evidence + ask(names[anchor], larger, styles[qi])
            for tag in ("plain", "tagged"):
                prompt = ("【抽取】" if tag == "tagged" else "") + body
                target = f"答案：{answer}。"
                missing = (set(prompt) | set(target)) - vocab
                if missing:
                    raise ValueError(f"out of vocabulary: {sorted(missing)}")
                group = f"{scene}-q{qi}-{tag}"
                yield {
                    "id": f"{group}-{variant}", "split": split, "scene": scene,
                    "group": group, "counterfactual_group": group, "kind": variant,
                    "profile": profile, "prompt_style": tag, "task": "direct-partner",
                    "anchor": names[anchor], "direction": "larger" if larger else "smaller",
                    "state": state, "question": prompt, "answer": answer,
                    "messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": target}],
                }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--train-scenes", type=int, default=8000)
    parser.add_argument("--eval-scenes", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261214)
    args = parser.parse_args()
    if min(args.train_scenes, args.eval_scenes) < 1:
        parser.error("scene counts must be positive")
    vocab = set(VOCAB.read_text(encoding="utf-8-sig"))
    def names(path):
        return [n for n in load_names(path) if set(n) <= vocab and not set(n) & set("小，：、；")]
    train, held = names(TRAIN_NAMES), names(HOLDOUT_NAMES)
    if set(train) & set(held):
        raise ValueError("source lists intersect")
    args.out.mkdir(parents=True, exist_ok=False)
    seen = set()
    files = {}
    inputs = (TRAIN_NAMES, HOLDOUT_NAMES, VOCAB, Path(__file__), Path(__file__).with_name("prepare_multihop_pool.py"))
    manifest = {"seed": args.seed, "task": "direct-partner", "deployment": False,
                "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
                "files": files}
    for i, split in enumerate(("train", "dev", "holdout")):
        source = train if split == "train" else held if split == "holdout" else [n for n in train if n in seen]
        pool = Partners(source)
        rng = random.Random(args.seed + 101 * i)
        scenes = args.train_scenes if split == "train" else args.eval_scenes
        path = args.out / f"{split}.jsonl"
        digest, counts = hashlib.sha256(), Counter()
        with path.open("xb") as fh:
            for idx in range(scenes):
                for r in emit_scene(idx, split, rng, pool, vocab, seen if split == "train" else None):
                    raw = (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                    fh.write(raw)
                    digest.update(raw)
                    counts[r["state"]] += 1
        files[path.name] = {"sha256": digest.hexdigest(), "rows": sum(counts.values()), "scenes": scenes,
                            "pool_size": len(source), "whole_prefix_pairs": len(pool.prefix), "states": counts}
        print(path.name, files[path.name], flush=True)
    manifest["exposed_train_names"] = len(seen)
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
