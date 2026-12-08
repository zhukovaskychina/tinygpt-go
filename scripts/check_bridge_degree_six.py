"""Re-score a real saved fit evaluation and validate the whole-scene replacement against actual optimizer draws."""
import argparse
import json
import math
import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from bridge_degree_six import FACETS, LABELS, VIEWS, WholeSceneSampler, digest, load, require, write
from eval_entity_bridge_degree import summarize


def check(p):
    manifest = load(p.pack/"manifest.json")
    scenes = load(p.pack/"scenes.json")
    by_scene = {s["scene"]: s for s in scenes}
    expected = {(s["scene"], view, facet): i for s in scenes
                for i, (view, facet) in zip(s["rows"], ((v, f) for v in VIEWS for f in FACETS), strict=True)}
    with p.source.open("rb") as f:
        rows = {}
        for i, raw in enumerate(f):
            r = json.loads(raw)
            k = r["scene"], r["view"], r["facet"]
            if k not in expected:
                continue
            require(i == expected[k] and r["id"] == "/".join(k) and r["split"] == "train", "wrong original row")
            rows[i] = r
    require(len(rows) == len(expected) == manifest["train_six_rows"], "training probes missing")
    for s in scenes:
        require(Counter(rows[i]["answer"] for i in s["rows"]) == dict.fromkeys(LABELS, 2), "wrong label count")
    step_count = manifest["train_scenes"]//2
    sampler = WholeSceneSampler(p.pack, p.source, 42)
    twin = WholeSceneSampler(p.pack, p.source, 42)
    corpora = [SimpleNamespace(path=p.source if j == 3 else None) for j in range(14)]
    check_sha = "0972151cbfc6818235a89c3fb8186b65abb3f0322c06ada70ba7dd8711c53429"
    require(digest(p.draws) == check_sha, "wrong E/F ordered source draws")
    row_source = [(corpora[j], i) for j,i in struct.iter_unpack("<BI",p.draws.read_bytes())]
    require(len(row_source) == 240000, "wrong ordered optimizer draw count")
    totals = Counter()
    other_unchanged = 0
    for step in range(2*step_count):
        old = row_source[120*step:120*(step+1)]
        new, ids = sampler.replace_broken_picks(old, corpora[3])
        require(new != old and len(set(ids)) == 2 and ids == [s["scene"] for s in twin.draw()], "draw mismatch")
        expect = [i for scene in ids for i in by_scene[scene]["rows"]]
        require([i for src, i in new if src is corpora[3]] == expect, "broken scene row order differs")
        for before, after in zip(old, new, strict=True):
            if before[0] is not corpora[3]:
                require(before == after, "ordinary replay or another source changed")
                other_unchanged += 1
        totals.update(ids)
        if step + 1 in (step_count,2*step_count):
            require(totals == dict.fromkeys(by_scene,(step+1)//step_count), "did not complete an epoch")
    scope_checks = {}
    for scope in ("all", "outside_fit", "tiny_fit"):
        for form in ("all", "natural", "tagged"):
            stream = WholeSceneSampler(p.pack, p.source, 17, scope, form)
            for rows_per_update in (6, 12):
                draws = stream.draw(rows_per_update)
                require(len(draws)*6 == rows_per_update and len({s["scene"] for s in draws}) == rows_per_update//6,
                        "could not draw distinct complete scenes")
            for scene in stream.scenes:
                require(scope != "outside_fit" or not scene["fixed_fit"], "fit intrusion")
                require(scope != "tiny_fit" or (scene["fixed_fit"] and scene["tiny_fit"]), "wrong tiny fit identity")
                require(form == "all" or scene["tagged"] == (form == "tagged"), "form mismatch")
            scope_checks[scope+"/"+form] = len(stream.scenes)
    return {
        "source": digest(p.source), "index": digest(p.pack/"scenes.json"), "ordered_control_sha256":check_sha,
        "fully_verified_train_scenes":len(scenes), "replayed_updates":2*step_count,
        "other_source_rows_including_replay_identical":other_unchanged,
        "whole_scene_visits_each":2, "subsets":scope_checks,
    }


def rescore(p):
    manifest = load(p.pack/"manifest.json")
    tiny_path = p.pack/"tiny-fit/degree-control-fit.jsonl"
    require(digest(tiny_path) == manifest["tiny_fit_sha256"], "tiny controls changed")
    with tiny_path.open("rb") as f:
        tiny = {r["id"]: r for r in map(json.loads, f)}
    metadata = load(p.fit_attempt/"inputs.json")
    report = load(p.fit_attempt/"summary.json")
    raw = p.fit_attempt/"raw.jsonl"
    require(metadata["split"] == "fit" and metadata["sha256"]["degree_control"] == manifest["fixed_fit_source_sha256"]
            and digest(raw) == report["raw_sha256"], "upstream controls or raw digest changed")
    matched = {}
    with raw.open("rb") as f:
        for r in map(json.loads,f):
            if r["id"] not in tiny:
                continue
            orig = tiny[r["id"]]
            require(r["id"] not in matched and orig["question"] == r["question"] and orig["answer"] == r["answer"],
                    "question/answer identity mismatch")
            exact = (r["output_ids"] == r["gold_ids"][:-2] and r["raw"] == f"答案：{orig['answer']}。"
                     and r["finish_reason"] in ("newline","eos"))
            require(exact == r["correct"], "strict score mismatch")
            matched[r["id"]] = r
    require(matched.keys() == tiny.keys(), "incomplete tiny fit panel")
    output = summarize([matched[i] for i in tiny])
    output.update(model_sha256=metadata["sha256"]["model"], inputs_sha256=digest(p.fit_attempt/"inputs.json"),
                  raw_sha256=digest(raw), subset_sha256=digest(tiny_path),
                  raw_degree_outputs=[matched[i] for i in tiny])
    return output


def baseline(p):
    manifest = load(p.pack/"manifest.json")
    require(digest(p.source) == manifest["train_sha256"] and digest(p.dev) == manifest["open_dev_source_sha256"],
            "wrong source")
    with p.dev.open("rb") as f:
        dev_ids = {r["id"] for r in map(json.loads, f)}
    ordered = "0972151cbfc6818235a89c3fb8186b65abb3f0322c06ada70ba7dd8711c53429"
    require(digest(p.draws) == ordered, "unexpected actual draw trace")
    visits = Counter(i for src, i in struct.iter_unpack("<BI", p.draws.read_bytes()) if src == 3)
    file_counts, draw_counts = Counter(), Counter()
    with p.source.open("rb") as f:
        for i, raw in enumerate(f):
            r = json.loads(raw)
            if r["facet"] in FACETS:
                cell = r["view"]+"/"+r["answer"]
                file_counts[cell] += 1
                draw_counts[cell] += visits[i]
    dev_scores = {}
    for arm, path in (("E",p.e),("F",p.f)):
        meta = load(path/"inputs.json")
        require(meta["split"] == "dev" and meta["sha256"]["degree_control"] == digest(p.dev), "wrong dev input")
        raw = path/"raw.jsonl"
        require(digest(raw) == load(path/"summary.json")["raw_sha256"], "original dev output drift")
        with raw.open("rb") as f:
            rows = [r for r in map(json.loads,f) if r["id"] in dev_ids]
        require(len(rows) == len(dev_ids) == len({r["id"] for r in rows}), "incomplete dev probes")
        unknown = [r for r in rows if r["answer"] == LABELS[2]]
        dev_scores[arm] = {
            "per_gold": {k: [sum(r["correct"] for r in rows if r["answer"] == k),
                             sum(r["answer"] == k for r in rows)] for k in LABELS},
            "unknown_mean_probability_in_three_candidates": sum(math.exp(-r["three_class_ce"]) for r in unknown)/len(unknown),
            "format_ok": sum(r["format_ok"] for r in rows), "stop": dict(Counter(r["finish_reason"] for r in rows)),
            "all_six": summarize(rows)["groups"]["all"]["degree_changed_and_stable_all6"],
            "raw_sha256": digest(raw), "model_sha256": meta["sha256"]["model"],
        }
    return {"train_file_probe_counts": dict(file_counts), "actual_old_2k_probe_draws": dict(draw_counts),
            "actual_old_2k_trace_sha256": ordered, "opened_dev_2k": dev_scores}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    for name, args in (("check", ("pack","source","draws","out")), ("rescore", ("pack","fit-attempt","out")),
                       ("baseline", ("pack","source","draws","dev","e","f","out"))):
        sub = cmd.add_parser(name)
        for arg in args:
            sub.add_argument("--"+arg, type=Path, required=True)
    p = parser.parse_args()
    result = {"check":check, "rescore":rescore, "baseline":baseline}[p.action](p)
    write(p.out, result)
    print(result.get("groups") or result)


if __name__ == "__main__":
    main()
