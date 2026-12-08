"""Certify a passing, nonzero R repair checkpoint for the prospective K stage."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
from types import SimpleNamespace

import eval_tool_repair_gate as r
import k_parent_and_names as k


RELEASE = "8279234c550f0dedf9a872e341ec3bf622616a1654873e4efb826ec2d95bf237"
TRAINER = "34d17ccef4844eb2aef8f348fe0e61650c31652ac0b93350ca2467d4986b22cf"
SCORER = "2bd6431e4daefd6408684ae0b6c9e4de21399d7fde349c390cb0ce5daa0dcbb4"
TOOL_LOCK = "865db4212be75ef43876e36d197d286969e483ec7ea73364a38b8320efa608df"
QUOTAS = {"expanded": 22, "mixed": 10, "role": 4, "hops2": 2, "partner": 2, "echo": 2, "replay": 54, "supplement": 24}
CAPS = {n: 14 if n == "chat" else 8 for n in ("math", "reasoning", "chat", "essay", "tools", "cot")}
GATES = (128, 512, 1024)


def check_trace(path, records, order, sizes, old_caps):
    k.require(set(order) == QUOTAS.keys() and len(order) == len(QUOTAS), "unexpected repair source roster")
    last = max(records)
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for step in range(1, last + 1):
            chunk = f.read(600)
            k.require(len(chunk) == 600, "truncated optimizer trace")
            digest.update(chunk)
            seen, caps = Counter(), Counter()
            for source_id, idx in struct.iter_unpack("<BI", chunk):
                k.require(source_id < len(order), "unknown sampled source")
                name = order[source_id]
                k.require(idx < sizes[name], "out-of-range sampled row")
                seen[name] += 1
                if name == "replay":
                    caps[old_caps[idx]] += 1
            k.require(seen == QUOTAS and caps == CAPS, "actual optimizer batch differs from frozen repair quotas")
            if step in records:
                rec = records[step]
                counts = {n: q * step for n, q in QUOTAS.items()}
                k.require(rec["ordered_draws_sha256"] == digest.hexdigest() and rec["source_rows_consumed"] == counts
                          and rec["effective_source_epochs"] == {n: c / sizes[n] for n, c in counts.items()}
                          and rec["total_tool_rows_consumed"] == step * 32 and rec["total_replay_rows_consumed"] == step * 78
                          and rec["old_cap_consumed"] == {n: q * step for n, q in CAPS.items()}
                          and sum(rec["supplement_rows_consumed_by_cell"].values()) == step * 24,
                          "snapshot exposure or rolling optimizer-trace digest differs")
        k.require(not f.read(1), "unexpected optimizer updates after recorded terminal step")


def check_repair_parent(a, h, lock):
    h.require_hash(Path(r.__file__), SCORER)
    h.require_hash(Path(k.__file__), r.K_HELPER)
    h.require_hash(a.parent, a.parent_sha)
    root = a.parent_run.parent.parent
    reg, training = h.read(root / "inputs.json"), h.read(root / "train/inputs.json")
    run, selected = h.read(a.parent_run), h.read(Path(str(a.parent) + ".meta.json"))
    last, step = run["steps_done"], selected["steps_done"]
    k.require(a.parent_run == root / "train/run.json" and last in GATES and step in GATES and step <= last
              and selected["checkpoint_sha256"] == a.parent_sha and h.timestamp(selected["selected_at"])
              and ((run["status"] == "finished" and last == 1024 and h.timestamp(run["finished_at"]) and not run["gate_failures"])
                   or (run["status"] == "gate-stopped" and h.timestamp(run["stopped_at"]) and run["gate_failures"])),
              "R selected step or source terminal record is invalid")
    k.require(reg["schema"] == "repaired-tools-v1" and reg["deployment"] is False and reg["init_sha256"] == r.I_MODEL
              and reg["source_locks"] == {"expanded": k.I_PACK, "mixed": k.MIX_PACK, "tool_repair": TOOL_LOCK, "g": h.G_LOCK}
              and reg["parent_run_sha256"] == r.I_RUN and reg["parent_report_sha256"] == r.I_REPORT
              and reg["release_sha256"] == RELEASE and reg["trainer_sha256"] == TRAINER and reg["evaluator_sha256"] == SCORER
              and reg["ordinary_trainer_sha256"] == lock["local_files"]["g_role_trainer.py"] and reg["replay_excluded"] == []
              and reg["new_quotas"] == {n: q for n, q in QUOTAS.items() if n not in ("supplement", "replay")}
              and (reg["steps"], reg["batch"], reg["lr"], reg["seed"], reg["replay_fraction"]) == (1024, 120, .00005, 42, .65)
              and tuple(reg["gates"]) == GATES and training["input_lock_sha256"] == h.digest(root / "inputs.json")
              and all(training[n] == v for n, v in reg.items()), "unregistered tool repair training")
    k.require(training["checkpoint_config"] == lock["model_config"] and training["device"] == "cuda"
              and training["amp_bfloat16"] is True and training["optimizer"] == "fresh Adam", "R config/optimizer changed")
    with a.parent.open("rb") as f:
        header = f.read(8192).decode("utf-8", errors="ignore")
    match = re.search(r'"config"\s*:\s*', header)
    k.require(match and json.JSONDecoder().raw_decode(header[match.end():])[0] == lock["model_config"],
              "R serialized architecture differs from ordinary 20M")
    result = h.read(root / "result.json")
    k.require(all(result[n] == run.get(n) for n in ("status", "deployment", "steps_done", "checkpoint_sha256",
              "gate_failures", "finished_at", "stopped_at")), "R controller and terminal sidecar disagree")
    sources = {"expanded": a.pack / "train.jsonl", "mixed": a.mix / "train.jsonl", "role": a.role / "train.jsonl",
               "hops2": a.a / "curriculum/train-hops2.jsonl", "partner": a.a / "partner/train.jsonl",
               "echo": a.c / "train-echo.jsonl", "replay": a.a / "replay/public-info-proof-v2.jsonl",
               "supplement": a.c / "supplement.jsonl"}
    k.require(reg["source_rows_sha256"] == {n: h.digest(p) for n, p in sources.items()}, "R source SHA mismatch")
    sizes = {}
    for n, path in sources.items():
        with path.open("rb") as f:
            sizes[n] = sum(1 for _ in f)
    k.require(sizes == training["source_rows"] and len(training["source_order"]) == len(sources), "R source sizes differ")
    with sources["replay"].open("rb") as f:
        caps = [json.loads(line)["capability"] for line in f]
    old = Path(reg["parent_run"]).parent.parent
    args = SimpleNamespace(out=root, parent=Path(reg["parent_weight"]), parent_run=Path(reg["parent_run"]),
                           init_sha=r.I_MODEL, a=a.a, h_engine=a.h, role_expansion=a.pack, mixed=a.mix,
                           expansion_sha=k.I_PACK, persona=a.persona, eval_batch=32)
    ra, _, _, _ = r.context(args)
    refs = {name: val["matrix"] for name, val in lock["six_references"].items()}
    refs["G6k"] = h.read(old / "evaluations/step-0/report.json")["matrix"]
    records, reports = {}, {}
    for n in (0, *(p for p in GATES if p <= last)):
        gate = root / f"evaluations/step-{n}"
        report = h.read(gate / "report.json")
        ra.eval_batch = report["eval_batch"]
        model = args.parent if n == 0 else root / "train" / ("candidate.json" if n == 1024 else f"candidate.step{n}.json")
        if n:
            rec = h.read(Path(str(model) + ".meta.json"))
            k.require(rec["steps_done"] == n and all(rec.get(key) == value for key, value in training.items())
                      and h.timestamp(rec["selected_at"]) and rec["deployment"] is False, "R snapshot lineage mismatch")
            if n == last:
                k.require(rec == run, "R final sidecar differs from run")
            if n == step:
                k.require(rec == selected, "R supplied snapshot does not match its original record")
            records[n] = rec
        weight = records[n]["checkpoint_sha256"] if n else r.I_MODEL
        h.require_hash(model, weight)
        k.require(report["schema"] == "repaired-tools-v1" and report["step"] == n and report["checkpoint_sha256"] == weight
                  and report["init_sha256"] == r.I_MODEL and report["gate_code_sha256"] == SCORER
                  and report["helper_sha256"] == r.K_HELPER and report["deployment"] is False
                  and h.timestamp(report["finished_at"]), "R score identity differs")
        rebuilt = r.collect(ra, h, gate, model, weight)
        zero = reports[0] if n else rebuilt
        verdict = r.decision(h, refs, zero["retention"], rebuilt, reports[0]["hard_failures"] if n else r.KNOWN)
        k.require(all(report[key] == val for key, val in {**rebuilt, **verdict}.items())
                  and report["candidate_eligible"] == bool(n and not verdict["hard_failures"]),
                  "R published scores or gate verdict differ from actual generation")
        if n == 0:
            k.require(set(report["hard_failures"]) == r.KNOWN and report["step_zero_report_sha256"] is None,
                      "R baseline did not reproduce exact I defects")
        else:
            h.require_hash(root / "evaluations/step-0/report.json", report["step_zero_report_sha256"])
        reports[n] = report
    k.require(reports[step]["candidate_eligible"] and reports[last]["hard_failures"] == run["gate_failures"],
              "selected R checkpoint failed the registered retention gates")
    check_trace(root / "train/ordered-draws.bin", records, training["source_order"], sizes, caps)
    return {"kind": "R", "path": str(a.parent), "checkpoint_sha256": a.parent_sha, "step": step,
            "sidecar_sha256": h.digest(Path(str(a.parent) + ".meta.json")), "run_path": str(a.parent_run),
            "run_sha256": h.digest(a.parent_run), "terminal_step": last, "status": run["status"],
            "terminal_at": run.get("stopped_at") or run["finished_at"], "gate_report_sha256": h.digest(root / f"evaluations/step-{step}/report.json"),
            "parent_input_lock": h.digest(root / "inputs.json"), "source_parent": r.I_MODEL,
            "ordered_draws_sha256": records[step]["ordered_draws_sha256"], "hard_failures": []}
