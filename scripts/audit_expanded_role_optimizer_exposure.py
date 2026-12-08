"""Replay I's immutable index sampler without a model and reconcile its prefix with trainer sidecars."""
import argparse
from array import array
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import re
import struct
import sys

from audit_held_name_exposure import NameMatcher
from run_expanded_role_training import expanded_sources


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
D = ROOT / "data/reasoning-diagnostics"
G = OUT / "twohop-whole-scene-h-20261202-v2/engine/g-role-v2"
PACK = OUT / "single-fact-role-expansion-verified-20261202-v1/extracted"
CHAT = OUT / "chat-seven-plus-one-replay-20261202-v1"
REPLAY = ROOT / "data/multihop-six-replay/v2-public-info-proof/replay.jsonl"
SUPP = ROOT / "data/multihop-six-replay/tool-supplement-v1/supplement.jsonl"
REFERENCE = OUT / ("reasoning-expansion/clean-goal-20261201/single-fact-role-G-audit-20261202/"
                   "step-2000/train/candidate.step2000.json.meta.json")
STEPS = (2000, 6000, 12000, 24000)
ROLES = ("larger", "smaller")
FACT = re.compile(r"(?:^|[。；！：】，\n])([\u3400-\u9fff]{1,6})比([\u3400-\u9fff]{1,6})[大小](?=[。；！\n]|$)")
DRAW = struct.Struct("<BI")


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(p):
    return json.loads(p.read_bytes())


def dump(p, obj):
    with p.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def rows(p):
    with p.open("rb") as f:
        yield from map(json.loads, f)


def local_path(ref):
    roots = {
        "role": D / "one-fact-name-roles-v2-plain", "pack": PACK, "c": D / "char-identity-course-v1",
        "a/curriculum": D / "entity-binding-curriculum-v1", "a/partner": D / "name-partner-binding-v1",
        "bridge": D / "entity-bridge-course-v2",
    }
    folder, file = ref.rsplit("/", 1)
    return roots[folder] / file


class Controls:
    def __init__(self):
        self.fit = defaultdict(dict)
        self.diagonals = {}
        for r in rows(PACK / "eval/train.jsonl"):
            self.fit[r["group"]][r["id"]] = r
        for r in rows(PACK / "eval/dev-known.jsonl"):
            v = r["profile"], tuple(r["pair"])
            require(self.diagonals.setdefault(r["group"], v) == v, "diagonal pair changed")
        self.names = {n for _, p in self.diagonals.values() for n in p}
        require(len(self.fit) == 128 and len(self.diagonals) == 256 and len(self.names) == 512, "changed panel")
        self.matcher = NameMatcher(sorted(self.names))
        self.edges = defaultdict(list)
        self.edge_of_name = defaultdict(dict)
        self.edge_names = {}
        self.fit_rows = defaultdict(dict)
        self.note = defaultdict(dict)
        self.diagonal_for_name = {n: (g, p[1-i]) for g, (_, p) in self.diagonals.items() for i, n in enumerate(p)}

    def observe(self, source, i, row):
        if source == "expanded":
            g, pair, slot = row["group"], tuple(row["pair"]), row["slot"]
            self.edges[g].append((i, slot, row["answer"]))
            if g not in self.edge_names:
                self.edge_names[g] = pair
                for n, other in zip(pair, reversed(pair)):
                    if n in self.names:
                        self.edge_of_name[n][other] = g
            if g in self.fit:
                require(row == self.fit[g][row["id"]], "fit row differs from actual source bytes")
                self.fit_rows[g][i] = (row["id"], slot)
            return
        utterances = [m["content"] for m in row["messages"]]
        names = {n for text in utterances for n in self.matcher.hits(text)}
        if not names:
            return
        # These are literal, complete comparative clauses. Other textual co-occurrence is tracked separately.
        facts = {(n, other) for text in utterances for ab in FACT.findall(text)
                 for n, other in zip(ab, reversed(ab)) if n in names}
        both = {self.diagonal_for_name[n][0] for n in names if self.diagonal_for_name[n][1] in names}
        self.note[source][i] = (tuple(names), tuple(facts), tuple(both))

    def check_source(self):
        require(len(self.edges) == 8192 and all(len(rs) == 24 for rs in self.edges.values()), "bad source scene")
        require(all(len(rows) == 24 for rows in self.fit_rows.values()) and set(self.fit_rows) == set(self.fit),
                "fit membership differs")
        for n, (g, other) in self.diagonal_for_name.items():
            require(len(self.edge_of_name[n]) == 2 and other not in self.edge_of_name[n], "invalid unused pairing " + g)

    def checkpoint(self, counts):
        exposure = counts["expanded"]
        fit, diagonal = {}, {}
        all_hist, role_hist, names_hist = Counter(), Counter(), Counter()
        source_pair_hist = Counter()
        source_name_any = set()
        for g, rs in self.edges.items():
            if any(exposure[i] for i, _, _ in rs):
                source_name_any.update(self.edge_names[g])
            source_pair_hist[sum(exposure[i] > 0 for i, _, _ in rs)] += 1
        for g, rs in self.fit_rows.items():
            visits = {key: exposure[i] for i, (key, _) in rs.items()}
            total = sum(n > 0 for n in visits.values())
            role = sum(exposure[i] > 0 for i, (_, slot) in rs.items() if slot in ROLES)
            all_hist[total] += 1
            role_hist[role] += 1
            fit[g] = {"all24_distinct": total, "role8_distinct": role, "visits": visits}
        visible = defaultdict(Counter)
        other_facts = defaultdict(lambda: defaultdict(Counter))
        diagonal_both = defaultdict(Counter)
        for source, records in self.note.items():
            for i, (names, facts, both) in records.items():
                n_draws = counts[source][i]
                if not n_draws:
                    continue
                for n in names:
                    visible[n][source] += n_draws
                for n, partner in facts:
                    other_facts[n][source][partner] += n_draws
                for g in both:
                    diagonal_both[g][source] += n_draws
        for g, (profile, pair) in self.diagonals.items():
            observations = {}
            for n in pair:
                partners = {}
                for other, edge in self.edge_of_name[n].items():
                    rs = self.edges[edge]
                    partners[other] = {
                        "group": edge, "draws": sum(exposure[i] for i, _, _ in rs),
                        "distinct24": sum(exposure[i] > 0 for i, _, _ in rs),
                        "role_gold_draws": sum(exposure[i] for i, s, gold in rs if s in ROLES and gold == n),
                    }
                known = sum(p["draws"] > 0 for p in partners.values())
                names_hist[known] += 1
                observations[n] = {"distinct_expanded_partners_actually_sampled": known,
                                   "expanded_source_partners": partners,
                                   "other_sources_literal_visible_draws": dict(visible[n]),
                                   "other_sources_explicit_fact_partners": {s: dict(v) for s, v in other_facts[n].items()}}
            diagonal[g] = {"profile": profile, "names": observations,
                           "exact_combination_in_expanded_source": False,
                           "both_names_visible_same_other_source_trajectory": dict(diagonal_both[g])}
        both_two = sum(all(r["distinct_expanded_partners_actually_sampled"] == 2 for r in item["names"].values())
                       for item in diagonal.values())
        aggregate = {"fit_distinct24_distribution": dict(sorted(all_hist.items())),
                     "fit_distinct_role8_distribution": dict(sorted(role_hist.items())),
                     "diagonal_name_observed_partner_count_distribution": dict(sorted(names_hist.items())),
                     "diagonal_pairs_both_names_saw_two_partners": both_two,
                     "diagonal_pairs_cooccurring_other_sources": len([v for v in diagonal_both.values() if v]),
                     "expanded_names_in_any_draw": len(source_name_any),
                     "all_source_scenes_by_distinct24": dict(sorted(source_pair_hist.items()))}
        return aggregate, fit, diagonal


def allocate(specs, controls, trainer, lock, pack_lock):
    items = {}
    hashes = {}
    paths = {key: local_path(ref) for key, ref, weight, size in specs}
    paths.update(replay=REPLAY, supplement=SUPP)
    expected = {key: pack_lock["files"]["train.jsonl"] if key == "expanded" else
                lock["external"][ref.split("/", 1)[0]][ref.split("/", 1)[1]]
                for key, ref, weight, size in specs}
    expected.update(replay=lock["external"]["a"]["replay/public-info-proof-v2.jsonl"],
                    supplement=lock["external"]["c"]["supplement.jsonl"])
    for key, path in paths.items():
        hashes[key] = sha(path)
        require(hashes[key] == expected[key], "source SHA changed: " + key)
        idx = 0
        def observe(row, _encoder, _prefix):
            nonlocal idx
            controls.observe(key, idx, row)
            idx += 1
            # Real frozen Corpus performs all registration/group-order logic. Token values never reach the sampler.
            return (0, 1), (False, True)
        items[key] = trainer.Corpus(path, None, "", observe, 2, replay=(key == "replay"))
        require(idx == len(items[key]), "index observer lost synchronization")
        print(f"indexed={key} rows={idx}", flush=True)
    require(all(len(items[key]) == size for key, _, _, size in specs), "source row count changed")
    return items, hashes


def snapshot_fields(step, labels, weights, items, visits, sampler):
    totals = {key: sum(visits[key]) for key in labels}
    by_cap = items["replay"].by_cap
    replay_cap = {c: sum(visits["replay"][i] for i in ids) for c, ids in by_cap.items()}
    require(all(n == step * 8 for n in replay_cap.values()), "ordinary replay split mismatch")
    require(totals["supplement"] == step * 6 and sum(totals[k] for k in weights) == step * 66, "budget mismatch")
    return {"steps_done": step, "new_rows": [len(items[k]) for k in weights], "source_weights": list(weights.values()),
            "new_rows_consumed": [totals[k] for k in weights],
            "effective_new_epochs": [totals[k] / len(items[k]) for k in weights],
            "total_replay_rows_consumed": step * 54, "total_tool_rows_consumed": step * 14,
            "supplement_rows_consumed": totals["supplement"], "effective_supplement_epochs": totals["supplement"] / len(items["supplement"]),
            "effective_replay_epochs_by_cap": {c: n / len(by_cap[c]) for c, n in replay_cap.items()},
            "targeted_chat_draws": {"history": step-step//3, "correction": step//3}, **sampler.statistics()}


def compare(fields, sidecar, hashes, trainer_hash):
    record = read(sidecar)
    require(record["inputs"]["trainer"]["sha256"] == trainer_hash and record["seed"] == 42
            and record["batch"] == 120 and record["deployment"] is False, "sidecar references another trainer")
    expected = {f"new{i}": v for i, (k, v) in enumerate(hashes.items()) if k not in ("replay", "supplement")}
    expected.update(replay=hashes["replay"], tool_supplement=hashes["supplement"])
    for key, value in expected.items():
        require(record["inputs"][key]["sha256"] == value, "sidecar source identity mismatch: " + key)
    for key, value in fields.items():
        require(record[key] == value, "actual sidecar differs: " + key)
    return {"sidecar_sha256": sha(sidecar), "checkpoint_sha256": record["checkpoint_sha256"],
            "steps_done": record["steps_done"], "matched_trainer_fields": list(fields)}


def run(args):
    require(not args.out.exists(), "output exists")
    require(sha(G / "g-lock.json") == "e8fbae5608948b68199b7b55831994006bbbe58fc05e4bbab63eddf04daf60ed", "G contract changed")
    require(sha(PACK / "files.json") == "c9009a2b8c62c5d966c05b19360bef53457d59e901fd5f62466cf8d060fd124c", "I pack changed")
    lock, package = read(G / "g-lock.json"), read(PACK / "files.json")
    for file in ("eval/train.jsonl", "eval/dev-known.jsonl", "eval/manifest.json"):
        require(sha(PACK / file) == package["files"][file], "panel changed: " + file)
    sys.path.insert(0, str(G))
    import g_role_trainer as trainer
    import chat_arithmetic_replay_plan as chat
    trainer_hash = sha(Path(trainer.__file__))
    require(trainer_hash == lock["local_files"]["g_role_trainer.py"], "sampler changed")
    for file in ("lock.json", "indices.json"):
        require(sha(CHAT / file) == lock["external"]["engine"][file], "chat plan changed")
    require(sha(Path(chat.__file__)) == lock["external"]["engine"]["chat_arithmetic_replay_plan.py"], "chat sampler changed")
    specs = expanded_sources(lock["source_spec"])
    controls = Controls()
    items, hashes = allocate(specs, controls, trainer, lock, package)
    controls.check_source()
    args.out.mkdir(parents=True)
    manifest = {"schema": "expanded-role-I-index-exposure-v1", "seed": 42, "stages": list(STEPS),
                "scope": "deterministic optimizer-row replay conditional on completing each step; no optimizer or model called",
                "new_sources": specs, "hashes": hashes, "source_order": list(items), "pack_lock": sha(PACK / "files.json"),
                "g_lock": sha(G / "g-lock.json"), "trainer": trainer_hash, "launcher": sha(ROOT / "scripts/run_expanded_role_training.py"),
                "chat_sampler": sha(Path(chat.__file__)), "sampler_audit_script": sha(Path(__file__)),
                "ordered_trace_format": "120 records per step; uint8 source ordinal plus little-endian uint32 zero-based row",
                "panel_rows": {"expanded_fit": 3072, "new_combinations": 6144}, "python": sys.version}
    dump(args.out / "inputs.json", manifest)
    for tag, series, gates in (("G2k-reference", lock["source_spec"], (2000,)), ("I", specs, STEPS)):
        weights = {k: float(w) for k, _, w, _ in series}
        labels = [*weights, "replay", "supplement"]
        ordinals = {items[k]: i for i, k in enumerate(labels)}
        visits = {k: array("I", [0]) * len(items[k]) for k in labels}
        sampler = trainer.SupplementSampler(SUPP, 42)
        routine = chat.ChatReplayPlan(CHAT, REPLAY, 42, items["replay"].by_cap["chat"])
        rng = random.Random(42)
        ordered = hashlib.sha256()
        sources = [items[k] for k in weights]
        with (args.out / (tag + "-ordered-draws.bin")).open("xb") as trace:
            for step in range(1, gates[-1]+1):
                samples, per_source, bonus = trainer.sample_update(rng, sources, list(weights.values()),
                    items["replay"], items["supplement"], sampler, chat_plan=routine, step=step)
                block = bytearray()
                for s, i in samples:
                    ordinal = ordinals[s]
                    visits[labels[ordinal]][i] += 1
                    block.extend(DRAW.pack(ordinal, i))
                ordered.update(block)
                trace.write(block)
                sampler.tally.update(k for k, i in bonus)
                if step not in gates:
                    continue
                fields = snapshot_fields(step, labels, weights, items, visits, sampler)
                if tag == "G2k-reference":
                    baseline = compare(fields, REFERENCE, {k: hashes[k] for k in labels}, trainer_hash)
                    dump(args.out / "G2k-verified-against-real-sidecar.json", {**baseline, "ordered_sha256": ordered.hexdigest()})
                    continue
                target = args.out / f"step-{step}"
                target.mkdir()
                summary, fit, diagonal = controls.checkpoint(visits)
                by_source = {k: {"pool_rows": len(items[k]), "draws": sum(visits[k]),
                                 "distinct_rows": sum(v > 0 for v in visits[k]),
                                 "epochs": sum(visits[k]) / len(items[k])} for k in labels}
                dump(target / "fit-128.json", fit)
                dump(target / "new-combinations-256.json", diagonal)
                dump(target / "exposure.json", {"step": step, "ordered_sha256": ordered.hexdigest(), "by_source": by_source,
                     "sidecar_fields": fields, **summary, "fit_detail_sha256": sha(target / "fit-128.json"),
                     "diagonal_detail_sha256": sha(target / "new-combinations-256.json")})
                print(f"prefix={step} expanded_draws={by_source['expanded']['draws']} role8={summary['fit_distinct_role8_distribution']}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    p = parser.add_subparsers(dest="action", required=True)
    audit = p.add_parser("replay")
    audit.add_argument("--out", type=Path, required=True)
    verify = p.add_parser("check-sidecar")
    verify.add_argument("--audit", type=Path, required=True)
    verify.add_argument("--sidecar", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "replay":
        run(args)
    else:
        receipt = read(args.audit / "inputs.json")
        step = read(args.sidecar)["steps_done"]
        verified = read(args.audit / f"step-{step}/exposure.json")
        print(json.dumps(compare(verified["sidecar_fields"], args.sidecar, receipt["hashes"], receipt["trainer"])))
