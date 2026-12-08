"""Match six counterfactual questions on each original H scene after controlled surface edits."""
import argparse
from collections import Counter, defaultdict
from itertools import groupby
import json
from pathlib import Path

from audit_entity_bridge import PREFIX, inspect_question
from bridge_degree_six import digest, require, verify_six, write


CONDITIONS = ("original", "roster-only", "facts-and-query", "rename-everywhere", "reverse-facts")


def transform(rows, condition):
    verify_six(rows)
    scene = rows[0]["scene"]
    names = inspect_question(rows[0]["question"]).roster
    require(len({len(n) for n in names}) == 1, "this fixed-size contrast needs equal-length names per scene")
    # A single cycle with offset one gives a bijection and changes every entity.
    rename = dict(zip(names, (*names[1:], names[0]), strict=True))
    ids = {n: rename[n] if condition in ("facts-and-query", "rename-everywhere") else n for n in names}
    roster = [rename[n] if condition in ("roster-only", "rename-everywhere") else n for n in names]
    out = []
    for r in rows:
        raw = r["question"]
        p = inspect_question(raw)
        header = PREFIX.match(raw)
        surface = list(p.surface)
        if condition == "reverse-facts":
            surface.reverse()
        text = raw[:header.start(1)] + "、".join(roster) + "。"
        text += "".join(f"{ids[x]}比{ids[y]}{word}。" for x, y, word in surface)
        left, right = p.anchors
        text += f"由这些比较可知，{ids[left]}比{ids[right]}{p.query[-3]}吗？"
        parsed = inspect_question(text)
        require(len(text) == len(raw) and parsed.gold == r["answer"], "changed length or graph answer")
        require((text == raw) == (condition == "original"), "ineffective surface edit or reconstruction error")
        if condition != "reverse-facts":
            require(parsed.spans == p.spans, "changed character offsets")
        label = f"{scene}/{condition}"
        out.append({**r, "id": f"{label}/{r['view']}/{r['facet']}", "scene": label,
                    "group": f"{label}/{r['view']}", "counterfactual_group": f"{label}/{r['facet']}",
                    "question": text, "evidence_name_spans": parsed.spans, "gold_name_spans": [],
                    "messages": [{"role": "user", "content": text}, r["messages"][1]]})
    verify_six(out)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tiny", type=Path, required=True)
    p.add_argument("--bridge", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    src = a.tiny / "degree-control-fit.jsonl"
    meta = json.loads((a.tiny / "manifest.json").read_bytes())
    require(digest(src) == meta["files"][src.name]["sha256"], "changed original H fit split")
    groups = [list(batch) for _, batch in groupby(map(json.loads, src.read_bytes().splitlines()), lambda r: r["scene"])]
    require(len(groups) == 16 and len({g[0]["scene"] for g in groups}) == 16, "wrong focus set")
    packet = [r for scene in groups for c in CONDITIONS for r in transform(scene, c)]
    require(len({r["question"] for r in packet}) == len(packet) == 480, "surface duplicate")
    overlaps = Counter()
    questions = {r["question"]: r["scene"].split("/")[1] for r in packet}
    hashes = {}
    for stage in ("one", "two", "distractor", "broken"):
        source = a.bridge / f"train-{stage}.jsonl"
        hashes[source.name] = digest(source)
        with source.open("rb") as f:
            for r in map(json.loads, f):
                if r["question"] in questions:
                    overlaps[questions[r["question"]]] += 1
    require(overlaps == {"original": 96}, "edited prompts occur in bridge training or source occurs multiple times")
    a.out.mkdir(parents=True, exist_ok=False)
    dest = a.out / "degree-control-dev.jsonl"
    with dest.open("x", encoding="utf8", newline="\n") as f:
        for r in packet:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
    write(a.out / "manifest.json", {"controls_per_stage": 16 * len(CONDITIONS),
          "scenes": [g[0]["scene"] for g in groups], "conditions": CONDITIONS,
          "files": {dest.name: {"sha256": digest(dest)}}, "original_sha256": digest(src), "training_sha256": hashes,
          "exact_matches_in_four_bridge_training_files": overlaps, "script_sha256": digest(Path(__file__)),
          "note": "16 training-source graphs repeated in five conditions; preserve dependence in all comparisons"})


if __name__ == "__main__":
    main()
