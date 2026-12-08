"""Train one ordinary GPT on broader names and re-pairings, with same-weight open-set gates."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
import json
from pathlib import Path
import sys


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["preflight", "train"])
    for name in ("h-engine", "pack", "parent", "parent-run", "out"):
        p.add_argument("--" + name, required=True, type=Path)
    for name in ("h-sha", "pack-sha", "parent-sha", "script-sha"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--parent-kind", required=True, choices=["G", "H"])
    p.add_argument("--steps", type=int, default=24000)
    p.add_argument("--gates", type=int, nargs="+", default=[2000, 6000, 12000, 24000])
    a = p.parse_args()
    if sorted(set(a.gates)) != a.gates or a.gates[-1] != a.steps or any(n <= 0 or n % 1000 for n in a.gates):
        p.error("gates must be increasing positive checkpoint steps, ending at --steps")
    return a


def expanded_sources(spec):
    if spec[0][0] != "role" or spec[0][2:] != [60, 9216]:
        raise ValueError("unexpected original role course or mix")
    return [["expanded", "pack/train.jsonl", 56, 196608], [*spec[0][:2], 4, 9216], *spec[1:]]


def score(a, h, lock, reg, step, model, record):
    if step and step not in a.gates:
        return []
    weight = record["checkpoint_sha256"]
    h.require_hash(model, weight)
    gate = a.out / "evaluations" / f"step-{step}"
    gate.mkdir(parents=True, exist_ok=False)
    identity = {"step": step, "checkpoint_sha256": weight, "registry_sha256": h.digest(a.out / "inputs.json")}
    h.save(gate / "identity.json", identity)
    if step:
        if record["inputs"]["init"]["sha256"] != a.parent_sha or record["steps_done"] != step:
            raise ValueError("checkpoint lineage or step differs")
        specs = reg["source_spec"]
        consumed = record["new_rows_consumed"]
        if (record["new_rows"] != [r[3] for r in specs] or record["source_weights"] != [r[2] for r in specs]
                or len(consumed) != len(specs) or sum(consumed) != step * 66
                or record["total_replay_rows_consumed"] != step * 54
                or record["targeted_chat_draws"] != {"history": step - step // 3, "correction": step // 3}):
            raise ValueError("actual curriculum/replay differs from registration")
        for i, (key, _, _, size) in enumerate(specs):
            if (record["inputs"][f"new{i}"]["sha256"] != reg["source_sha256"][key]
                    or record["effective_new_epochs"][i] != consumed[i] / size):
                raise ValueError("source bytes or exposure mismatch: " + key)
        h.save(gate / "exposure.json", {key: {"consumed": n, "epochs": n / size}
               for (key, _, _, size), n in zip(specs, consumed)})
    common = ["--model", model, "--device", "cuda", "--batch-size", 32]
    scoring = [*common, "--tools", a.a / "tools", "--tokens", 32]
    md = h.job(a, "matrix", [a.a / "scripts/eval_multihop_matrix.py", "eval", *common,
               "--cases", a.a / "matrix/cases.jsonl", "--persona", a.persona], gate, ["raw.jsonl", "summary.json"])
    matrix = h.matrix_raw(md, a.a / "matrix/cases.jsonl")
    previous = h.read(a.out / "evaluations/step-0/report.json") if step else None
    if previous and previous["checkpoint_sha256"] != a.parent_sha:
        raise ValueError("step-zero reference differs from direct parent")
    refs = {k: v["matrix"] for k, v in lock["six_references"].items()}
    refs["parent"] = previous["matrix"] if step else matrix
    comparisons = {k: h.matrix_gate(v, matrix) for k, v in refs.items()}
    failures = [k + "/" + cap for k, v in comparisons.items() for cap in v["regressions_over_five_points"]]
    panels = {"original": {"train": 384, "dev-known": 120, "dev-novel": 120},
              "expansion": {"train": 128, "dev-known": 256}}
    outputs = [name + "/" + split + "." + tail for name, splits in panels.items() for split in splits
               for tail in ("raw.jsonl", "summary.json")]
    role = h.job(a, "role", [a.pack / "package_role_expansion.py", "score", *common, "--panel", "both",
                 "--pack", a.pack, "--base", a.role, "--lock-sha", a.pack_sha, "--tools", a.a / "tools"], gate, outputs)
    results, retention = {}, {}
    for source, splits in panels.items():
        for split, count in splits.items():
            folder = role / source
            if h.read(folder / "inputs.json")["model_sha256"] != weight:
                raise ValueError("name panel scored wrong checkpoint")
            r = h.read(folder / (split + ".summary.json"))
            h.require_hash(folder / (split + ".raw.jsonl"), r["raw_sha256"])
            if r["pairs"] != count or r["rows"]["all"]["strict_exact_plus_stop"]["n"] != 24 * count:
                raise ValueError("partial name panel")
            for facet in ("copy-all8", "position-all8", "role-all8"):
                key = "/".join((source, split, facet))
                results[key] = r["whole_entity_pairs"][facet]
                if source == "original" and split != "train":
                    retention[key] = results[key]
    matched = h.job(a, "matched-name", [a.matched / "eval_matched_binding_names.py", "score", *scoring,
                     "--pack", a.matched, "--persona", a.matched / "persona.json"], gate, h.RAW)
    if h.read(matched / "inputs.json")["sha256"]["model"] != weight:
        raise ValueError("matched-name matrix scored another model")
    retention.update(h.matched_name_groups(matched / "raw.jsonl"))
    one = h.job(a, "bridge-one", [h.G / "eval_entity_bridge.py", *scoring, "--pack", a.bridge,
                "--stages", "one", "--split", "dev", "--persona", a.persona], gate, h.RAW)
    if h.read(one / "inputs.json")["sha256"]["model"] != weight:
        raise ValueError("bridge scored another model")
    retention["bridge/left-right"] = h.read(one / "summary.json")["stages"]["one"]["groups"]["roles_both_base"]
    degree = {}
    for panel, folder, split, size in (("tiny16", a.degree / "tiny-fit", "fit", 16), ("open100", a.bridge, "dev", 100)):
        degree[panel] = h.degree_panel(a, folder, split, size, scoring, gate, panel, weight)
    retention["degree/open100"] = degree["open100"]["groups"]["all"]["degree_changed_and_stable_all6"]
    rr = h.job(a, "independent-h2", [a.rewire / "eval_open_rewire.py", *scoring, "--pack", a.rewire,
               "--hops", "2"], gate, h.RAW)
    if h.read(rr / "inputs.json")["model"] != weight:
        raise ValueError("independent graph panel scored another model")
    rewired = h.read(rr / "summary.json")["strict_groups"]
    for k in ("h2/familiar/all12", "h2/public_novel/all12"):
        retention[k] = rewired[k]
    delta, lost = h.scored_fractions(previous["retention"] if step else retention, retention)
    failures += ["retention/" + key for key in lost]
    if step and a.parent_kind == "H":
        group = "degree_changed_and_stable_all6"
        before = previous["degree"]["tiny16"]["groups"]["all"][group]["correct"]
        after = degree["tiny16"]["groups"]["all"][group]["correct"]
        if (before - after) * 100 > 16 * 5:
            failures.append("retention/H-tiny16")
    h.save(gate / "report.json", {**identity, "matrix": matrix, "matrix_comparisons": comparisons, "role": results,
           "degree": degree, "rewire": rewired, "retention": retention, "delta": delta, "failures": failures,
           "deployment": False, "finished_at": h.now()})
    print(f"gate_finished_at={h.now()} step={step} failures={failures}", flush=True)
    return failures


def main():
    a = parse_args()
    sys.path.insert(0, str(a.h_engine))
    import run_h_scene_gate as h
    h.require_hash(Path(__file__), a.script_sha)
    h.require_hash(a.h_engine / "h-lock.json", a.h_sha)
    h.require_hash(a.pack / "files.json", a.pack_sha)
    h.require_hash(h.G / "g-lock.json", h.G_LOCK)
    lock = h.read(h.G / "g-lock.json")
    root = Path("/root/autodl-tmp")
    a.a = root / "multihop-clean-20261201"
    a.role = root / "single-fact-role-course-20261202-v2"
    a.engine = root / "single-fact-role-engine-20261202-v1"
    a.c = root / "char-tools-continuation-20261202-pkg-v2"
    a.bridge = a.a / "course/bridge-v2"
    a.rewire = a.a / "course/open-degree-rewire-v1"
    a.matched = a.a / "course/matched-binding-ac"
    a.persona = Path("/root/runs/elementary-20m-runs/persona.json")
    a.degree = a.h_engine / "degree"
    a.lock_sha, a.scene_scope = a.h_sha, "role-expansion"
    hl = h.read(a.h_engine / "h-lock.json")
    pack = h.read(a.pack / "files.json")
    for folder, files in [(a.h_engine, hl["files"]), (a.degree, hl["degree_files"]), (h.G, lock["local_files"]),
                          (a.pack, pack["files"]), *[(getattr(a, k), v) for k, v in lock["external"].items()]]:
        for path, expected in files.items():
            h.require_hash(folder / path, expected)
    h.require_hash(a.persona, lock["persona_sha256"])
    parent = h.checked_parent(a, lock)
    if parent.get("hard_failures"):
        raise ValueError("retention failure for selected parent")
    specs = expanded_sources(lock["source_spec"])
    sources = [h.g.get_path(a, ref) for _, ref, _, _ in specs]
    hashes = {s[0]: h.digest(p) for s, p in zip(specs, sources)}
    if hashes["expanded"] != pack["files"]["train.jsonl"]:
        raise ValueError("expanded training file is not the audited source")
    reg = {"parent": parent, "deployment": False, "h_engine_lock": a.h_sha, "pack_lock": a.pack_sha,
           "script_sha256": a.script_sha, "batch": 120, "lr": 0.0001, "steps": a.steps, "gates": a.gates,
           "source_spec": specs, "source_sha256": hashes, "python_sha256": h.digest(Path(sys.executable))}
    if a.action == "preflight":
        print(json.dumps(reg), flush=True)
        return
    a.out.mkdir(parents=True, exist_ok=False)
    with h.exclusive(a.out):
        h.save(a.out / "inputs.json", reg)
        failures = score(a, h, lock, reg, 0, a.parent, {"checkpoint_sha256": a.parent_sha})
        if failures:
            raise ValueError("parent fails reference gates: " + repr(failures))
        sys.path.insert(0, str(a.engine))
        import g_role_trainer as trainer
        h.require_hash(Path(trainer.__file__), lock["local_files"]["g_role_trainer.py"])
        args = ["--init", a.parent, "--tools", a.a / "tools", "--persona", a.persona, "--replay", a.a / "replay/public-info-proof-v2.jsonl",
                "--tool-supplement", a.c / "supplement.jsonl", "--chat-replay-plan", a.engine, "--out-dir", a.out / "train",
                "--lr", ".0001", "--seed", 42, "--batch", 120, "--steps", a.steps, "--log-every", 250, "--save-every", 1000,
                "--weights", ",".join(str(row[2]) for row in specs), "--amp", "--device", "cuda"]
        for source in sources:
            args.extend(["--new", source])
        sys.argv = [str(trainer.__file__), *map(str, args)]
        with (a.out / "training.log").open("x", encoding="utf8", buffering=1) as log, redirect_stdout(log), redirect_stderr(log):
            trainer.main(checkpoint_gate=lambda step, model, rec: score(a, h, lock, reg, step, model, rec))
        run = h.read(a.out / "train/run.json")
        h.save(a.out / "result.json", {k: run.get(k) for k in ("deployment", "status", "steps_done", "checkpoint_sha256",
                                                               "gate_failures", "stopped_at", "finished_at")})


if __name__ == "__main__":
    main()
