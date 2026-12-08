"""Match frozen bridge prompts to all optimizer-selected rows in the 14 actual sources."""
import argparse
import json
import struct
from collections import Counter, defaultdict
from pathlib import Path

from replay_bridge_fit_exposure import BRIDGE, SOURCES, STAGES, load, require, sha, state, write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exposure", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)

    trace = load(args.exposure / "trace.json")
    ordered = args.exposure / "ordered-source-row.bin"
    require(sha(ordered) == trace["trace"]["2000"]["draw_sha256"], "ordered selection drifted")
    selected = [Counter() for _ in SOURCES]
    for source, index in struct.iter_unpack("<BI", ordered.read_bytes()):
        selected[source][index] += 1
    questions = {}
    original = {}
    for stage in STAGES:
        with (BRIDGE / f"fit-{stage}.jsonl").open(encoding="utf8") as f:
            for row in map(json.loads, f):
                prompt = row["question"]
                answer = row["messages"][1]["content"]
                require(questions.setdefault(prompt, answer) == answer, "same fit prompt with different answers")
                original[row["id"]] = (prompt, stage)

    matches = defaultdict(list)
    for source, (name, path) in enumerate(SOURCES.items()):
        require(sha(path) == trace["source_sha256"][name], f"training source drifted: {name}")
        with path.open("rb") as f:
            for index, line in enumerate(f):
                draws = selected[source].get(index)
                if draws is None:
                    continue
                row = json.loads(line)
                messages = row["messages"]
                for turn, message in enumerate(messages):
                    prompt = message["content"]
                    if message["role"] != "user" or prompt not in questions:
                        continue
                    require(turn + 1 < len(messages) and messages[turn + 1]["role"] == "assistant",
                            "matched user text without a following answer")
                    require(messages[turn + 1]["content"] == questions[prompt], "conflicting literal training answer")
                    matches[prompt].append({"source": name, "row_index": index, "train_id": row.get("id"),
                                            "user_turn_index": turn, "draws": draws})

    with (args.exposure / "fit-row-exposure.jsonl").open(encoding="utf8") as f:
        id_seen = {r["id"]: r["draws"] > 0 for r in map(json.loads, f)}
    require(original.keys() == id_seen.keys(), "control rows missing")
    cohorts = Counter()
    extra_by_stage = Counter()
    for rid, (prompt, stage) in original.items():
        require(not id_seen[rid] or prompt in matches, "sampled row missing from literal-text reconstruction")
        if not id_seen[rid] and prompt in matches:
            extra_by_stage[stage] += 1
    scenes = []
    for scene in load(args.exposure / "degree-scenes.json"):
        ids = scene["row_ids"]
        literal_hits = {rid: matches.get(original[rid][0], []) for rid in ids}
        count = sum(bool(hits) for hits in literal_hits.values())
        literal_cohort = state(count, 6)
        cohorts[scene["cohort"], literal_cohort] += 1
        scenes.append({"scene": scene["scene"], "id_cohort": scene["cohort"], "literal_cohort": literal_cohort,
                       "id_seen": scene["seen"], "literal_seen": count, "row_literal_occurrences": literal_hits})
    write(args.out, {
        "draw_sha256": sha(ordered), "degree_scenes_sha256": sha(args.exposure / "degree-scenes.json"),
        "script_sha256": sha(Path(__file__)), "additional_exact_fit_texts_by_row_in_stage": dict(extra_by_stage),
        "degree_cohort_counts": {f"{a}/{b}": n for (a, b), n in sorted(cohorts.items())},
        "additional_degree_rows_with_literal_match": sum(s["literal_seen"] - s["id_seen"] for s in scenes),
        "degree_scenes": scenes,
    })
    print(dict(cohorts), dict(extra_by_stage))


if __name__ == "__main__":
    main()
