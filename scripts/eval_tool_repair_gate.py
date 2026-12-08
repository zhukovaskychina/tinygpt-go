"""R gates for correcting the two observed regressions while retaining I's acquired skills."""
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

import k_parent_and_names as k


I_MODEL = "bde933f914c5e5dd26b85faccff997514586b8177c93e9b4623a83cc1a301bb6"
I_RUN = "6ff5712e05869c3b42f84cdb58587b1b18a4b5b7a16b802afd5fc4d23929285c"
I_REG = "999bd9b338210b3e836370812f3f7955b6b0bbd2e4c2eb14a11ea2ed16107b2b"
I_REPORT = "0ff093e61ab916b8afcd591e76b51807bc1f596928b5902984ba1bf323b7e0f0"
G_REPORT = "893bc9c2da96673ec72ae93b1710603ac634db379b0401142ac177549316d5d1"
K_HELPER = "9f432de53312f582967d5a31ffa8f69f907769d6432a0d63b58673eebc38690d"
G_MODEL = "f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72"
KNOWN = {"matrix/A/chat", "matrix/run1/tools"}
DEV = {"dev-known": 192, "dev-novel": 192}


def context(args):
    sys.path.insert(0, str(args.h_engine))
    import run_h_scene_gate as h
    h.require_hash(Path(k.__file__), K_HELPER)
    h.require_hash(args.h_engine / "h-lock.json", k.I_H_LOCK)
    for rel, sha in h.read(args.h_engine / "h-lock.json")["files"].items():
        h.require_hash(args.h_engine / rel, sha)
    h.require_hash(h.G / "g-lock.json", h.G_LOCK)
    lock = h.read(h.G / "g-lock.json")
    old = args.parent_run.parent.parent
    for path, sha in ((old / "inputs.json", I_REG), (args.parent_run, I_RUN), (args.parent, I_MODEL),
                      (Path(str(args.parent) + ".meta.json"), I_RUN),
                      (old / "evaluations/step-0/report.json", G_REPORT), (old / "evaluations/step-2000/report.json", I_REPORT),
                      (args.role_expansion / "files.json", k.I_PACK), (args.mixed / "files.json", k.MIX_PACK)):
        h.require_hash(path, sha)
    k.require(args.init_sha == I_MODEL and args.expansion_sha == k.I_PACK and args.eval_batch > 0,
              "unrecognized R origin, expansion or evaluation batch")
    run = h.read(args.parent_run)
    k.require(run["status"] == "gate-stopped" and run["steps_done"] == 2000 and run["checkpoint_sha256"] == I_MODEL
              and set(run["gate_failures"]) == {"A/chat", "run1/tools"}, "actual I terminal mismatch")
    a = SimpleNamespace(**vars(args))
    a.role = Path(run["inputs"]["new1"]["path"]).parent
    a.pack, a.mix = args.role_expansion, args.mixed
    a.degree = args.h_engine / "degree"
    a.bridge, a.rewire, a.matched = (a.a / "course" / n for n in ("bridge-v2", "open-degree-rewire-v1", "matched-binding-ac"))
    for name in ("a", "role", "rewire", "matched", "bridge"):
        for rel, sha in lock["external"][name].items():
            h.require_hash(getattr(a, name) / rel, sha)
    for folder, entries in ((h.G, lock["local_files"]), (a.pack, h.read(a.pack / "files.json")["files"]),
                            (a.mix, h.read(a.mix / "files.json")["files"]),
                            (a.degree, h.read(args.h_engine / "h-lock.json")["degree_files"])):
        for rel, sha in entries.items():
            h.require_hash(folder / rel, sha)
    h.require_hash(a.persona, lock["persona_sha256"])
    return a, h, lock, old


def panel_jobs(a, h, model):
    common = ["--model", model, "--device", "cuda", "--batch-size", a.eval_batch]
    scoring = [*common, "--tools", a.a / "tools", "--tokens", 32]
    jobs = {"matrix": ([a.a / "scripts/eval_multihop_matrix.py", "eval", *common, "--persona", a.persona,
                        "--cases", a.a / "matrix/cases.jsonl"], ("raw.jsonl", "summary.json"))}
    required = [src + "/" + split + "." + ext for src, splits in (("original", k.ORIGINAL), ("expansion", k.EXPANSION))
                for split in splits for ext in ("raw.jsonl", "summary.json")]
    jobs["role"] = ([a.pack / "package_role_expansion.py", "score", "--panel", "both", "--pack", a.pack, "--base", a.role,
                     "--lock-sha", k.I_PACK, "--tools", a.a / "tools", *common], required)
    jobs["matched-name"] = ([a.matched / "eval_matched_binding_names.py", "score", *scoring, "--pack", a.matched,
                             "--persona", a.matched / "persona.json"], h.RAW)
    jobs["bridge-one"] = ([h.G / "eval_entity_bridge.py", *scoring, "--pack", a.bridge, "--stages", "one",
                           "--split", "dev", "--persona", a.persona], h.RAW)
    for name, folder, split in (("tiny16", a.degree / "tiny-fit", "fit"), ("open100", a.bridge, "dev")):
        jobs[name] = ([h.G / "eval_entity_bridge_degree.py", *scoring, "--pack", folder, "--split", split,
                       "--persona", a.persona], h.RAW)
    jobs["independent-h2"] = ([a.rewire / "eval_open_rewire.py", *scoring, "--pack", a.rewire, "--hops", 2], h.RAW)
    jobs["mixed-length"] = ([a.mix / "eval_one_fact_name_roles.py", *scoring, "--pack", a.mix, "--splits", *DEV],
        ["inputs.json", *(s + "." + ext for s in DEV for ext in ("summary.json", "raw.jsonl"))])
    return jobs


def exact_rows(raw, source, *, depth=None):
    with source.open("rb") as f:
        expected = {r["id"]: r for r in map(json.loads, f) if depth is None or r["hops"] == depth}
    rows = []
    with raw.open("rb") as f:
        for r in map(json.loads, f):
            s = expected.pop(r["id"], None)
            fields = ("group", "view", "question", "answer", "facet", "world", "test", "slot")
            k.require(s is not None and all(r.get(n) == s[n] for n in fields if n in s), "unexpected or duplicate prompt")
            stop = r["finish_reason"] in ("eos", "newline")
            k.require(r["finish_reason"] in ("eos", "newline", "length") and r["gold_ids"][-2:] == [2, 1]
                      and r["correct"] == (stop and r["output_ids"] == r["gold_ids"][:-2])
                      and r["correct"] == (stop and r["raw"] == s["messages"][1]["content"]), "invalid strict response")
            rows.append(r)
    k.require(not expected, "incomplete frozen panel")
    return rows


def collect(a, h, gate, model, weight):
    # Both greedy backends and matrix grading come from the same locked tools used for I.
    sys.path[:0] = [str(a.a / "tools"), str(a.a / "scripts"), str(h.G), str(a.rewire)]
    from evaluate_elementary import normalize, score_case
    from eval_entity_bridge import summarize as bridge_summary
    from eval_entity_bridge_degree import summarize as degree_summary
    from eval_open_rewire import report as rewire_summary
    jobs = panel_jobs(a, h, model)
    folders = {name: k.completed(h, gate / name, required) for name, (_, required) in jobs.items()}
    mdir = folders["matrix"]
    matrix = h.matrix_raw(mdir, a.a / "matrix/cases.jsonl")
    with (mdir / "raw.jsonl").open("rb") as f:
        for r in map(json.loads, f):
            k.require((r["kind"], r["ok"]) == score_case(r["target"], r["predicted"], r["ability"] == "essay")
                      and r["exact"] == (normalize(r["target"]) == normalize(r["predicted"])), "matrix turn grading differs")
    raw_hashes = {"matrix": h.digest(mdir / "raw.jsonl")}
    names, retention = {}, {}
    for name, sizes, folder, source, scorer in (
            ("original", k.ORIGINAL, folders["role"] / "original", a.role, a.role),
            ("expansion", k.EXPANSION, folders["role"] / "expansion", a.pack / "eval", a.role),
            ("mixed-length", DEV, folders["mixed-length"], a.mix, a.mix)):
        vals, raw_hashes[name] = k.check_name_panel(h, folder, source, sizes, weight, scorer / "eval_one_fact_name_roles.py",
                                                   scorer / "persona.json", a.a / "tools", a.eval_batch, "cuda")
        for key, value in vals.items():
            names[name + "/" + key] = value
            if name == "mixed-length" or not key.endswith("/all24"):
                retention[name + "/" + key] = value
    paths = {"matched-name": a.matched / "cases.jsonl", "bridge-one": a.bridge / "dev-one.jsonl",
             "tiny16": a.degree / "tiny-fit/degree-control-fit.jsonl", "open100": a.bridge / "degree-control-dev.jsonl",
             "independent-h2": a.rewire / "cases.jsonl"}
    graph = {}
    for name, source in paths.items():
        folder = folders[name]
        policy, summary = h.read(folder / "inputs.json"), h.read(folder / "summary.json")
        k.require((policy.get("model") or policy["sha256"]["model"]) == weight and policy["device"] == "cuda"
                  and policy["batch_size"] == a.eval_batch and policy["tokens"] == 32, "wrong graph/name decode scope")
        raw = folder / "raw.jsonl"
        h.require_hash(raw, summary["raw_sha256"])
        raw_hashes[name] = summary["raw_sha256"]
        rows = exact_rows(raw, source, depth=2 if name == "independent-h2" else None)
        if name == "matched-name":
            retention.update(h.matched_name_groups(raw))
        elif name == "bridge-one":
            metrics = bridge_summary("one", rows)["groups"]
            k.require(metrics == summary["stages"]["one"]["groups"], "bridge summary disagrees with raw")
            graph[name] = metrics
            retention["bridge/left-right"] = metrics["roles_both_base"]
        elif name == "independent-h2":
            metrics = rewire_summary(rows)["strict_groups"]
            k.require(metrics == summary["strict_groups"], "rewire summary disagrees with raw")
            graph[name] = metrics
            for cohort in ("familiar", "public_novel"):
                key = f"h2/{cohort}/all12"
                retention[key] = metrics[key]
        else:
            metrics = degree_summary(rows)["groups"]
            k.require(metrics == summary["groups"], "degree summary disagrees with raw")
            graph[name] = metrics
            retention["degree/" + name] = metrics["all"]["degree_changed_and_stable_all6"]
    return {"matrix": matrix, "names": names, "graph": graph, "retention": retention, "raw_sha256": raw_hashes}


def decision(h, refs, baseline, current, previous_failures):
    comparisons = {k: h.matrix_gate(v, current["matrix"]) for k, v in refs.items()}
    failed = ["matrix/" + k + "/" + cap for k, ref in comparisons.items() for cap in ref["regressions_over_five_points"]]
    # The tiny-fit panel has 16 scenes and can lose one complete group across the five-point boundary.
    k.require(baseline.keys() == current["retention"].keys(), "retention metrics changed")
    delta = {}
    for name, before in baseline.items():
        after = current["retention"][name]
        n = before["n"]
        k.require(n == after["n"] and n >= (16 if name == "degree/tiny16" else 100) and
                  0 <= before["correct"] <= n and 0 <= after["correct"] <= n, "invalid retention denominator")
        margin = after["correct"] - before["correct"]
        delta[name] = 100 * margin / n
        if 100 * margin < -5 * n:
            failed.append("retention/" + name)
    allowed = set(previous_failures) & KNOWN
    return {"matrix_comparisons": comparisons, "delta": delta, "hard_failures": failed,
            "repair_only_remaining": bool(failed) and set(failed) <= allowed}


def evaluate(args, step, model, checkpoint_sha):
    a, h, lock, old = context(args)
    k.require(step in (0, 128, 512, 1024) and (step != 0 or checkpoint_sha == I_MODEL), "unexpected R checkpoint")
    h.require_hash(model, checkpoint_sha)
    gate = a.out / "evaluations" / f"step-{step}"
    gate.mkdir(parents=True, exist_ok=False)
    reused = {}
    for name, (cmd, required) in panel_jobs(a, h, model).items():
        if step == 0 and name != "mixed-length" and a.eval_batch == 32:
            src = old / "evaluations/step-2000" / name
            k.completed(h, src, required)
            shutil.copytree(src, gate / name)
            reused[name] = h.digest(src / "completed.json")
        else:
            h.job(a, name, cmd, gate, required)
    scores = collect(a, h, gate, model, checkpoint_sha)
    g = h.read(old / "evaluations/step-0/report.json")
    k.require(g["checkpoint_sha256"] == G_MODEL, "G six-capability baseline changed")
    refs = {k: v["matrix"] for k, v in lock["six_references"].items()}
    refs["G6k"] = g["matrix"]
    baseline = h.read(a.out / "evaluations/step-0/report.json") if step else None
    if baseline is not None:
        k.require(baseline["checkpoint_sha256"] == I_MODEL and set(baseline["hard_failures"]) == KNOWN,
                  "R reference is not the original scored I2k baseline")
    result = decision(h, refs, baseline["retention"] if baseline else scores["retention"], scores,
                      baseline["hard_failures"] if baseline else KNOWN)
    if not step:
        original = h.read(old / "evaluations/step-2000/report.json")
        k.require(scores["matrix"] == original["matrix"] and set(result["hard_failures"]) == KNOWN and
                  all(scores["retention"][k] == v for k, v in original["retention"].items()),
                  "R zero did not reproduce the archived I2k baseline")
    report = {"schema": "repaired-tools-v1", "deployment": False, "step": step, "checkpoint_sha256": checkpoint_sha,
              "init_sha256": I_MODEL, "i_terminal_sha256": I_RUN, "i_report_sha256": I_REPORT, "g_report_sha256": G_REPORT,
              "gate_code_sha256": h.digest(Path(__file__)), "helper_sha256": K_HELPER,
              "eval_batch": a.eval_batch, "step_zero_report_sha256": h.digest(a.out / "evaluations/step-0/report.json") if step else None,
              "reused_i_receipts": reused, **scores, **result, "candidate_eligible": bool(step and not result["hard_failures"]),
              "finished_at": h.now()}
    h.save(gate / "report.json", report)
    print(f"gate_finished_at={report['finished_at']} step={step} failures={report['hard_failures']}", flush=True)
    return report
