"""Verify an I ancestor and retain open one-fact name panels for the K controller."""
from collections import defaultdict
import json
from pathlib import Path
import re


I_ENGINE = "0812340574830764b55bad3746726591f0c6a82375ef10ef7c950e83a83f3e9f"
I_PACK = "c9009a2b8c62c5d966c05b19360bef53457d59e901fd5f62466cf8d060fd124c"
I_H_LOCK = "2292b60f9752bad21d6c54144fccabb3a0268d62eb0d7dfd9d96d714ecccce05"
MIX_PACK = "ecdf78c2cb1062163ef950c6bae3a3d99395fb6e5d5740fe2e380eb937346eab"
EXPANSION = {"train": 128, "dev-known": 256}
MIX = {"train": 768, "dev-known": 192, "dev-novel": 192}
ORIGINAL = {"train": 384, "dev-known": 120, "dev-novel": 120}
FACETS = {"copy-all8": ("copy_left", "copy_right"), "position-all8": ("left", "right"),
          "role-all8": ("larger", "smaller")}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def completed(h, panel, required):
    receipt = h.read(panel / "completed.json")
    require(re.fullmatch(r"attempt-[1-9][0-9]*", receipt["attempt"]), "invalid panel attempt")
    require(set(required) <= receipt["outputs"].keys(), "panel receipt missing required artifacts")
    folder = panel / receipt["attempt"]
    for rel in required:
        h.require_hash(folder / rel, receipt["outputs"][rel])
    return folder


def strict_groups(raw, source, split, count):
    """Reconstruct each cell from its frozen prompt, target and actual free generation."""
    with source.open("rb") as f:
        expected = {r["id"]: r for r in map(json.loads, f)}
    require(len(expected) == count * 24, "wrong number of registered prompt IDs")
    groups = defaultdict(dict)
    with raw.open("rb") as f:
        for r in map(json.loads, f):
            s = expected.pop(r["id"], None)
            require(s is not None and r["split"] == split and all(r[k] == s[k] for k in
                    ("group", "view", "comparator", "slot", "style", "question", "answer", "split")),
                    "missing, duplicate or mismatched name prompt")
            require(r["finish_reason"] in ("eos", "newline", "length") and r["gold_ids"][-2:] == [2, 1],
                    "unknown termination or target suffix")
            ok = r["output_ids"] == r["gold_ids"][:-2] and r["finish_reason"] in ("eos", "newline")
            require(ok == r["correct"] and ok == (r["raw"] == s["messages"][1]["content"] and
                    r["finish_reason"] in ("eos", "newline")), "strict token/text/stop score disagrees")
            cell = (r["view"], r["comparator"], r["slot"])
            group = groups[r["group"]]
            require(cell not in group, "duplicate role cell")
            group[cell] = ok
    cells = {(v, c, s) for v in ("ab", "ba") for c in ("大", "小") for pair in FACETS.values() for s in pair}
    require(not expected and len(groups) == count and all(g.keys() == cells for g in groups.values()),
            "incomplete 24-question name group")
    totals = {k: sum(all(ok for (_, _, slot), ok in group.items() if slot in slots) for group in groups.values())
              for k, slots in FACETS.items()}
    totals["all24"] = sum(all(group.values()) for group in groups.values())
    return {k: {"correct": n, "n": count, "rate": n / count} for k, n in totals.items()}


def check_name_panel(h, folder, source, sizes, model_sha, scorer, persona, tools, eval_batch, device):
    policy = h.read(folder / "inputs.json")
    expected = {"model_sha256": model_sha, "manifest": h.digest(source / "manifest.json"),
                "evaluator": h.digest(scorer), "measure_chunk": h.digest(scorer.with_name("eval_binding_multihop.py")),
                "persona": h.digest(persona), "torch_train": h.digest(tools / "torch_train.py"),
                "torch_gpt": h.digest(tools / "torch_gpt.py"), "source_files": {
                    s: h.digest(source / (s + ".jsonl")) for s in sizes},
                "greedy": True, "tokens": 32, "limit_pairs": 0, "device": device, "batch_size": eval_batch}
    require(all(policy.get(k) == v for k, v in expected.items()), "name panel input/scorer/checkpoint mismatch")
    metrics, raw_hashes = {}, {}
    for split, count in sizes.items():
        raw = folder / (split + ".raw.jsonl")
        summary = h.read(folder / (split + ".summary.json"))
        h.require_hash(raw, summary["raw_sha256"])
        got = strict_groups(raw, source / (split + ".jsonl"), split, count)
        require(summary["pairs"] == count and all(summary["whole_entity_pairs"][k] == v for k, v in got.items()),
                "reported name group disagrees with actual generation")
        raw_hashes[split] = summary["raw_sha256"]
        metrics.update({split + "/" + k: v for k, v in got.items()})
    return metrics, raw_hashes


def score_name_panels(a, h, gate, model, weight, baseline=None):
    """Score expansion and mixed-length panels, returning their selected hard metrics."""
    h.require_hash(model, weight)
    h.require_hash(a.pack / "files.json", I_PACK)
    h.require_hash(a.mix / "files.json", MIX_PACK)
    for rel, sha in h.read(a.mix / "files.json")["files"].items():
        h.require_hash(a.mix / rel, sha)
    if baseline is not None and "checkpoint_sha256" in baseline:
        require(baseline["checkpoint_sha256"] == a.parent_sha, "name reference is not the registered step-zero weight")
    common = ["--model", model, "--tools", a.a / "tools", "--device", a.device, "--batch-size", a.eval_batch]
    metrics, hashes, retention = {}, {}, {}
    for name, sizes in (("expansion", EXPANSION), ("mixed-length", MIX)):
        prefix = "expansion/" if name == "expansion" else ""
        if name == "expansion":
            cmd = [a.pack / "package_role_expansion.py", "score", "--panel", "expansion", "--pack", a.pack,
                   "--base", a.role, "--lock-sha", I_PACK, *common]
            source, scorer, persona = a.pack / "eval", a.role / "eval_one_fact_name_roles.py", a.role / "persona.json"
        else:
            source, scorer, persona = a.mix, a.mix / "eval_one_fact_name_roles.py", a.mix / "persona.json"
            cmd = [scorer, "--pack", a.mix, "--splits", *sizes, "--tokens", 32, *common]
        required = [prefix + "inputs.json", *(prefix + s + "." + ext for s in sizes for ext in ("summary.json", "raw.jsonl"))]
        node = "additional-names-" + name
        h.job(a, node, cmd, gate, required)
        folder = completed(h, gate / node, required)
        vals, digests = check_name_panel(h, folder / prefix, source, sizes, weight, scorer, persona,
                                         a.a / "tools", a.eval_batch, a.device)
        hashes[name] = digests
        for k, v in vals.items():
            key = name + "/" + k
            metrics[key] = v
            if (name == "expansion" and not k.endswith("/all24")) or (name == "mixed-length" and not k.startswith("train/")):
                retention[key] = v
    previous = retention if baseline is None else baseline.get("retention", baseline)
    delta, lost = h.scored_fractions(previous, retention)
    return {"metrics": metrics, "retention": retention, "delta": delta, "failures": ["retention/" + k for k in lost],
            "panel_raw_sha256": hashes, "checkpoint_sha256": weight}


def check_i_exposure(lock, reg, record, inputs, step, expanded_sha):
    specs = [["expanded", "pack/train.jsonl", 56, 196608], [*lock["source_spec"][0][:2], 4, 9216],
             *lock["source_spec"][1:]]
    require(reg["source_spec"] == specs and record["inputs"] == inputs and record["steps_done"] == step
            and record["new_rows"] == [s[3] for s in specs] and record["source_weights"] == [s[2] for s in specs]
            and record["checkpoint_config"] == lock["model_config"] and record["deployment"] is False,
            "I source/architecture/step identity differs")
    expected = {"init": reg["parent"]["checkpoint_sha256"], "trainer": lock["local_files"]["g_role_trainer.py"],
                "replay": lock["external"]["a"]["replay/public-info-proof-v2.jsonl"],
                "tool_supplement": lock["external"]["c"]["supplement.jsonl"], "persona": lock["persona_sha256"]}
    for i, (name, ref, _, _) in enumerate(specs):
        group, path = ref.split("/", 1)
        sha = reg["source_sha256"][name]
        require(sha == (expanded_sha if name == "expanded"
                        else lock["external"][group][path]), "I data provenance differs from frozen source")
        expected["new" + str(i)] = sha
    require(all(inputs[k]["sha256"] == v for k, v in expected.items()), "I inputs differ from locked bytes")
    consumed = record["new_rows_consumed"]
    require(len(consumed) == len(specs) and all(type(n) is int and n >= 0 for n in consumed)
            and sum(consumed) == 66 * step and record["effective_new_epochs"] == [n / s[3] for n, s in zip(consumed, specs)]
            and record["total_replay_rows_consumed"] == 54 * step and record["supplement_rows_consumed"] == 6 * step
            and record["targeted_chat_draws"] == {"history": step - step // 3, "correction": step // 3},
            "I actual curriculum/replay deviates from registration")
    return {s[0]: {"consumed": n, "epochs": n / s[3]} for s, n in zip(specs, consumed)}


def check_i_gate(a, h, lock, root, registry_hash, step, weight):
    path = root / "evaluations" / f"step-{step}"
    report = h.read(path / "report.json")
    identity = {"step": step, "checkpoint_sha256": weight, "registry_sha256": registry_hash}
    require(h.read(path / "identity.json") == identity and all(report[k] == v for k, v in identity.items())
            and report["deployment"] is False and h.timestamp(report["finished_at"]), "invalid I gate identity")
    matrix = completed(h, path / "matrix", ("raw.jsonl", "summary.json"))
    require(h.matrix_raw(matrix, a.a / "matrix/cases.jsonl") == report["matrix"], "I matrix disagrees with raw turns")
    required = [source + "/" + split + "." + ext for source, sizes in
                (("original", ORIGINAL), ("expansion", EXPANSION)) for split in sizes for ext in ("raw.jsonl", "summary.json")]
    role = completed(h, path / "role", required)
    results, retained = {}, {}
    for name, sizes in (("original", ORIGINAL), ("expansion", EXPANSION)):
        source = a.role if name == "original" else a.pack / "eval"
        vals, _ = check_name_panel(h, role / name, source, sizes, weight, a.role / "eval_one_fact_name_roles.py",
                                   a.role / "persona.json", a.a / "tools", 32, "cuda")
        for k, v in vals.items():
            key = name + "/" + k
            if not k.endswith("/all24"):
                results[key] = v
                if name == "original" and not k.startswith("train/"):
                    retained[key] = v
    require(report["role"] == results, "I old name panel differs from its frozen raw predictions")
    for name in ("matched-name", "bridge-one", "tiny16", "open100", "independent-h2"):
        folder = completed(h, path / name, h.RAW)
        inputs, summary = h.read(folder / "inputs.json"), h.read(folder / "summary.json")
        require((inputs.get("model") or inputs.get("sha256", {}).get("model")) == weight, "I task panel checkpoint mismatch")
        h.require_hash(folder / "raw.jsonl", summary["raw_sha256"])
        if name == "matched-name":
            retained.update(h.matched_name_groups(folder / "raw.jsonl"))
        elif name == "bridge-one":
            retained["bridge/left-right"] = summary["stages"]["one"]["groups"]["roles_both_base"]
        elif name == "independent-h2":
            require(summary["strict_groups"] == report["rewire"], "I rewire summary drift")
            for cohort in ("familiar", "public_novel"):
                key = f"h2/{cohort}/all12"
                retained[key] = summary["strict_groups"][key]
        else:
            n = 16 if name == "tiny16" else 100
            require(summary["scenes"] == n and summary["groups"] == report["degree"][name]["groups"],
                    "I degree gate differs from completed panel")
            if name == "open100":
                retained["degree/open100"] = summary["groups"]["all"]["degree_changed_and_stable_all6"]
    require(retained == report["retention"], "I old retention metrics differ from original signed panels")
    return report


def check_i_parent(a, h, lock):
    """Admit a scored, passing nonzero I checkpoint from a completed or gate-stopped run."""
    h.require_hash(a.pack / "files.json", I_PACK)
    h.require_hash(a.parent, a.parent_sha)
    root = a.parent_run.parent.parent
    reg_file = root / "inputs.json"
    reg, run = h.read(reg_file), h.read(a.parent_run)
    origin = reg["parent"]
    require(origin["kind"] in ("G", "H") and h.timestamp(origin["terminal_at"]), "unknown I source lineage")
    h.require_hash(Path(origin["path"]), origin["checkpoint_sha256"])
    h.require_hash(Path(origin["path"] + ".meta.json"), origin["sidecar_sha256"])
    h.require_hash(Path(origin["run_path"]), origin["run_sha256"])
    side = Path(str(a.parent) + ".meta.json")
    selected = h.read(side)
    step, last = selected["steps_done"], run["steps_done"]
    require(a.parent_run == root / "train/run.json" and reg["script_sha256"] == I_ENGINE and
            reg["pack_lock"] == I_PACK and reg["h_engine_lock"] == I_H_LOCK and reg["batch"] == 120 and
            reg["lr"] == .0001 and reg["deployment"] is False and reg["steps"] == 24000 and
            reg["gates"] == [2000, 6000, 12000, 24000] and step in reg["gates"] and last in reg["gates"]
            and 0 < step <= last and selected["checkpoint_sha256"] == a.parent_sha and
            h.timestamp(selected.get("selected_at")), "invalid I selection or unregistered training run")
    require((run["status"] == "finished" and h.timestamp(run.get("finished_at")) and last == reg["steps"]) or
            (run["status"] == "gate-stopped" and h.timestamp(run.get("stopped_at")) and bool(run["gate_failures"])),
            "I has no completed terminal record")
    result = h.read(root / "result.json")
    require(all(result.get(k) == run.get(k) for k in
                ("status", "finished_at", "stopped_at", "steps_done", "checkpoint_sha256", "deployment", "gate_failures")),
            "I controller result and trainer terminal record differ")
    init = h.read(root / "train/inputs.json")
    require(init["batch"] == 120 and init["seed"] == 42 and init["steps"] == reg["steps"] and
            init["lr"] == reg["lr"] and init["device"] == "cuda" and init["amp"] is True and
            all(selected.get(k) == v == run.get(k) for k, v in init.items()),
            "I input metadata differs between checkpoint and trainer")
    terminal = root / "train" / ("candidate.json" if last == reg["steps"] else f"candidate.step{last}.json")
    h.require_hash(terminal, run["checkpoint_sha256"])
    require(h.read(Path(str(terminal) + ".meta.json")) == run, "I terminal sidecar differs from run")
    # Verify the actual checkpoint header in addition to the training-side fingerprint.
    with a.parent.open("rb") as f:
        prefix = f.read(8192).decode("utf-8", errors="ignore")
    match = re.search(r'"config"\s*:\s*', prefix)
    require(match and json.JSONDecoder().raw_decode(prefix[match.end():])[0] == lock["model_config"],
            "I model topology differs from ordinary 20M GPT")
    expanded_sha = h.read(a.pack / "files.json")["files"]["train.jsonl"]
    baseline = check_i_gate(a, h, lock, root, h.digest(reg_file), 0, reg["parent"]["checkpoint_sha256"])
    baseline_refs = {k: h.matrix_gate(v["matrix"], baseline["matrix"]) for k, v in lock["six_references"].items()}
    baseline_refs["parent"] = h.matrix_gate(baseline["matrix"], baseline["matrix"])
    require(baseline_refs == baseline["matrix_comparisons"] and not baseline["failures"] and not any(
            ref["regressions_over_five_points"] for ref in baseline_refs.values()), "original I zero gate did not pass")
    reports = {}
    for point in dict.fromkeys([step, last]):
        record = run if point == last else selected
        actual = check_i_exposure(lock, reg, record, init["inputs"], point, expanded_sha)
        path = root / "evaluations" / f"step-{point}"
        require(actual == h.read(path / "exposure.json"), "I gate exposure differs from checkpoint")
        report = check_i_gate(a, h, lock, root, h.digest(reg_file), point, record["checkpoint_sha256"])
        comparisons = {k: h.matrix_gate(v["matrix"], report["matrix"]) for k, v in lock["six_references"].items()}
        comparisons["parent"] = h.matrix_gate(baseline["matrix"], report["matrix"])
        delta, lost = h.scored_fractions(baseline["retention"], report["retention"])
        failed = [k + "/" + cap for k, comp in comparisons.items() for cap in comp["regressions_over_five_points"]]
        failed.extend("retention/" + k for k in lost)
        if reg["parent"]["kind"] == "H":
            def tiny(r):
                return r["degree"]["tiny16"]["groups"]["all"]["degree_changed_and_stable_all6"]["correct"]
            if 100 * (tiny(baseline) - tiny(report)) > 5 * 16:
                failed.append("retention/H-tiny16")
        require(comparisons == report["matrix_comparisons"] and delta == report["delta"] and
                sorted(failed) == sorted(report["failures"]), "I original hard decision is inconsistent")
        reports[point] = report
    require(reports[last]["failures"] == run["gate_failures"] and not reports[step]["failures"]
            and reports[step]["checkpoint_sha256"] == a.parent_sha, "selected I checkpoint failed its original gate")
    return {"kind": "I", "path": str(a.parent), "checkpoint_sha256": a.parent_sha, "sidecar_sha256": h.digest(side),
            "run_path": str(a.parent_run), "run_sha256": h.digest(a.parent_run), "step": step, "terminal_step": last,
            "terminal_at": run.get("stopped_at") or run.get("finished_at"), "status": run["status"],
            "parent_input_lock": h.digest(reg_file), "gate_report_sha256": h.digest(root / f"evaluations/step-{step}/report.json"),
            "hard_failures": reports[step]["failures"], "source_parent": reg["parent"]}
