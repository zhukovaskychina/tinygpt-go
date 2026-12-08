"""Run the handoff's clean two-hop expansion probe on the GPU after a full-pack audit."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import random
import signal
import subprocess
import sys


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stamp():
    return datetime.now().astimezone().isoformat()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("data", "tools", "init", "persona", "matrix", "audit", "alignment", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    started = stamp()
    print(f"started_at={started} stage=verify", flush=True)
    manifest = json.loads((a.data / "manifest.json").read_text())
    audit = json.loads(a.audit.read_text())
    align = json.loads(a.alignment.read_text())
    if (not audit["passed"] or not align["passed"] or audit["violations"]
            or any(s["violations"] for s in audit["files"].values())
            or any(audit["actual_name_exposure"].values()) or align["issues"]):
        raise ValueError("audit rejected data")
    sources = [a.init, a.persona, a.matrix, a.audit, a.alignment, a.tools / "torch_gpt.py",
               a.tools / "torch_train_grouped.py", Path(sys.executable), Path(__file__), a.data / "manifest.json"]
    hashes = {str(path): digest(path) for path in sources}
    for split, name in (("train", "train.jsonl"), ("seen", "eval-seen.jsonl"), ("holdout", "eval-holdout.jsonl")):
        sha = digest(a.data / name)
        if sha != manifest["file_hashes"][name] or sha != audit["files"][split]["sha256"]:
            raise ValueError(f"data differs from audited file: {name}")
        hashes[str(a.data / name)] = sha
    if manifest["counts"] != {"train": 500000, "eval_seen": 4000, "eval_holdout": 4000}:
        raise ValueError("not the requested clean expansion pack")
    if hashes[str(a.init)] != "6344819a97991db3cb12dcb5ad3b5a594c764c83c2c730203e0e4a43d533d6f0":
        raise ValueError("initial checkpoint differs from the handoff baseline")
    fit = a.out / "fit.jsonl"
    pairs = set(random.Random(20261201).sample(range(250000), 2000))
    with (a.data / "train.jsonl").open("rb") as rows, fit.open("xb") as target:
        for i, line in enumerate(rows):
            if i // 2 in pairs:
                if i % 2 == 0:
                    group = json.loads(line)["group"]
                elif json.loads(line)["group"] != group:
                    raise ValueError("fit sampling requires adjacent paired rows")
                target.write(line)
    hashes[str(fit)] = digest(fit)
    checkpoint = a.out / "probe.json"
    cmd = [sys.executable, "-u", str(a.tools / "torch_train_grouped.py"),
           "--init", str(a.init), "--data", str(a.data / "train.jsonl"),
           "--out", str(checkpoint), "--persona", str(a.persona), "--steps", "10000",
           "--batch", "32", "--group-batch", "16", "--rows-per-group", "2",
           "--group-length-buckets", "8", "--attention-budget", "5e7", "--lr", "0.0003",
           "--seed", "42", "--max-seq", "768", "--log-every", "500", "--save-every", "2000",
           "--device", "cuda", "--amp"]
    record = {"started_at": started, "deployment": False, "argv": cmd, "inputs": hashes,
              "data_rows": 500000, "batch": 32, "steps": 10000, "epochs": 0.64, "seed": 42,
              "lr": 0.0003, "replay": 0, "excluded": "all six abilities for the isolated random-init mechanism probe"}
    (a.out / "input-lock.json").write_text(json.dumps(record, indent=2))
    print("stage=train frozen_inputs_verified=true", flush=True)
    proc = subprocess.Popen(cmd)
    def stop(signum, frame):
        proc.terminate()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    code = proc.wait()
    if code:
        saved = list(a.out.glob("probe.json.step*.json"))
        record.update(stopped_at=stamp(), returncode=code,
                      latest_checkpoint=max((int(x.name.split(".step")[1].split(".")[0]) for x in saved), default=0))
        (a.out / "stopped.json").write_text(json.dumps(record, indent=2))
        print(f"finished_at={record['stopped_at']}", flush=True)
        return 1
    meta = Path(str(checkpoint) + ".meta.json")
    values = json.loads(meta.read_text())
    record.update(values)
    record.update(sha256=digest(checkpoint), series="rules", description="Clean 2-hop answer probe, 250k paired scenes")
    meta.write_text(json.dumps(record, indent=2))
    print(f"finished_at={values['finished_at']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
