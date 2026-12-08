"""Select one completed source checkpoint against the predeclared open role/rewire panels."""
import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def score(folder, score_name="summary.json", raw_name="raw.jsonl"):
    summary = read(folder/score_name)
    if sha(folder/raw_name) != summary["raw_sha256"]:
        raise ValueError(f"raw score changed: {folder}")
    return summary


def correct(fraction, n):
    if fraction["n"] != n or not 0 <= fraction["correct"] <= n:
        raise ValueError(f"unexpected denominator or score {fraction}")
    return fraction["correct"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("c","e","f","course","out"):
        parser.add_argument("--"+k,type=Path,required=True)
    args = parser.parse_args()
    records = []
    for arm,run,step in (("C",args.c,2000),("E",args.e,2000),("F",args.f,2000),
                         ("E",args.e,6000),("F",args.f,6000)):
        name = f"{arm}{step//1000}k"
        parent = run/"train/run.json"
        training = read(parent)
        if training["status"] != "finished" or not training.get("finished_at"):
            raise ValueError(f"source training is incomplete for {name}")
        ckpt = run/"train"/("candidate.json" if step == 6000 else "candidate.step2000.json")
        meta = read(Path(str(ckpt)+".meta.json"))
        h = sha(ckpt)
        if meta["steps_done"] != step or h != meta["checkpoint_sha256"]:
            raise ValueError(f"checkpoint disagrees with sidecar: {ckpt}")
        gate = (args.e/"evaluations/step-0" if arm == "C" else run/"evaluations"/f"step-{step}")
        report = read(gate/"report.json")
        if report["checkpoint_sha256"] != h:
            raise ValueError("six-capability panel evaluated a different checkpoint")
        course = args.course/"ancestor-baselines"/name
        matched = run/"progress-evals/matched-2000" if arm == "C" else run/"transfer"/f"matched-{step}"
        rewire = args.course/"C2k-independent-rewire" if arm == "C" else run/"transfer"/f"rewire-{step}"
        if (read(course/"inputs.json")["model_sha256"] != h or read(matched/"inputs.json")["sha256"]["model"] != h
                or read(rewire/"inputs.json")["model"] != h):
            raise ValueError("one of the transfer panels evaluated a different checkpoint")
        plain = score(course,"dev-novel.summary.json","dev-novel.raw.jsonl")
        role = score(matched)["views"]["public_novel"]["roles"]["copy"]["strict_exact_and_stop"]
        graph = score(rewire)["strict_groups"]["h2/public_novel/all12"]
        retained = report["bridge"]["dev"]["one"]["groups"]["roles_base_rewrite_rename"]
        quantities = [correct(plain["whole_entity_pairs"]["role-all8"],120),
                      correct(plain["controlled_minimal_pairs"]["same-fact-both-roles"]["both_strict"],480),
                      correct(graph,120), correct(retained,100), correct(role,100)]
        records.append({"name":name, "checkpoint":str(ckpt), "sha256":h, "original_run":str(parent),
                        "original_run_sha256":sha(parent),"selected_at":meta["selected_at"],
                        "six":{k:v["cases_correct"] for k,v in report["matrix"].items()},
                        "failures":report["failures"], "quantities":quantities,
                        "panels":{str(p):sha(p) for p in (gate/"report.json",course/"dev-novel.summary.json",
                                                           matched/"summary.json",rewire/"summary.json")}})
    eligible = sorted((r for r in records if not r["failures"]),key=lambda r:r["selected_at"])
    if not eligible:
        raise ValueError("no checkpoint passed the old-capability gate")
    selected = max(eligible,key=lambda r:r["quantities"])
    result = {"keys":["novel-role-all8/120","novel-both-roles/480","novel-rewire-all12/120",
                      "bridge-positional-both-three-views/100","matched-novel-copy/100"],
              "records":records,"selected":selected["name"],"scope":"research initialization; deployment=false",
              "script_sha256":sha(Path(__file__))}
    pending = args.out.with_name(args.out.name+".partial")
    with pending.open("x",encoding="utf-8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    args.out.hardlink_to(pending)
    pending.unlink()
    print(json.dumps(result,ensure_ascii=False))


if __name__ == "__main__":
    main()
