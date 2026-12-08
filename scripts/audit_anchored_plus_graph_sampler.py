"""Reconstruct S's recorded optimizer stream and the prospective S120 + K24 continuation."""
import argparse
from array import array
from collections import Counter
import hashlib
import json
import lzma
from pathlib import Path
import random
import struct
import sys


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
DATA = ROOT / "data/reasoning-diagnostics"
HISTORY = OUT / "reasoning-expansion/clean-goal-20261201/anchored-role-S-audit-20261202"
G = OUT / "single-fact-role-gate-20261202-v2"
S = OUT / "anchored-role-repair-S-engine-20261202-v2"
K = OUT / "twohop-paired-K-with-S-engine-20261202-v1/engine"
GRAPH = OUT / "twohop-paired-structure-k-v2/extracted"
CHAT = OUT / "chat-seven-plus-one-replay-20261202-v1"
TOOL = OUT / "twohop-tool-six-repair-20261202-v1"
DEST = OUT / "anchored-S-plus-K-144-sampler-20261202-v1/sampler-audit.json"
NODES = (256, 1000, 1024, 3000, 6000)
ROUTES = {None: 0, "parent": 1, "chat": 2, "tools": 3}
OLD_ORDER = ("expanded", "mixed", "role", "binding", "one", "partner", "hops2", "echo", "replay", "supplement")
PACK = struct.Struct("<BI")


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


class Index:
    def __init__(self, path, capabilities):
        self.masks = array("I")
        self.groups = []
        self.row_group = array("i")
        self.singletons = []
        self.by_cap = {c: [] for c in capabilities}
        mapping = {}
        with path.open("rb") as file:
            for i, row in enumerate(map(json.loads, file)):
                self.masks.append(1 + sum(1 + len(m["content"]) for m in row["messages"] if m["role"] == "assistant"))
                if row.get("capability") in self.by_cap:
                    self.by_cap[row["capability"]].append(i)
                group = row.get("counterfactual_group") or row.get("group")
                if group is None:
                    self.row_group.append(-1)
                    self.singletons.append(i)
                else:
                    if group not in mapping:
                        mapping[group] = len(self.groups)
                        self.groups.append([])
                    k = mapping[group]
                    self.row_group.append(k)
                    self.groups[k].append(i)
        self.singletons.extend(g[0] for g in self.groups if len(g) == 1)

    def pair(self, rng):
        first = rng.randrange(len(self.masks))
        key = self.row_group[first]
        members = self.groups[key] if key >= 0 else []
        if len(members) < 2:
            second = rng.choice(self.singletons)
        else:
            second = rng.choice(members)
            while second == first:
                second = rng.choice(members)
        return [first, second]


def inputs():
    paths = {"expanded": OUT / "single-fact-role-expansion-verified-20261202-v1/extracted/train.jsonl",
             "mixed": OUT / "one-fact-mixed-length-audit-20261202-v1/extracted/train.jsonl",
             "role": OUT / "one-fact-name-roles-plain-20261202-v2/cpu-packet/train.jsonl",
             "binding": DATA / "entity-binding-curriculum-v1/train-binding.jsonl",
             "one": DATA / "entity-bridge-course-v2/train-one.jsonl", "partner": DATA / "name-partner-binding-v1/train.jsonl",
             "hops2": DATA / "entity-binding-curriculum-v1/train-hops2.jsonl", "echo": DATA / "char-identity-course-v1/train-echo.jsonl",
             "replay": ROOT / "data/multihop-six-replay/v2-public-info-proof/replay.jsonl",
             "supplement": ROOT / "data/multihop-six-replay/tool-supplement-v1/supplement.jsonl"}
    return paths


def simulate():
    sys.path[:0] = [str(S), str(G), str(TOOL), str(K)]
    import train_anchored_role_repair as original
    import train_k_paired_structures as paired
    import chat_arithmetic_replay_plan as chat_module
    import g_role_trainer as native
    import twohop_tool_slot_plan as tools
    training = read(HISTORY / "terminal/train/run.json")
    paths = inputs()
    require(tuple(paths) == tuple(training["source_order"]) == OLD_ORDER, "S source ordering differs")
    require(training["status"] == "finished" and training["steps_done"] == 1024 and not training["gate_failures"]
            and training["checkpoint_sha256"] == "8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b",
            "expected qualified ordinary S1024")
    hashes = {k: sha(p) for k, p in paths.items()}
    require(hashes == training["source_rows_sha256"], "S original source bytes differ")
    require(sha(Path(original.__file__)) == training["trainer_sha256"] and sha(Path(native.__file__)) == training["ordinary_trainer_sha256"]
            and sha(Path(tools.__file__)) == training["tool_sampler_sha256"] and sha(Path(paired.__file__)) ==
            "f699f21ebbf10d5f8cf13eea62a10548f1e3ad0c46fcb0b05561ebd1fdc63027", "sampler implementation changed")
    require(sha(GRAPH / "files.json") == "cb7b5213a79cea57e788b1f879b28653e156759f90407a987295682937df1a20", "K graph release differs")
    graph_lock = read(GRAPH / "files.json")["files"]
    for name in ("scenes.json", "train.jsonl"):
        require(sha(GRAPH / name) == graph_lock[name], "changed graph: " + name)
    index = {k: Index(p, native.CAPS) for k, p in paths.items()}
    require({k: len(obj.masks) for k, obj in index.items()} == training["source_rows"], "S row count mismatch")
    matched = DATA / "matched-binding-names-open-v1/cases.jsonl"
    require(sha(matched) == training["binding_exclusion_cases_sha256"], "opened binding cases changed")
    eligible, banned = original.filtered_binding(paths["binding"], matched)
    banned_bytes = b"".join(struct.pack("<I", i) for i in banned)
    require(hashlib.sha256(banned_bytes).hexdigest() == training["binding_excluded_indices_sha256"] and
            banned_bytes == lzma.decompress((HISTORY / "terminal/excluded-binding.bin.xz").read_bytes()) and
            len(eligible) == training["binding_eligible_groups"], "S full-group binding exclusion differs")
    chat = chat_module.ChatReplayPlan(CHAT, paths["replay"], 42, index["replay"].by_cap["chat"])
    tool = tools.ToolSampler(paths["supplement"], 42)
    rng, extra = random.Random(42), random.Random("repaired-tools-v1/extra-chat/42")
    scene_index = paired.load_graph(GRAPH)
    stream = paired.Stream(scene_index, 42)
    true_prefix = HISTORY / "terminal/train/ordered-draws.bin"
    require(sha(true_prefix) == training["ordered_draws_sha256"], "S original row trace differs")
    hashes["graph"] = graph_lock["train.jsonl"]
    digests = {k: hashlib.sha256() for k in ("all", "old", "graph", "teachers")}
    totals, tokens, routes = Counter(), Counter(), Counter()
    scene_visits = Counter()
    ordinal = {name: i for i, name in enumerate((*OLD_ORDER, "graph"))}
    gates = {}
    with true_prefix.open("rb") as prefix:
        for step in range(1, max(NODES) + 1):
            # This uses the frozen S implementation and independent lightweight indices; check actual bytes for each old update.
            picks, bonus = original.sample(step, index, index["replay"], index["supplement"], eligible, chat, tool, rng, extra)
            tool.tally.update(k for k, _ in bonus)
            require(len(picks) == 120, "not a full S optimizer batch")
            old = b"".join(PACK.pack(ordinal[name], i) for name, i, _ in picks)
            if step <= 1024:
                require(old == prefix.read(600), f"S optimizer sequence differs at update {step}")
            graphs = stream.draw()
            require([g["kind"] for g in graphs] == ["path-sham", "gain-loss"], "wrong counterfactual graph pair")
            graph_rows = [i for g in graphs for rep in ("base", "augmented") for i in g["representations"][rep]]
            require(len(graph_rows) == len(set(graph_rows)) == 24, "incomplete graph update")
            scene_visits.update(g["scene"] for g in graphs)
            graph_projection = b"".join(PACK.pack(0, i) for i in graph_rows)
            actual = old + b"".join(PACK.pack(10, i) for i in graph_rows)
            teacher_bytes = bytes(ROUTES[teacher] for _, _, teacher in picks) + bytes(24)
            for key, value in (("all", actual), ("old", old), ("graph", graph_projection), ("teachers", teacher_bytes)):
                digests[key].update(value)
            totals.update(k for k, _, _ in picks)
            totals["graph"] += 24
            routes.update(teacher_bytes)
            for name, i, teacher in picks:
                if teacher is not None:
                    tokens[teacher] += index[name].masks[i]
            if step in (128, 512, 1024):
                side = read(next((HISTORY / f"step-{step}/train").glob("*.meta.json")))
                require(side["ordered_draws_sha256"] == digests["old"].hexdigest() and side["teacher_total_tokens"] == tokens and
                        all(side["source_rows_consumed"][key] == totals[key] for key in OLD_ORDER), "actual S sidecar differs")
            if step in NODES:
                gates[str(step)] = {**{k: v.hexdigest() for k, v in digests.items()}, "teacher_total_tokens": dict(tokens),
                                    "teacher_row_counts": {k or "none": routes[code] for k, code in ROUTES.items()},
                                    "source_rows_consumed": dict(totals), "graph_distinct_scenes": len(scene_visits),
                                    "graph_scene_visits_histogram": dict(sorted(Counter(scene_visits.values()).items()))}
        require(not prefix.read(1), "original S has additional rows")
    return {"schema": "S120-K24-prospective-optimizer-sampler-v1", "seed": 42, "batch": 144, "source_order": [*OLD_ORDER, "graph"],
            "teacher_byte_codes": {k or "none": v for k, v in ROUTES.items()}, "encoding": "little-endian <BI>; old graph projection source ID 0",
            "sampling_starts_at_update": 1, "proven_from_original_S": {"steps": 1024, "rows": 1024 * 120,
                "original_draw_sha256": sha(true_prefix), "terminal_model_sha256": training["checkpoint_sha256"],
                "terminal_record_sha256": sha(HISTORY / "terminal/train/run.json"), "excluded_rows": len(banned),
                "excluded_indices_sha256": training["binding_excluded_indices_sha256"], "checked_sidecar_steps": [128, 512, 1024]},
            "source_sha256": hashes, "source_rows": {**training["source_rows"], "graph": 24576},
            "sampler_sha256": {"S": sha(Path(original.__file__)), "K": sha(Path(paired.__file__)), "native": sha(Path(native.__file__)),
                               "chats": sha(Path(chat_module.__file__)), "tools": sha(Path(tools.__file__)),
                               "graph_scene_index": graph_lock["scenes.json"], "audit": sha(Path(__file__))}, "gates": gates}


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--out", type=Path, default=DEST)
    arg.add_argument("--verify", action="store_true", help="compare a fresh reconstruction against an existing receipt")
    args = arg.parse_args()
    result = simulate()
    rendered = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
    if args.verify:
        require(args.out.read_bytes() == rendered, "frozen sampler proof no longer reproduces")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("xb") as f:
            f.write(rendered)
    print(args.out, sha(args.out), result["gates"]["6000"]["all"], flush=True)
