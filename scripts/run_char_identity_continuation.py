"""Run and monitor the frozen char-identity continuation against previously opened diagnostics."""
import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


BUNDLE = Path(__file__).resolve().parent
CHAR_STAGES = ("echo", "copy", "identity", "index")
OLD_NEW = ("curriculum/train-binding.jsonl", "partner/train.jsonl",
           "curriculum/train-hops1.jsonl", "curriculum/train-hops2.jsonl")
ABILITIES = ("math", "reasoning", "chat", "essay", "tools", "cot")
TRAINER = "course/scripts/train_binding_course.py"


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def require_hash(path, expected):
    actual = digest(path)
    if actual != expected:
        raise ValueError(f"SHA256 mismatch for {path}: expected {expected}, saw {actual}")


def validate_model(path, expected, lock, final_steps=None):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("supply an independently verified SHA256")
    sidecar = Path(str(path) + ".meta.json")
    m = read(sidecar)
    if (m["checkpoint_sha256"] != expected or m["deployment"] is not False or
            m.get("status") != "finished" or not m.get("finished_at") or m["steps_done"] != m["steps"] or
            (final_steps is not None and m["steps_done"] != final_steps)):
        raise ValueError("expected completed experimental checkpoint and matching sidecar digest")
    if (m["checkpoint_config"] != lock["model_config"] or
            m["inputs"]["trainer"]["sha256"] != lock["a"][TRAINER]):
        raise ValueError("checkpoint has different topology or trainer provenance")
    require_hash(path, expected)
    # JSON exporters place config before the long weights array. Check actual serialized topology.
    with path.open("rb") as f:
        head = f.read(8192).decode("utf-8", errors="ignore")
    key = re.search(r'"config"\s*:\s*', head)
    if not key or json.JSONDecoder().raw_decode(head[key.end():])[0] != lock["model_config"]:
        raise ValueError("checkpoint topology differs from ordinary 20M format")
    return {"model": str(path), "sha256": expected, "sidecar_sha256": digest(sidecar),
            "steps_done": m["steps_done"], "finished_at": m["finished_at"]}


def preflight(args):
    lock = read(BUNDLE / "lock.json")
    for key, base in (("a", args.a), ("char", args.char), ("legacy", args.legacy), ("bundle", BUNDLE)):
        for rel, expected in lock[key].items():
            require_hash(base / rel, expected)
    require_hash(args.persona, lock["persona_sha256"])
    if read(args.persona) != read(args.char / "persona.json") or read(args.persona) != read(args.legacy / "persona.json"):
        raise ValueError("persona contents differ across protocols")
    if not os.access(args.legacy / "strict-labels", os.X_OK):
        raise ValueError("legacy Go parser is not executable")
    init = validate_model(args.init, args.expected_sha.lower(), lock)
    if (args.replay is None) != (args.replay_sha is None):
        raise ValueError("supply both --replay and --replay-sha to select a different replay file")
    args.replay = args.replay or args.a / "replay/replay.jsonl"
    replay_sha = (args.replay_sha or lock["a"]["replay/replay.jsonl"]).lower()
    require_hash(args.replay, replay_sha)
    with args.replay.open("rb") as f:
        counts = dict(Counter(json.loads(line)["capability"] for line in f))
    if set(counts) != set(ABILITIES):
        raise ValueError("replay must contain all six capability buckets")
    return lock, {"a": str(args.a), "char": str(args.char), "legacy": str(args.legacy),
                  "persona": str(args.persona), "init": init, "bundle": str(BUNDLE),
                  "replay":{"path":str(args.replay),"sha256":replay_sha,"rows_by_capability":counts},
                  "lock_sha256": digest(BUNDLE / "lock.json"), "deployment": False,
                  "orchestrator_sha256": digest(Path(__file__)), "python_sha256": digest(Path(sys.executable))}


def training(args):
    cmd = [args.a / TRAINER, "--init", args.init, "--tools", args.a / "tools", "--persona", args.persona]
    for path in [*(BUNDLE / f"train-{s}.jsonl" for s in CHAR_STAGES), *(args.a / f for f in OLD_NEW)]:
        cmd.extend(["--new", path])
    return cmd + ["--weights", "45,25,5,5,8,6,2,4", "--replay", args.replay,
                  "--out-dir", args.out / "train", "--batch", "120", "--steps", "10000", "--lr", "0.0001",
                  "--seed", "42", "--log-every", "250", "--save-every", "1000", "--device", "cuda", "--amp"]


def eval_jobs(args, model):
    a, ch, lg = args.a, args.char, args.legacy
    common = ["--model", model, "--tools", a / "tools", "--persona", args.persona, "--device", "cuda", "--batch-size", "32"]
    for split in ("dev", "fit"):
        yield "char-" + split, [ch / "eval_char_identity_course.py", "--model", model, "--tools", a / "tools",
            "--persona", ch / "persona.json", "--pack", ch / "pack", "--audit", ch / "audit.json",
            "--split", split, "--seed", "2026120202", "--scenes-per-stratum", "40",
            "--frozen-draw", ch / "frozen-draw.json", "--device", "cuda", "--batch-size", "32", "--tokens", "32",
            "--out", "{out}"], ["summary.json", "raw.jsonl"]
    yield "original-train-fit", [a / "course/fit-tools/eval_mixed_train_fit.py", "eval", *common,
        "--selection", a / "course/fit-cases", "--tokens", "32", "--out", "{out}"], [
        f"{st}.{name}" for st in ("binding","hops1","hops2","partner") for name in ("summary.json","raw.jsonl")]
    for label, checkpoint in (("six-init", args.init), ("six-final", model)):
        yield label, [a / "scripts/eval_multihop_matrix.py", "eval", "--model", checkpoint,
            "--persona", args.persona, "--cases", a / "matrix/cases.jsonl", "--device", "cuda", "--batch-size", "8",
            "--out", "{out}"], ["summary.json","raw.jsonl"]
    yield "partner", [a / "course/verified/eval_partner_retrieval.py", "eval", *common,
        "--selection", a / "partner-eval", "--tokens", "32", "--out", "{out}"], [
        f"{split}.{name}" for split in ("dev","holdout") for name in ("summary.json","raw.jsonl")]
    for label, pack, path in (("hard-held","binding","diagnostics/holdout-pool.jsonl"),
                              ("hard-trainpool","binding","diagnostics/train-pool.jsonl"),
                              ("paired-held","paired","data/eval-holdout.jsonl"),
                              ("paired-pool","paired","data/eval-seen.jsonl")):
        yield label, [a / "course/verified/eval_binding_multihop.py", *common, "--cases", a / path,
            "--pack", pack, "--tokens", "64", "--out", "{out}"], ["summary.json","raw.jsonl"]
    yield "legacy", [lg / "eval_legacy_size_info.py", "{out}", args.init, model,
                     "--packet", lg, "--device", "cuda", "--batch-size", "16"], [
        "delta_percentage_points.json", "m0.jsonl", "m1.jsonl", "m0.summary.json", "m1.summary.json"]


def invoke(cmd, log):
    print(f"{now()} log={log}", flush=True)
    with log.open("x", encoding="utf-8") as f:
        subprocess.run([sys.executable, "-u", *map(str, cmd)], stdout=f, stderr=subprocess.STDOUT, check=True)


def matrix_gate(baseline, candidate):
    changes = {}
    for k in ABILITIES:
        x, y = baseline[k], candidate[k]
        if x["cases"] != y["cases"] or x["cases"] < 100:
            raise ValueError(f"invalid matched six-capability sample for {k}")
        changes[k] = 100 * (y["cases_correct"] - x["cases_correct"]) / x["cases"]
    return {"delta_percentage_points": changes, "regressions_over_five_points": [k for k,v in changes.items() if v < -5]}


@contextmanager
def exclusive(out):
    # Linux training host. Kernel releases the lock even after an abrupt worker exit.
    import fcntl
    with (out / ".runner.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def evaluate(args, lock, registry):
    init = registry["init"]
    candidate = args.out / "train/candidate.json"
    trained = read(args.out / "train/run.json")
    final = validate_model(candidate, trained["checkpoint_sha256"], lock, final_steps=10000)
    if trained["inputs"]["init"]["sha256"] != init["sha256"] or trained["checkpoint_sha256"] != final["sha256"]:
        raise ValueError("candidate initializer disagrees with the frozen continuation")
    if (trained["inputs"]["replay"]["sha256"] != registry["replay"]["sha256"] or
            trained["replay_counts"] != registry["replay"]["rows_by_capability"] or
            trained["replay_rows_per_cap_per_update"] != 8):
        raise ValueError("candidate has different replay data or accounting")
    scores = {}
    for name, cmd, outputs in eval_jobs(args, candidate):
        phase = args.out / "eval" / name
        phase.mkdir(parents=True, exist_ok=True)
        completion = phase / "completed.json"
        if completion.is_file():
            stamp = read(completion)
            if stamp["model_sha256"] != final["sha256"]:
                raise ValueError(f"{name} evaluated another candidate")
            for rel, h in stamp["files"].items():
                require_hash(phase / stamp["attempt"] / rel, h)
        else:
            nr = 1 + len(list(phase.glob("*.log")))
            attempt = phase / f"attempt-{nr}"
            logfile = phase / f"{nr}.log"
            save(args.out / "state.json", {"status":"evaluating","stage":name,"pid":os.getpid(),"log":str(logfile),"updated_at":now()})
            invoke([attempt if v == "{out}" else v for v in cmd], logfile)
            hashes = {rel:digest(attempt/rel) for rel in outputs}
            stamp = {"model_sha256":final["sha256"], "attempt":attempt.name, "files":hashes, "finished_at":now()}
            save(completion, stamp)
        scores[name] = phase / stamp["attempt"]
    matrix = read(scores["six-final"]/"summary.json")
    summary = {"deployment":False, "model":final, "init":init,
               "training_accounting":{k:trained[k] for k in ("source_weights","new_rows","new_rows_consumed",
                   "effective_new_epochs","replay_rows_per_cap_per_update","replay_counts","effective_replay_epochs_by_cap")},
               "six_vs_init":matrix_gate(read(scores["six-init"]/"summary.json"), matrix),
               "six_vs_run1":matrix_gate(read(args.a/"raw/matrix-run1/summary.json"), matrix),
               "opened_diagnostic_outputs":{k:str(v) for k,v in scores.items()}}
    save(args.out / "evaluation.json", summary)


def monitor(out, follow):
    while True:
        path = out / "state.json"
        state = read(path) if path.is_file() else {"status":"waiting_for_run"}
        print(json.dumps(state, ensure_ascii=False), flush=True)
        if state.get("pid") and state["status"] in {"evaluating","training"}:
            try:
                os.kill(state["pid"], 0)
            except ProcessLookupError:
                print("runner exited before writing a terminal state", flush=True)
                return 2
        if state.get("log"):
            log = Path(state["log"])
            if log.exists() and log.stat().st_size:
                with log.open("rb") as f:
                    f.seek(max(0, log.stat().st_size - 4096))
                    print(f.read().decode("utf-8", errors="replace").splitlines()[-1], flush=True)
        if not follow or state["status"] in {"finished","failed"}:
            return 1 if state["status"] == "failed" else 0
        time.sleep(30)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    for mode in ("preflight", "launch", "evaluate"):
        s = sub.add_parser(mode)
        for k in ("a", "char", "legacy", "init", "out"):
            s.add_argument("--"+k, type=lambda v:Path(v).resolve(), required=True)
        s.add_argument("--expected-sha", required=True)
        s.add_argument("--replay", type=lambda v:Path(v).resolve())
        s.add_argument("--replay-sha")
        s.add_argument("--persona",type=lambda v:Path(v).resolve(),default=Path("/root/runs/elementary-20m-runs/persona.json"))
    for mode in ("status","watch"):
        sub.add_parser(mode).add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.action in {"status","watch"}:
        return monitor(args.out, args.action == "watch")
    print(f"started_at={now()} phase=preflight", flush=True)
    lock, registry = preflight(args)
    if args.action == "preflight":
        print(json.dumps(registry, ensure_ascii=False)); return 0
    if args.action == "launch":
        args.out.mkdir(parents=True, exist_ok=False)
    with exclusive(args.out):
        if args.action == "launch":
            save(args.out/"inputs.json", registry)
        elif read(args.out/"inputs.json") != registry:
            raise ValueError("resume inputs differ from original inputs")
        try:
            if args.action == "launch":
                log = args.out / "training.log"
                save(args.out/"state.json",{"status":"training","pid":os.getpid(),"log":str(log),"updated_at":now()})
                invoke(training(args), log)
            evaluate(args, lock, registry)
        except BaseException as exc:
            path = args.out/"state.json"
            state = read(path) if path.exists() else {}
            save(path,dict(state,status="failed",error=repr(exc),finished_at=now()))
            raise
        save(args.out/"state.json", {"status":"finished","finished_at":now()})
    print(f"finished_at={now()}",flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
