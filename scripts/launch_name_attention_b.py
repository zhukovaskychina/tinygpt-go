"""Read the comparison lock and execute only arm B, in its own extracted directory."""
import argparse
import hashlib
import json
import math
import os
import shlex
import sys
from datetime import datetime
from pathlib import Path


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    group=ap.add_mutually_exclusive_group()
    group.add_argument("--print-command",action="store_true",help="offline preview, no model or job")
    group.add_argument("--verify-only",action="store_true",help="verify all GPU-side frozen files, no training")
    group.add_argument("--verify-result",action="store_true",help="verify a completed B result against A row counts")
    args=ap.parse_args()
    root=Path(__file__).resolve().parent
    lock=json.loads((root/"comparison.json").read_text(encoding="utf-8"))
    a=lock["a_2000"]
    expected=lock["expected_b"]
    command=[lock["interpreter"]["path"],"-u",str(root/"train_name_attention.py"),*lock["trainer_argv"],
             "--out-dir",str(root/"out")]
    if args.print_command:
        print(shlex.join(command))
        return
    shared=Path(lock["a_root"]).resolve()
    if root==shared or root.is_relative_to(shared):
        raise ValueError("place B outside the A work directory")
    if args.verify_result:
        record=json.loads((root/"out/run.json").read_text(encoding="utf-8"))
        if (record["status"]!="finished" or record["steps_done"]!=expected["steps"]
            or record["new_rows_consumed"]!=a["new_rows_consumed"] or
            record["effective_replay_epochs_by_cap"]!=a["effective_replay_epochs_by_cap"] or
            record["eligible_name_rows_per_source"]!=expected["eligible_name_rows_per_source"]
            or record["attention_alignment_weight"]!=expected["attention_alignment_weight"]
            or record["attention_alignment_head"]!=0 or record["attention_block_zero_based"]!=7
            or not (0<record["alignment_rows_consumed"]<=sum(a["new_rows_consumed"][:2]))
            or not math.isfinite(record["alignment_mean_nll_per_eligible_row"])
            or not math.isfinite(record["lm_mean_ce_per_all_rows"])
            or record["deployment"] or not record.get("finished_at") or
            sha(root/"out/candidate.json")!=record["checkpoint_sha256"]):
            raise ValueError("B terminal metadata/checkpoint differs from the frozen comparison contract")
        print(json.dumps({"steps":record["steps_done"],"new_rows_consumed":record["new_rows_consumed"],
                          "alignment_rows_consumed":record["alignment_rows_consumed"],
                          "checkpoint_sha256":record["checkpoint_sha256"]}))
        return
    print(f"preflight_started_at={datetime.now().astimezone().isoformat()} phase=shared-input-hashes",flush=True)
    if not (args.verify_only or not (root/"out").exists()):
        raise FileExistsError("B already has an output directory")
    for label,file in {"python":lock["interpreter"],**lock["shared_inputs"]}.items():
        if sha(Path(file["path"]))!=file["sha256"]:
            raise ValueError(f"frozen shared input changed: {label}")
    import numpy,torch
    if torch.__version__!=expected["torch_version"] or numpy.__version__!=expected["numpy_version"]:
        raise ValueError("PyTorch or numpy differs from A")
    print("preflight=passed shared_data_runtime_match_A=true",flush=True)
    print("command="+shlex.join(command),flush=True)
    if not args.verify_only:
        # Reading common model/tools is allowed; force imports not to write pyc in A.
        os.environ["PYTHONDONTWRITEBYTECODE"]="1"
        os.chdir(root)
        os.execv(command[0],command)


if __name__=="__main__":
    main()
