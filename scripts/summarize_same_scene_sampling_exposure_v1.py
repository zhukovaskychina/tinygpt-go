#!/usr/bin/env python3
"""Summarize the SHA-verified deterministic replay of both frozen sampler traces."""

from __future__ import annotations

import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out/reasoning-expansion/same-scene-sampling-ab-v1"
SOURCE = RUN / "exposure-replay-detailed.json"
EXPECTED = {
    "control": "ad8e962d41a471a4db29a48d898ae151d0caf1f03001e24833243501bfeb656b",
    "treatment": "036a34032fdfd87f91162930f0ca892b80e848bf8944d8ecc5f217b0f13cbf1c",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dist(values: list[int]) -> dict:
    return {"n": len(values), "min": min(values), "median": statistics.median(values), "max": max(values), "sum": sum(values)}


def main() -> None:
    raw = json.loads(SOURCE.read_text(encoding="utf-8-sig"))
    if raw.get("schema") != "same-scene-sampling-exposure-replay-v1":
        raise SystemExit("unexpected replay schema")
    summary = {"schema": "same-scene-sampling-exposure-summary-v1", "source_sha256": sha(SOURCE), "arms": {}}
    for arm in ("control", "treatment"):
        data = raw[arm]
        if data["trace_sha256"] != EXPECTED[arm]:
            raise SystemExit(f"{arm} replay hash mismatch")
        answer_by_step = []
        direction_answer = Counter()
        for update in data["updates"]:
            counts = Counter(row["answer"] for row in update["rows"])
            answer_by_step.append({"step": update["step"], **dict(counts)})
            for row in update["rows"]:
                _, relations = json.loads(row["fact_scene"])
                fact_a, fact_b = relations[0]
                if row["query_subject"] == fact_a and row["query_object"] == fact_b:
                    direction = "same_as_fact"
                elif row["query_subject"] == fact_b and row["query_object"] == fact_a:
                    direction = "reversed_from_fact"
                else:
                    direction = "disconnected_query"
                direction_answer[(direction, row["answer"])] += 1
        id_occ = list(data["id_occurrences"].values())
        scenes = list(data["fact_scene_occurrences"].values())
        pairs = list(data["directed_pair_occurrences"].values())
        entities = list(data["entity_occurrences"].values())
        result = {
            "sampling_mode": data["sampling_mode"],
            "updates": len(data["updates"]),
            "rows": data["sampled_rows"],
            "trace_sha256": data["trace_sha256"],
            "unique_sample_ids": len(data["id_occurrences"]),
            "never_sampled_ids": 1600 - len(data["id_occurrences"]),
            "id_occurrence_distribution": dist(id_occ),
            "answer_counts": data["answer_counts"],
            "category_counts": data["category_counts"],
            "answer_counts_per_update": answer_by_step,
            "entity_count": len(entities),
            "entity_occurrence_distribution": dist(entities),
            "fact_scene_count": len(scenes),
            "fact_scene_occurrence_distribution": dist(scenes),
            "directed_pair_count": len(pairs),
            "directed_pair_occurrence_distribution": dist(pairs),
            "query_direction_by_answer": {
                direction: {label: direction_answer[(direction, label)] for label in ("是", "否", "无法确定")}
                for direction in ("same_as_fact", "reversed_from_fact", "disconnected_query")
            },
        }
        if arm == "control":
            pair_counts = Counter()
            same_label_pairs = different_scene_pairs = 0
            for update in data["updates"]:
                for i in range(0, 8, 2):
                    left, right = update["rows"][i:i + 2]
                    same_label_pairs += left["answer"] == right["answer"]
                    different_scene_pairs += left["fact_scene"] != right["fact_scene"]
                    pair_counts[left["answer"]] += 1
            result["paired_rename_samples"] = {
                "matched_pairs": same_label_pairs,
                "different_fact_scenes": different_scene_pairs,
                "pair_label_counts": dict(pair_counts),
            }
        else:
            scene_updates = Counter()
            extra_labels = Counter()
            complete = 0
            per_update_scene_counts = []
            for update in data["updates"]:
                by_scene = {}
                for row in update["rows"]:
                    by_scene.setdefault(row["fact_scene"], []).append(row["answer"])
                if len(by_scene) != 2:
                    raise SystemExit(f"treatment step {update['step']} has {len(by_scene)} scenes, expected 2")
                per_update_scene_counts.append(len(by_scene))
                for scene, labels in by_scene.items():
                    if len(labels) != 4 or set(labels) != {"是", "否", "无法确定"}:
                        raise SystemExit(f"treatment step {update['step']} scene is not 3-label plus one extra: {labels}")
                    scene_updates[scene] += 1
                    extra = next(label for label, count in Counter(labels).items() if count == 2)
                    extra_labels[extra] += 1
                    complete += 1
            result["same_scene_batch_coverage"] = {
                "scene_batch_appearances": sum(scene_updates.values()),
                "complete_three_label_scene_batches": complete,
                "distinct_scenes": len(scene_updates),
                "per_scene_batch_appearance_distribution": dist(list(scene_updates.values())),
                "scenes_per_update": sorted(set(per_update_scene_counts)),
                "extra_row_label_counts": dict(extra_labels),
            }
        summary["arms"][arm] = result

    payload = (json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    out_json = RUN / "exposure-replay-summary.json"
    out_json.write_bytes(payload)
    lines = ["# Same-scene A/B: actual training exposure replay", "", f"Detailed replay SHA256: `{summary['source_sha256']}`. Both trace hashes match the saved training logs.", "", "| Arm | Rows / updates | Unique IDs | Never sampled | Yes / no / unknown | Entities | FactScenes / pairs | ID count min/median/max | Scene count min/median/max |", "|---|---:|---:|---:|---|---:|---:|---:|---:|"]
    for arm in ("control", "treatment"):
        x = summary["arms"][arm]
        ids, scenes = x["id_occurrence_distribution"], x["fact_scene_occurrence_distribution"]
        labels = x["answer_counts"]
        lines.append(f"| {arm} | {x['rows']} / {x['updates']} | {x['unique_sample_ids']} | {x['never_sampled_ids']} | {labels['是']} / {labels['否']} / {labels['无法确定']} | {x['entity_count']} | {x['fact_scene_count']} / {x['directed_pair_count']} | {ids['min']}/{ids['median']}/{ids['max']} | {scenes['min']}/{scenes['median']}/{scenes['max']} |")
        lines.append("")
        lines.append(f"**{arm} direction × label:** `{json.dumps(x['query_direction_by_answer'], ensure_ascii=False)}`")
        if arm == "control":
            lines.append(f"Control sampled {x['paired_rename_samples']['matched_pairs']} same-label renamed pairs; {x['paired_rename_samples']['different_fact_scenes']} pair events used different FactScenes. Pair counts by label: `{json.dumps(x['paired_rename_samples']['pair_label_counts'], ensure_ascii=False)}`.")
        else:
            lines.append(f"Treatment achieved {x['same_scene_batch_coverage']['complete_three_label_scene_batches']} complete three-label scene batches across {x['same_scene_batch_coverage']['scene_batch_appearances']} scene appearances; each update selected {x['same_scene_batch_coverage']['scenes_per_update']} distinct scenes. Per-scene appearances min/median/max: `{x['same_scene_batch_coverage']['per_scene_batch_appearance_distribution']}`; extra row labels: `{json.dumps(x['same_scene_batch_coverage']['extra_row_label_counts'], ensure_ascii=False)}`.")
    lines += ["", "Each update and all selected row IDs, labels, category, FactScene and query endpoints remain in `exposure-replay-detailed.json`; this is deterministic offline replay, not an in-process training trace. Replay was accepted only after exact equality with the training-log SHA256.", ""]
    out_md = RUN / "exposure-replay-summary.md"
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"summary JSON: {out_json} sha256={sha(out_json)}")
    print(f"summary Markdown: {out_md} sha256={sha(out_md)}")


if __name__ == "__main__":
    main()
