#!/usr/bin/env python3
"""Measure exact, overlapping held-name substrings in actual training/evaluation messages."""
import argparse
import hashlib
import json
from collections import Counter, deque
from pathlib import Path
from audit_multihop_answer import parse_question

ROOT = Path(__file__).resolve().parents[1]
HOLDOUT = ROOT / "data/holdout-names.txt"
BASE = ROOT / "data/mixed-7m/v1"
CLEAN = ROOT / "data/reasoning-multihop-2hop-big/v2-clean"
MATRIX = ROOT / "data/generalization-7m/v1"
PERSONA = ROOT / "data/persona/rabbit.json"
BINDING = ROOT / "data/reasoning-diagnostics/name-binding-multihop-v1/holdout-pool.jsonl"


class NameMatcher:
    """Aho–Corasick with suffix outputs, including nested and overlapping names."""

    def __init__(self, names):
        self.edges = [{}]
        self.suffix = [0]
        self.output = [[]]
        for name in names:
            if not name:
                raise ValueError("empty pool entry")
            node = 0
            for ch in name:
                if ch not in self.edges[node]:
                    self.edges[node][ch] = len(self.edges)
                    self.edges.append({})
                    self.suffix.append(0)
                    self.output.append([])
                node = self.edges[node][ch]
            self.output[node].append(name)
        queue = deque(self.edges[0].values())
        while queue:
            parent = queue.popleft()
            for ch, child in self.edges[parent].items():
                state = self.suffix[parent]
                while state and ch not in self.edges[state]:
                    state = self.suffix[state]
                link = self.edges[state].get(ch, 0)
                self.suffix[child] = link
                self.output[child].extend(self.output[link])
                queue.append(child)

    def hits(self, content):
        edges, suffix, output = self.edges, self.suffix, self.output
        state = 0
        for ch in content:
            while state and ch not in edges[state]:
                state = suffix[state]
            state = edges[state].get(ch, 0)
            if output[state]:
                yield from output[state]


def scan(path, matcher):
    sha = hashlib.sha256()
    counts = {}
    row_counts = Counter()
    rows = messages = matching_rows = 0
    with path.open("rb") as source:
        for raw in source:
            sha.update(raw)
            row = json.loads(raw)
            rows += 1
            matched = set()
            for msg in row["messages"]:
                role = msg["role"]
                text = msg["content"]
                if role not in ("user", "assistant") or not isinstance(text, str):
                    raise ValueError(f"{path}:{rows}: unexpected role/content")
                counter = counts.setdefault(role, Counter())
                for name in matcher.hits(text):
                    counter[name] += 1
                    matched.add(name)
                messages += 1
            if matched:
                matching_rows += 1
                row_counts.update(matched)
    seen = set().union(*(c.keys() for c in counts.values()))
    return {"path": str(path.relative_to(ROOT)), "sha256": sha.hexdigest(),
            "rows": rows, "messages": messages, "matching_rows": matching_rows,
            "distinct_matched_names": len(seen),
            "hits_by_role": {k: {"occurrences": sum(v.values()), "distinct_names": len(v)} for k, v in counts.items()},
            "top_by_rows": row_counts.most_common(8)}, seen


def write_names(target, names):
    raw = "".join(n + "\n" for n in sorted(names)).encode()
    with target.open("xb") as out:
        out.write(raw)
    return {"file": target.name, "count": len(names), "sha256": hashlib.sha256(raw).hexdigest()}


def diagnostic_entities(row):
    from prepare_binding_multihop import parse_row
    facts, query, _, _ = parse_row(row)
    return set(query) | {n for edge in facts for n in edge}


def answer_entities(row):
    facts, qa, qb = parse_question(row["question"])
    return {qa, qb} | {n for edge in facts for n in edge}


def cohorts(path, label_prefix, parse, references, all_held_names, out):
    sha = hashlib.sha256()
    groups = {}
    strata = {}
    names = set()
    with path.open("rb") as fh:
        for raw in fh:
            sha.update(raw)
            row = json.loads(raw)
            entities = parse(row)
            if not entities <= all_held_names:
                raise ValueError(f"foreign entity in held binding diagnostic: {row['id']}")
            names.update(entities)
            groups.setdefault(row["group"], set()).update(entities)
            strata[row["group"]] = row.get("style", "paired")
    result = {"path": str(path.relative_to(ROOT)), "sha256": sha.hexdigest(),
              "distinct_entities": len(names), "all_groups": len(groups)}
    for label, seen in references.items():
        clean_groups = {g for g, entities in groups.items() if not entities & seen}
        result[label] = {"entities_seen": len(names & seen),
                         "by_style": dict(Counter(strata[g] for g in clean_groups)),
                         "all_entities_unseen_groups": write_names(out / (label + "-novel-" + label_prefix + "-groups.txt"), clean_groups)}
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cohorts-from", type=Path, help="verified previous exposure report directory; rescan only clean training to produce evaluation group lists")
    args = ap.parse_args()
    pool_bytes = HOLDOUT.read_bytes()
    names = set(pool_bytes.decode("utf-8").splitlines())
    matcher = NameMatcher(names)
    args.out.mkdir(parents=True, exist_ok=False)
    if args.cohorts_from:
        original = json.loads((args.cohorts_from / "summary.json").read_text(encoding="utf-8"))
        artifact = original["artifacts"]["run1-seen"]
        raw = (args.cohorts_from / artifact["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != artifact["sha256"] or hashlib.sha256(pool_bytes).hexdigest() != original["pool_sha256"]:
            raise ValueError("reference list mismatch")
        report, clean_seen = scan(CLEAN / "train.jsonl", matcher)
        if report["sha256"] != original["sets"]["clean-probe"]["sha256"]:
            raise ValueError("clean training changed")
        run1_seen = set(raw.decode().splitlines()) | set(original["local_persona_names"])
        refs = {"clean-only": clean_seen, "run1": run1_seen, "run1-and-clean": clean_seen | run1_seen}
        result = {"source_summary_sha256": hashlib.sha256((args.cohorts_from / "summary.json").read_bytes()).hexdigest(),
                  "clean_train_sha256": report["sha256"],
                  "twohop": cohorts(CLEAN / "eval-holdout.jsonl", "twohop", answer_entities, refs, names, args.out),
                  "binding": cohorts(BINDING, "binding", diagnostic_entities, refs, names, args.out)}
        (args.out / "cohorts.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return
    paths = {"run1": BASE / "train.jsonl", "clean-probe": CLEAN / "train.jsonl",
             "clean-eval-seen": CLEAN / "eval-seen.jsonl", "clean-eval-holdout": CLEAN / "eval-holdout.jsonl"}
    for capability in ("math", "reasoning", "chat", "essay", "tools", "cot"):
        paths["matrix-" + capability] = MATRIX / (capability + ".generalization.jsonl")
    reports, observed = {}, {}
    for label, path in paths.items():
        reports[label], observed[label] = scan(path, matcher)
        print(f"{label} rows={reports[label]['rows']} distinct_matches={len(observed[label])}", flush=True)
    manifest = json.loads((BASE / "manifest.json").read_text(encoding="utf-8"))["files"]["train.jsonl"]
    if reports["run1"]["sha256"] != manifest["sha256"] or reports["run1"]["rows"] != manifest["rows"]:
        raise ValueError("run1 training corpus differs from the recorded manifest")
    persona_bytes = PERSONA.read_bytes()
    persona_text = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n".format(**json.loads(persona_bytes))
    persona_matches = set(matcher.hits(persona_text))
    warm_seen = observed["run1"] | persona_matches
    baseline_seen = warm_seen | observed["clean-probe"]
    artifacts = {}
    for label, subset in (("run1-seen", observed["run1"]), ("run1-unseen", names - observed["run1"]),
                          ("run1-and-clean-seen", baseline_seen), ("run1-and-clean-unseen", names - baseline_seen)):
        artifacts[label] = write_names(args.out / (label + ".txt"), subset)
    matrix_union = set().union(*(hits for k, hits in observed.items() if k.startswith("matrix-")))
    result = {"pool_sha256": hashlib.sha256(pool_bytes).hexdigest(), "pool_size": len(names),
              "definition": "literal Unicode substring within a single user/assistant message, overlapping and nested matches retained; no metadata, inferred aliases or cross-turn concatenation",
              "sets": reports, "local_persona_sha256": hashlib.sha256(persona_bytes).hexdigest(),
              "local_persona_names": sorted(persona_matches), "artifacts": artifacts,
              "six_matrix_files_union": len(matrix_union), "matrix_names_also_in_run1": len(matrix_union & warm_seen),
              "clean_train_names_also_in_run1": len(observed["clean-probe"] & warm_seen),
              "clean_eval_holdout_matched_names_also_in_run1": len(observed["clean-eval-holdout"] & warm_seen),
              "clean_eval_holdout_matched_names_also_in_run1_or_clean_train": len(observed["clean-eval-holdout"] & baseline_seen)}
    if BINDING.is_file():
        result["binding_diagnostic"] = cohorts(BINDING, "binding", diagnostic_entities,
                                               {"run1": warm_seen, "run1-and-clean": baseline_seen}, names, args.out)
    (args.out / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
