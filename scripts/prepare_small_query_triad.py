"""Freeze small, visible-query comparison dialogs with three world outcomes per literal query."""
import argparse
from collections import defaultdict
from itertools import product
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from depth_name_isolation import possible_reserved
from prepare_depth_course import raw
from prepare_depth_directions import names as prior_name_pools
from seal_name_corpus import screen
from verify_role_expansion import DIAG, ROOT, records, require, sha

SEED = "small-query-triad-v1-20261202"
STAGES = ("direct", "turn", "rewire")
WORLDS = ("positive", "negative", "unknown")
WIDTHS = ("2", "3", "4", "mixed")
INTRO = "请根据已知信息回答。"
DEFAULT = DIAG / "small-query-triad-v1"


def protect(training, words):
    subwords = {w[i:j] for w in words for i in range(len(w)) for j in range(i + 2, len(w) + 1)}
    return {w for w in training if w not in subwords and
            not any(w[i:j] in words for i in range(len(w)) for j in range(i + 2, len(w) + 1))}


def sources():
    train, opened, locks = prior_name_pools()
    boundary = DIAG / "name-end-boundary-v1"
    extra = [boundary / "dev-novel.jsonl"]
    extra.extend(DIAG / "one-fact-mixed-length-v1" / (s + ".jsonl") for s in ("dev-known", "dev-novel"))
    guard = {n for p in extra for r in records(p) for n in r["pair"]}
    train = protect(train.names, guard)
    recent = [boundary / "train.jsonl", *sorted((DIAG / "depth-interior-direction-v1").glob("h*-train.jsonl"))]
    require(len(recent) == 8, "missing later registered training data")
    opened = {w for w in opened.names if not set("比大小") & set(w)}
    # Screen the names actually selected for the small panel against these later sources in the audit.
    locks["additional_protected_names"] = {str(p.relative_to(ROOT)): sha(p) for p in extra}
    locks["additional_training_sources"] = {str(p.relative_to(ROOT)): sha(p) for p in recent}
    return train, opened, locks


def indexed(names):
    result = defaultdict(list)
    for n in sorted(names):
        result[len(n)].append(n)
    return result


def pick_names(pool, lengths, rng, skip):
    names = []
    for width in lengths:
        for _ in range(10000):
            w = rng.choice(pool[width])
            if w not in skip and not any(w in v or v in w for v in names):
                names.append(w)
                break
        else:
            raise ValueError("insufficient names for independent views")
    return names


def geometry(stage, blocker, large, reference, second):
    if stage == "direct":
        slots = ((0, 1), (1, 2))
        cut = ((0, 2), (1, 2))
        bits = (0, 0) if blocker == "collider" else (1, 1)
        return (0, 1), "direct-three", [(slots, (0, 0)), (slots, (1, 1)), (cut, bits)]
    if stage == "turn":
        if not large:
            slots = ((0, 1), (1, 2))
            bits = (0, 1) if blocker == "collider" else (1, 0)
            orientations = [(0, 0), (1, 1), bits]
        else:
            slots = ((0, 1), (0, 3), (1, 2), (2, 4), (3, 5), (4, 5))
            bits = (0, 1, 1, 1, 1, 1) if blocker == "collider" else (1, 0, 0, 0, 0, 0)
            orientations = [(0, 1, 0, 0, 0, 0), (1, 0, 1, 1, 0, 0), bits]
        return (0, 2), ("turn-six" if large else "turn-three"), [(slots, bits) for bits in orientations]
    slots = ((0, 1), (1, 2), (3, 4), (4, 5))
    cut = ((0, 1), (4, 2), (3, 4), (1, 5)) if second else ((0, 4), (1, 2), (3, 1), (4, 5))
    return (0, 2), "tail-six", [(slots, (0,) * 4), (slots, (1,) * 4), (cut, (int(reference == "negative"),) * 4)]


def make(stage, idx, split, cohort, pool, rng, used):
    sid = f"triad-{split}-{stage}-{idx:03d}"
    # A 20-scene block has five examples per width, ten per polarity and ten per blocker.
    j = idx % 20
    width = WIDTHS[j % 4]
    block = "fork" if (j // 2 + j // 4) % 2 else "collider"
    reference = "negative" if (j % 2 + j // 4) % 2 else "positive"
    large = (j % 2 + j // 4) % 2
    anchor, layout, worlds = geometry(stage, block, large, reference, j // 2 % 2)
    if stage == "rewire":
        block = "disconnected"
    slots = worlds[0][0]
    n = 1 + max(max(s) for s in slots)
    small = (j // 2 + j % 2) % 2
    lengths = [int(width)] * n if width != "mixed" else rng.sample([2, 3, 4], 3) * 2
    lengths = lengths[:n]
    # Nodes 1/4 can exchange printed slots in the degree-matched tail edit.
    if stage == "rewire":
        lengths[4] = lengths[1]
    base_names = pick_names(pool, lengths, rng, used)
    aug_names = pick_names(pool, lengths, rng, used | set(base_names))
    order = list(range(len(slots)))
    rng.shuffle(order)
    other = order.copy()
    while other == order:
        rng.shuffle(other)
    masks = list(product((0, 1), repeat=len(slots)))
    if layout in ("turn-six", "tail-six"):
        masks = [m for m in masks if len({sum(a ^ b for a,b in zip(m,bit)) for _,bit in worlds}) == 1]
    mask = rng.choice(masks)
    rows = []
    for rep, ns, permutation in (("base", base_names, order), ("augmented", aug_names, other)):
        for w, (physical, bits) in zip(WORLDS, worlds):
            facts = []
            for k in permutation:
                a,b = physical[k]
                if mask[k]:
                    a,b = b,a
                comp = "小" if bits[k] ^ mask[k] else "大"
                facts.append(ns[a] + "比" + ns[b] + comp + "。")
            for reverse, cell in enumerate(("forward", "reverse")):
                a,b = anchor if not (small ^ reverse) else anchor[::-1]
                q = INTRO + "".join(facts) + ns[a] + "比" + ns[b] + ("小" if small else "大") + "吗？"
                gold = "无法确定" if w == "unknown" else ("是" if (w == "positive") != bool(reverse) else "否")
                rows.append(dict(id=f"{sid}/{rep}/{w}/{cell}", scene=sid, group=f"{sid}/{rep}", view=rep,
                    counterfactual_group=f"{sid}/{rep}/{cell}", representation=rep, world=w, cell=cell,
                    stage=stage, layout=layout, blocker=block, reference_world=reference if stage=="rewire" else None,
                    width=width, edit="rename-and-shuffle", cohort=cohort, style=width, slot="label",
                    hops=(1 if stage=="direct" else 2), question=q,answer=gold,
                    messages=[{"role":"user","content":q},{"role":"assistant","content":"答案："+gold+"。"}]))
    plan = dict(scene=sid, stage=stage, layout=layout, names={"base":base_names,"augmented":aug_names},
                order={"base":order,"augmented":other}, cohort=cohort)
    return rows,plan


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")


def build(out):
    require(not out.exists(), "choose a fresh output")
    train, public, locks = sources()
    tr_pool = indexed(train)
    open_pool = indexed(public)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        d = Path(tmp) / "packet"
        d.mkdir()
        manifest = dict(schema="small-query-triad-v1", deployment=False, seed=SEED, source_names=locks,
                        generator_sha256=sha(Path(__file__)), files={})
        plans = []
        index = []
        seen_public = set()
        with (d/"train.jsonl").open("xb") as f, (d/"fit.jsonl").open("xb") as fit, (d/"open.jsonl").open("xb") as opened:
            for stage in STAGES:
                rng = random.Random(f"{SEED}/{stage}/train")
                select = {i + 40*rng.randrange(3) for i in range(40)}
                familiar = set()
                for i in range(120):
                    rows, plan = make(stage,i,"train","train_source",tr_pool,rng,set())
                    plans.append(plan)
                    index.append(dict(scene=plan["scene"],stage=stage,first_row_0based=len(index)*12,rows=12))
                    familiar.update(n for ns in plan["names"].values() for n in ns)
                    block = b"".join(map(raw, rows))
                    f.write(block)
                    if i in select:
                        fit.write(block)
                pool = indexed(familiar)
                rng = random.Random(f"{SEED}/{stage}/open")
                for i in range(40):
                    novel = i>=20
                    rows,plan = make(stage,i,"open","public_novel" if novel else "familiar",
                                     open_pool if novel else pool,rng,seen_public if novel else set())
                    plans.append(plan)
                    if novel:
                        seen_public.update(n for ns in plan["names"].values() for n in ns)
                    opened.write(b"".join(map(raw,rows)))
        recent = [ROOT/p for p in locks["additional_training_sources"]] + [d/"train.jsonl"]
        require(not screen(seen_public,recent),"an opened novel name was present in a later registered training source")
        save(d/"train-index.json",index)
        save(d/"scenes.json",plans)
        save(d/"opened-novel-names.json", sorted(seen_public))
        for p in sorted(d.iterdir()):
            e = {"sha256":sha(p)}
            if p.suffix == ".jsonl":
                e["scenes"] = 360 if p.stem=="train" else 120
                e["rows"] = 12*e["scenes"]
            manifest["files"][p.name] = e
        save(d/"manifest.json",manifest)
        d.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    build(parser.parse_args().out)
