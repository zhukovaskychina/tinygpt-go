"""Re-read partner retrieval prompts, infer the requested role and compare gold answers."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FACT = re.compile(r"([^比]+)比([^比]+)(大|小)")
QUERIES = (
    (r"谁比(.+)([大小])吗?？", False),
    (r"比(.+)([大小])的是谁？", False),
    (r"(.+)直接比谁([大小])？", True),
    (r"哪个对象直接比(.+)([大小])？", False),
)


def decode(text):
    *sentences, query = text.removeprefix("【抽取】").split("。")
    facts = []
    for sentence in sentences[-4:]:
        left, right, rel = FACT.fullmatch(sentence).groups()
        facts.append((left, right) if rel == "大" else (right, left))
    for pat, invert in QUERIES:
        match = re.fullmatch(pat, query)
        if match:
            anchor, rel = match.groups()
            larger = (rel == "大") != invert
            return facts, anchor, larger
    raise ValueError(f"unsupported question {query}")


def require(cond, row, field):
    if not cond:
        raise ValueError(f"{row['id']}: {field}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.pack / "manifest.json").read_text(encoding="utf-8"))
    train_names = set((ROOT / "data/train-names.txt").read_text(encoding="utf-8").splitlines())
    held_names = set((ROOT / "data/holdout-names.txt").read_text(encoding="utf-8").splitlines())
    vocab = set((ROOT / "data/vocab/unified-v1/vocabulary.txt").read_text(encoding="utf-8-sig"))
    if train_names & held_names:
        raise ValueError("source lists intersect")
    seen_names = set()
    prior_prompts = set()
    for split in ("train", "dev", "holdout"):
        allowed = train_names if split == "train" else seen_names if split == "dev" else held_names
        path = args.pack / f"{split}.jsonl"
        expected = manifest["files"][path.name]
        with path.open("rb") as src:
            if hashlib.file_digest(src, "sha256").hexdigest() != expected["sha256"]:
                raise ValueError(f"{path}: hash mismatch")
        stats, scenes, prompts = Counter(), set(), set()
        with path.open(encoding="utf-8") as src:
            for scene, group in groupby(map(json.loads, src), key=lambda row: row["scene"]):
                rows = list(group)
                require(scene not in scenes and len({r["id"] for r in rows}) == len(rows) == 42,
                        rows[0], "scene or id coverage")
                scenes.add(scene)
                views = defaultdict(dict)
                for r in rows:
                    text, answer = r["question"], r["answer"]
                    require(r["messages"] == [{"role": "user", "content": text},
                                              {"role": "assistant", "content": f"答案：{answer}。"}], r, "messages")
                    require(set(text + r["messages"][1]["content"]) <= vocab, r, "vocabulary")
                    facts, anchor, larger = decode(text)
                    names = {n for edge in facts for n in edge}
                    require(names | {anchor} <= allowed, r, "source/actual exposure")
                    require(split != "holdout" or not (names | {anchor}) & seen_names, r, "cross-split leak")
                    if split == "train":
                        seen_names.update(names | {anchor})
                    alternatives = {edge[0 if larger else 1] for edge in facts if edge[1 if larger else 0] == anchor}
                    want = next(iter(alternatives)) if len(alternatives) == 1 else "无法确定"
                    state = ("unique" if len(alternatives) == 1 else "ambiguous" if alternatives else
                             "missing-direction" if anchor in names else "anchor-absent")
                    require((answer, r["state"], r["anchor"], r["direction"]) ==
                            (want, state, anchor, "larger" if larger else "smaller"), r, "semantics")
                    require(text.startswith("【抽取】") == (r["prompt_style"] == "tagged"), r, "prompt tag")
                    views[(anchor, larger, r["kind"])][r["prompt_style"]] = (text.removeprefix("【抽取】"), answer, facts)
                    prompts.add(hashlib.sha256(text.removeprefix("【抽取】").encode()).digest())
                    stats[state] += 1
                require(len(views) == 21, rows[0], "query/variant count")
                require(all(set(v) == {"plain", "tagged"} and v["plain"] == v["tagged"] for v in views.values()),
                        rows[0], "tag/plain match")
                swap_changes = flip_changes = 0
                for (anchor, larger, variant), versions in views.items():
                    if variant != "base":
                        continue
                    _, original, base = versions["plain"]
                    for kind in ("swap", "flip"):
                        _, alt, changed = views[(anchor, larger, kind)]["plain"]
                        changed_edges = [(x, y) for x, y in zip(base, changed, strict=True) if x != y]
                        if kind == "flip":
                            require(len(changed_edges) == 1 and changed_edges[0][0] == changed_edges[0][1][::-1],
                                    rows[0], "one reversal")
                            flip_changes += original != alt
                        else:
                            require(len(changed_edges) == 2, rows[0], "swapped comparison partners")
                            swap_changes += original != alt
                require(swap_changes >= 4 and flip_changes >= 2, rows[0], "counterfactual sensitivity")
        if stats != expected["states"] or len(scenes) != expected["scenes"] or prompts & prior_prompts:
            raise ValueError(f"{path}: counts/scenes/prompt separation")
        prior_prompts.update(prompts)
        print(json.dumps({"split": split, "rows": sum(stats.values()), "scenes": len(scenes),
                          "states": stats, "distinct_plain_questions": len(prompts),
                          "train_names_observed": len(seen_names), "cross_split_questions": 0}, ensure_ascii=False),
              flush=True)


if __name__ == "__main__":
    main()
