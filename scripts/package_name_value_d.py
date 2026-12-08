"""Freeze D from the observed B command, real B terminal record and a locally reproduced draw trace."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import lzma
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile


ROOT=Path(__file__).resolve().parents[1]
B=ROOT/"out/attention-b-2k-launch-20261202-v1"
REAL=ROOT/"out/reasoning-expansion/clean-goal-20261201/attention-2k-final"
B_ROOT="/root/autodl-tmp/name-attention-b-2k-20261202-v1"
D_ROOT="/root/autodl-tmp/name-value-d-2k-20261202-v1"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--cpu-python",required=True)
    a=ap.parse_args()
    meta_bytes=(REAL/"out/candidate.json.meta.json").read_bytes()
    ref=json.loads(meta_bytes)
    log=(REAL/"train.log").read_bytes()
    b_contract=json.loads((B/"comparison.json").read_bytes())
    if (digest(meta_bytes)!="32049de10b7b2a751fbf1e87781483da79ede43ae937fd94c30d9cb7fa888a6f" or
        ref["checkpoint_sha256"]!="2b8ce0bde79ba4bf74b7f4b56e5c1dffadf8f469cfabe9201e9d28c91f7ec7ed" or
        digest(log)!="72d72f3c400602df8492fa406640effd966f8cd0687d269fd41c5cb6b03acba8"):
        raise ValueError("expected the completed B experiment")
    [line]=[s for s in log.decode().splitlines() if s.startswith("command=")]
    cmd=shlex.split(line.removeprefix("command="))
    if (cmd[:3]!=[b_contract["interpreter"]["path"],"-u",B_ROOT+"/train_name_attention.py"] or
            cmd[3:-2]!=b_contract["trainer_argv"] or cmd[-2:]!=["--out-dir",B_ROOT+"/out"]):
        raise ValueError("B executed a different command from its lock")
    b_argv=cmd[3:-2]
    def check(cmd):
        run=subprocess.run(cmd,cwd=ROOT,capture_output=True,encoding="utf8",
                           env={**os.environ,"OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1","PYTHONUTF8":"1"})
        if run.returncode:
            raise ValueError(run.stderr or run.stdout)
        return run
    with ThreadPoolExecutor(max_workers=2) as pool:
        draws_job=pool.submit(check,[sys.executable,"scripts/verify_name_attention_b_draws.py",str(B)])
        zero_job=pool.submit(check,[a.cpu_python,"-m","unittest","discover","-s","scripts","-p","test_name_value_identity.py","-v"])
        draws=json.loads(draws_job.result().stdout)
        zero=zero_job.result()
    if draws!=json.loads((B/"local-sampling-check.json").read_bytes()) or draws["new_rows_consumed"]!=ref["new_rows_consumed"]:
        raise ValueError("B sampler trace does not reproduce")
    shared={k:ref["inputs"][k] for k in b_contract["shared_inputs"]}
    if shared!=b_contract["shared_inputs"]:
        raise ValueError("actual B inputs disagree")
    local={"trainer":"train_binding_course.py","attention_objective":"name_attention_objective.py",
           "attention_entry":"train_name_attention.py","value_objective":"name_value_identity.py","value_entry":"train_name_value.py"}
    bundle={name:(ROOT/"scripts"/name).read_bytes() for name in (*local.values(),"launch_name_value_d.py","run_name_value_d.sh")}
    for k in ("trainer","attention_objective","attention_entry"):
        if digest(bundle[local[k]])!=ref["inputs"][k]["sha256"]:
            raise ValueError(f"D ordinary training code differs from actual B: {k}")
    fields=("steps","steps_done","seed","lr","batch","amp","optimizer","device","torch_version","numpy_version",
            "log_every","save_every","token_budget","attention_budget","max_seq","new_fraction","replay_fraction",
            "replay_rows_per_cap_per_update","replay_excluded_capabilities","attention_alignment_weight",
            "attention_alignment_layer","attention_alignment_head","attention_block_zero_based","new_rows","source_weights",
            "replay_rows","replay_counts","new_rows_consumed","effective_new_epochs","effective_replay_epochs_by_cap",
            "eligible_name_rows_per_source","eligible_by_task","alignment_rows_consumed","alignment_characters_consumed",
            "checkpoint_config","deployment","status")
    lock={"schema":"B-versus-D-single-value-term-v1","b_root":B_ROOT,"d_root":D_ROOT,
          "b_argv":b_argv,"shared":shared,"interpreter":b_contract["interpreter"],"local_training":local,
          "b_evidence":{"terminal_B":{"path":B_ROOT+"/out/candidate.json.meta.json","sha256":digest(meta_bytes)},
                        "weights_B":{"path":B_ROOT+"/out/candidate.json","sha256":ref["checkpoint_sha256"]}},
          "b_archived_train_log_sha256":digest(log),"matched_b_fields":{k:ref[k] for k in fields},
          "expected_draws":{"steps":2000,"new_rows_consumed":ref["new_rows_consumed"],
                            "replay_draws_by_cap":{k:16000 for k in ref["replay_counts"]},
                            "row_sequence_sha256":draws["row_sequence_sha256"]},
          "D_only_change":"value_identity_weight=0.25; LM=1 and QK=0.5 at existing block 7/head 0",
          "zero_test_sha256":digest((ROOT/"scripts/test_name_value_identity.py").read_bytes()),
          "notes":"B did not log its full draws. Its archived exact sampler deterministically reproduces them; D records live returned rows and validates all counts and ordered SHA."}
    bundle["d-lock.json"]=(json.dumps(lock,ensure_ascii=False,indent=2)+"\n").encode()
    bundle["local-zero-validation.txt"]=(zero.stdout+zero.stderr).encode()
    bundle["package.sha256"]="".join(f"{digest(b)}  {n}\n" for n,b in sorted(bundle.items())).encode()
    a.out.mkdir(parents=True,exist_ok=False)
    for n,b in bundle.items():
        (a.out/n).write_bytes(b)
    cache=io.BytesIO()
    with tarfile.open(fileobj=cache,mode="w",format=tarfile.USTAR_FORMAT) as t:
        for n,b in sorted(bundle.items()):
            entry=tarfile.TarInfo(n);entry.size=len(b);entry.mode=0o755 if n.endswith(".sh") else 0o644
            t.addfile(entry,io.BytesIO(b))
    archive=a.out/"name-value-d-2k.tar.xz"
    packed=lzma.compress(cache.getvalue(),preset=6)
    archive.write_bytes(packed)
    with tarfile.open(archive) as t:
        if {f.name:t.extractfile(f).read() for f in t.getmembers()}!=bundle:
            raise ValueError("D tar.xz roundtrip failed")
    (a.out/(archive.name+".sha256")).write_text(f"{digest(packed)}  {archive.name}\n",encoding="ascii",newline="\n")
    print(json.dumps({"archive":str(archive),"sha256":digest(packed),"lock_sha256":digest(bundle["d-lock.json"]),
                      "runtime_draw_sha256":draws["row_sequence_sha256"]}))


if __name__=="__main__":
    main()
