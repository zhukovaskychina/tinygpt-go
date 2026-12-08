"""Freeze, audit, and sample complete counterfactual scenes from the original training file."""
import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict, deque
from fractions import Fraction
from pathlib import Path

from audit_entity_bridge import degree, inspect_question


VIEWS = ("base", "counter", "sham")
FACETS = ("probe_forward", "probe_reverse")
LABELS = ("是", "否", "无法确定")
TRAIN_SHA = "f69d86e65a023425458c9c3c27f63dc2acad5d6b9515e17ce8c22fa2db3dfbc6"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def load(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def distance(edges, start, end):
    queue = deque([(start, 0)])
    visited = {start}
    while queue:
        node, steps = queue.popleft()
        if node == end:
            return steps
        for origin, dest in edges:
            if origin == node and dest not in visited:
                visited.add(dest)
                queue.append((dest, steps + 1))
    return None


def verify_six(rows):
    require([(r["view"], r["facet"]) for r in rows] == [(v, f) for v in VIEWS for f in FACETS],
            "six coordinates are incomplete")
    require(len({r["scene"] for r in rows}) == 1, "multiple scenes")
    require(Counter(r["answer"] for r in rows) == dict.fromkeys(LABELS, 2), "wrong class balance")
    parsed = [inspect_question(r["question"]) for r in rows]
    for row, p in zip(rows, parsed, strict=True):
        require(p.family == "probe" and p.gold == row["answer"] and
                row["messages"] == [{"role": "user", "content": row["question"]},
                                    {"role": "assistant", "content": f"答案：{p.gold}。"}], "closure or messages disagree")
        require(set(p.anchors) <= {n for e in p.facts for n in e}, "missing query endpoint in evidence")
    require(all(p.roster == parsed[0].roster for p in parsed), "different names")
    require(all(len({p.query for p in parsed[k::2]}) == 1 for k in (0, 1)), "queries changed across graphs")
    require(len({frozenset(p.facts) for p in parsed}) == 3, "need three different graphs")
    base_degrees = degree(parsed[0].roster, parsed[0].facts)
    for i in (0, 2, 4):
        a, b = parsed[i:i+2]
        require(a.surface == b.surface and a.anchors == b.anchors[::-1] and a.query[-3:] == b.query[-3:],
                "directions do not reverse using identical evidence and comparison word")
        require(degree(a.roster, a.facts) == base_degrees, "rewiring changed node degrees")
        start, end = a.anchors
        lengths = {distance(a.facts, start, end), distance(a.facts, end, start)}
        require(lengths == ({None} if i == 2 else {None, 2}), "probe requires wrong path length")
    require(parsed[0].gold == parsed[4].gold != parsed[1].gold == parsed[5].gold and
            parsed[2].gold == parsed[3].gold == LABELS[2], "counterfactual answers drifted")


class WholeSceneSampler:
    """Source indexes for the ordinary per-row LM. Shuffle scenes without replacement per pass."""

    def __init__(self, pack, source, seed, scope="all", form="all"):
        manifest = load(pack / "manifest.json")
        require(digest(source) == manifest["train_sha256"] == TRAIN_SHA, "unexpected training source")
        require(digest(pack / "scenes.json") == manifest["scenes_sha256"], "index digest mismatch")
        require(scope in ("all", "outside_fit", "tiny_fit") and form in ("all", "natural", "tagged"), "bad selection")
        self.source = Path(source).resolve()
        self.scenes = [
            item for item in load(pack / "scenes.json")
            if (scope != "outside_fit" or not item["fixed_fit"])
            and (scope != "tiny_fit" or item["tiny_fit"])
            and (form == "all" or item["tagged"] == (form == "tagged"))
        ]
        require(bool(self.scenes), "empty scene selection")
        self.rng = random.Random(seed)
        self.bag = []

    def draw(self, rows=12):
        require(rows in (6, 12) and rows//6 <= len(self.scenes), "expected one or two complete different scenes")
        picked = []
        while len(picked) < rows//6:
            if not self.bag:
                self.bag = list(range(len(self.scenes)))
                self.rng.shuffle(self.bag)
                if picked and self.bag[-1] == picked[0]:
                    self.bag[0], self.bag[-1] = self.bag[-1], self.bag[0]
            picked.append(self.bag.pop())
        return [self.scenes[index] for index in picked]

    def replace_broken_picks(self, picks, broken_corpus):
        """Call after the ordinary ordered sampler and before microbatching; preserve all other picks."""
        require(Path(broken_corpus.path).resolve() == self.source, "wrong corpus object")
        positions = [i for i, (src, _) in enumerate(picks) if src is broken_corpus]
        scenes = self.draw(len(positions))
        rows = [i for scene in scenes for i in scene["rows"]]
        result = list(picks)
        for position, i in zip(positions, rows, strict=True):
            result[position] = (broken_corpus, i)
        return result, [scene["scene"] for scene in scenes]


def ce_weights(rows, tools, model, persona, trainer):
    import torch
    from types import SimpleNamespace
    import importlib.util
    import array

    sys.path.insert(0, str(tools.resolve()))
    import torch_gpt as tg
    import torch_train as tt
    require(Path(tg.__file__).resolve() == (tools/"torch_gpt.py").resolve() and
            Path(tt.__file__).resolve() == (tools/"torch_train.py").resolve(), "wrong tokenizer module")
    with model.open("rb") as f:
        header = f.read(262144).decode("utf8", errors="ignore")
    start = re.search(r'"vocabulary"\s*:\s*', header).end()
    vocab, _ = json.JSONDecoder().raw_decode(header[start:])
    enc = tg.Encoder(vocab)
    prefix = tt.PREFIX.format(**load(persona))
    sizes = defaultdict(set)
    examples = []
    for r in rows:
        ids, mask = tt.encode_row(r, enc, prefix)
        true_positions = [i for i in range(1, len(ids)) if mask[i]]
        targets = [ids[i] for i in true_positions]
        label = r["answer"]
        require(targets == enc.encode(r["messages"][1]["content"] + "\n") + [tg.EOS], "shifted supervision mask")
        label_offset = len(enc.encode("答案："))
        require(targets[label_offset] == enc.encode(label)[0], "wrong first-answer token")
        sizes[label].add(len(targets))
        if len(examples) < 6:
            examples.append((ids, mask, true_positions[label_offset], label))
    require(all(len(sizes[v]) == 1 for v in LABELS), "unexpected variable supervision length")
    # Evaluate the frozen loss_sum's derivative on actual tokenized rows with deterministic uniform logits.
    # No model weights or optimizer are used by this calculation.
    spec = importlib.util.spec_from_file_location("frozen_degree_trainer", trainer)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    offsets = [0]
    corpus = SimpleNamespace(ids=array.array("I"), mask=bytearray(), offsets=offsets)
    for ids, mask, _, _ in examples:
        corpus.ids.extend(ids)
        corpus.mask.extend(mask)
        offsets.append(len(corpus.ids))
    corpus.length = lambda i: offsets[i+1] - offsets[i]
    span = max(map(corpus.length, range(6))) - 1
    z = torch.zeros((6, span, enc.size()), requires_grad=True)
    loss = module.loss_sum(torch, lambda _: z, [(corpus, i) for i in range(6)], "cpu", tg.EOS)
    grad, = torch.autograd.grad(loss, z)
    by_label = {}
    per_class = {k: Fraction(1, next(iter(sizes[k]))) for k in LABELS}
    for i, (ids, _, answer_position, label) in enumerate(examples):
        observed = float(-grad[i, answer_position-1, ids[answer_position]] / (1-1/enc.size()))
        require(abs(observed - float(per_class[label])) < 1e-6, "numeric coefficient differs from mask")
        by_label[label] = observed
    return {
        "mask_rows_checked": len(rows), "assistant_target_lengths": {k: next(iter(v)) for k,v in sizes.items()},
        "first_decision_coefficient_each_row": {k: str(w) for k,w in per_class.items()},
        "numeric_loss_sum_derivative": by_label,
        "within_six_row_average_contribution_by_label": {k: str(w/3) for k,w in per_class.items()},
        "relative_share_among_decision_positions": {k: str(w/sum(per_class.values())) for k,w in per_class.items()},
        "per_120_rows_with_two_whole_scenes": {k: str(w*4/120) for k,w in per_class.items()},
        "loss_code_sha256": digest(trainer), "model_vocabulary_source_sha256": digest(model),
        "persona_sha256": digest(persona), "tools_sha256": {p: digest(tools/p) for p in ("torch_train.py","torch_gpt.py")},
    }


def read_controls(path):
    with path.open("rb") as f:
        records = [(json.loads(raw), raw) for raw in f]
    ids = {row["id"]: raw for row, raw in records}
    require(len(ids) == len(records), "duplicate assessment ID")
    return ids, {r["scene"] for r, _ in records}, {r["question"] for r, _ in records}


def freeze(args):
    source = args.bridge / "train-broken.jsonl"
    fit_path = args.bridge / "degree-control-fit.jsonl"
    dev_path = args.bridge / "degree-control-dev.jsonl"
    original = load(args.bridge / "manifest.json")
    require(digest(source) == TRAIN_SHA, "wrong original source")
    for path in (source, fit_path, dev_path):
        require(digest(path) == original["files"][path.name]["sha256"], "original digest differs")
    fit, fit_scenes, _ = read_controls(fit_path)
    dev, dev_scenes, dev_questions = read_controls(dev_path)
    selected = defaultdict(dict)
    all_scenes = set()
    with source.open("rb") as f:
        for idx, raw in enumerate(f):
            row = json.loads(raw)
            require(row["split"] == "train" and row["stage"] == "broken", "unexpected split/task")
            all_scenes.add(row["scene"])
            key = row["view"], row["facet"]
            if key[0] in VIEWS and key[1] in FACETS:
                require(key not in selected[row["scene"]], "duplicate coordinate")
                if row["scene"] in fit_scenes:
                    require(fit[row["id"]] == raw, "frozen fit differs from original training row")
                require(row["id"] not in dev and row["question"] not in dev_questions, "open dev overlap")
                selected[row["scene"]][key] = idx, row, raw
    require(set(selected) == all_scenes and not all_scenes & dev_scenes and len(fit) == 6*len(fit_scenes)
            and fit_scenes <= all_scenes, "incorrect control membership")
    coords = [(v, f) for v in VIEWS for f in FACETS]
    tiny_strata = defaultdict(list)
    scenes, all_rows = [], []
    for scene, items in sorted(selected.items()):
        require(set(items) == set(coords), "missing required probes")
        entries = [items[c] for c in coords]
        rows = [r for _, r, _ in entries]
        verify_six(rows)
        first = rows[0]
        flags = [(r["tagged"], r["rewire_class"], r["name_style"]) for r in rows]
        require(len(set(flags)) == 1 and first["tagged"] == first["question"].startswith("【推理】"),
                "scene stratum or visible tag drift")
        train_fit = scene in fit_scenes
        scenes.append({"scene": scene, "rows": [i for i, _, _ in entries], "fixed_fit": train_fit, "tiny_fit": False,
                       "tagged": first["tagged"], "endpoints": first["rewire_class"], "name_style": first["name_style"]})
        if train_fit:
            tiny_strata[flags[0]].append(scene)
        all_rows.extend(rows)
    # Freeze two original training scenes per question-tag, endpoint-degree, and name-style cell.
    require(len(tiny_strata) == 8 and min(map(len,tiny_strata.values())) >= 2, "too few tiny controls per stratum")
    tiny = set()
    for bucket in tiny_strata.values():
        ordered = sorted(bucket, key=lambda s: hashlib.sha256(("degree-six-fit-20261202/"+s).encode()).digest())
        tiny.update(ordered[:2])
    for s in scenes:
        s["tiny_fit"] = s["scene"] in tiny
    info = ce_weights(all_rows, args.tools, args.model, args.persona, args.trainer)
    args.out.mkdir(parents=True, exist_ok=False)
    write(args.out / "scenes.json", scenes)
    mini = args.out / "tiny-fit"
    mini.mkdir()
    mini_path = mini / "degree-control-fit.jsonl"
    with mini_path.open("xb") as f:
        for scene in sorted(tiny):
            for coord in coords:
                f.write(selected[scene][coord][2])
    write(mini / "manifest.json", {"schema": "degree-six-training-control", "controls_per_stage": len(tiny),
                                   "files": {mini_path.name: {"sha256": digest(mini_path)}}})
    manifest = {
        "schema": "bridge-six-scene-training-index-v1", "deployment": False,
        "train_sha256": digest(source), "original_manifest_sha256": digest(args.bridge/"manifest.json"),
        "scenes_sha256": digest(args.out/"scenes.json"), "train_scenes": len(scenes), "train_six_rows": len(all_rows),
        "source_file_rows": original["files"][source.name]["rows"], "fixed_fit_train_scenes": len(fit_scenes),
        "train_outside_fixed_fit": len(all_scenes-fit_scenes), "open_dev_scenes": len(dev_scenes),
        "open_dev_scene_intersection": 0, "open_dev_prompt_intersection": 0,
        "fixed_fit_source_sha256": digest(fit_path), "open_dev_source_sha256": digest(dev_path),
        "tiny_fit_scenes": len(tiny), "tiny_fit_sha256": digest(mini_path),
        "class_counts": dict(Counter(r["answer"] for r in all_rows)),
        "strata": {k: dict(Counter(str(s[k]) for s in scenes)) for k in ("tagged","endpoints","name_style")},
        "row_order": [list(c) for c in coords], "first_answer_token_weights": info,
        "parser_sha256": digest(Path(inspect_question.__code__.co_filename)), "sampler_sha256": digest(Path(__file__)),
    }
    write(args.out / "manifest.json", manifest)
    print("training scenes",len(scenes),"rows",len(all_rows),"tiny training scenes",len(tiny))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    build = sub.add_parser("freeze")
    for name in ("bridge", "tools", "model", "persona", "trainer", "out"):
        build.add_argument("--"+name, required=True, type=Path)
    draw = sub.add_parser("draw")
    for name in ("pack", "source", "out"):
        draw.add_argument("--"+name, required=True, type=Path)
    draw.add_argument("--seed", type=int, default=42)
    draw.add_argument("--scope", choices=("all","outside_fit","tiny_fit"), default="all")
    draw.add_argument("--form", choices=("all","natural","tagged"), default="all")
    draw.add_argument("--rows", choices=(6,12), type=int, default=12)
    draw.add_argument("--steps", type=int, required=True)
    args = p.parse_args()
    if args.action == "freeze":
        if args.out.exists():
            raise FileExistsError(args.out)
        freeze(args)
        return
    require(args.steps > 0, "need at least one draw")
    sampler = WholeSceneSampler(args.pack, args.source, args.seed, args.scope, args.form)
    with args.out.open("x", encoding="utf8", newline="\n") as f:
        for step in range(1, args.steps+1):
            scenes = sampler.draw(args.rows)
            output = {"step": step, "scenes": [s["scene"] for s in scenes], "rows": [i for s in scenes for i in s["rows"]]}
            f.write(json.dumps(output, separators=(",", ":"))+"\n")


if __name__ == "__main__":
    main()
