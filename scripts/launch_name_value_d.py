"""Launch and verify a B-matched D arm, recording the ordered optimizer draws without changing selection."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import shlex
import struct
import sys


def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def stamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")


class DrawAudit:
    def __init__(self,real):
        self.real=real
        self.digest=hashlib.sha256()
        self.steps=0
        self.totals=[0]*4
        self.replay=Counter()
        self.cap_by_index=None

    def __call__(self,rng,sources,weights,replay,batch):
        picks,counts=self.real(rng,sources,weights,replay,batch)
        lookup={source:i for i,source in enumerate([*sources,replay])}
        if self.cap_by_index is None:
            self.cap_by_index={i:k for k,items in replay.by_cap.items() for i in items}
        for s,i in picks:
            self.digest.update(struct.pack("<BI",lookup[s],i))
            if s is replay:
                self.replay[self.cap_by_index[i]]+=1
        self.steps+=1
        self.totals=[x+y for x,y in zip(self.totals,counts,strict=True)]
        return picks,counts

    def snapshot(self):
        return {"steps":self.steps,"new_rows_consumed":self.totals,"replay_draws_by_cap":dict(self.replay),
                "row_sequence_sha256":self.digest.hexdigest()}


def verify(root,lock):
    out=root/"out"
    result=json.loads((out/"run.json").read_bytes())
    meta=json.loads((out/"candidate.json.meta.json").read_bytes())
    draws=json.loads((root/"draws.json").read_bytes())
    if draws!=lock["expected_draws"] or result!=meta:
        raise ValueError("D ordered draws or terminal sidecars differ")
    for k,v in lock["matched_b_fields"].items():
        if result.get(k)!=v:
            raise ValueError(f"D/B metadata mismatch {k}")
    expected_hashes={**{k:v["sha256"] for k,v in lock["shared"].items()},
                     **{k:sha(root/n) for k,n in lock["local_training"].items()}}
    if {k:v["sha256"] for k,v in result["inputs"].items()}!=expected_hashes:
        raise ValueError("actual training inputs differ from lock")
    for k,v in {"value_identity_weight":.25,"lm_weight":1,"value_rows_consumed":result["alignment_rows_consumed"],
                "value_characters_consumed":result["alignment_characters_consumed"]}.items():
        if result.get(k)!=v:
            raise ValueError("D value supervision count or coefficient mismatch: "+k)
    if (result["value_character_mentions_consumed"]<result["value_characters_consumed"] or
            not all(math.isfinite(result[k]) for k in ("final_loss","value_mean_full_vocab_ce_per_eligible_row",
                    "alignment_mean_nll_per_eligible_row","lm_mean_ce_per_all_rows")) or
            not result.get("finished_at") or result["checkpoint_sha256"]!=sha(out/"candidate.json")):
        raise ValueError("D final loss, timestamp or checkpoint mismatch")
    return {"verified_at":stamp(),"checkpoint_sha256":result["checkpoint_sha256"],"draws":draws,
            "value_rows_consumed":result["value_rows_consumed"],"value_character_mentions_consumed":result["value_character_mentions_consumed"],
            "value_mean_ce":result["value_mean_full_vocab_ce_per_eligible_row"],"lm_mean_ce":result["lm_mean_ce_per_all_rows"],
            "alignment_mean_nll":result["alignment_mean_nll_per_eligible_row"],"finished_at":result["finished_at"]}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    m=ap.add_mutually_exclusive_group()
    m.add_argument("--print-command",action="store_true")
    m.add_argument("--verify-only",action="store_true")
    m.add_argument("--verify-result",action="store_true")
    a=ap.parse_args()
    root=Path(__file__).resolve().parent
    lock=json.loads((root/"d-lock.json").read_bytes())
    argv=[str(root/"train_name_value.py"),*lock["b_argv"],"--value-identity-weight","0.25","--lm-weight","1","--out-dir",str(root/"out")]
    if a.print_command:
        print(shlex.join([lock["interpreter"]["path"],"-u",*argv]))
        return
    if root!=Path(lock["d_root"]) or root.parent!=Path(lock["b_root"]).parent or root==Path(lock["b_root"]):
        raise ValueError("expected a fresh sibling of B at "+lock["d_root"])
    if a.verify_result:
        print(json.dumps(verify(root,lock)),flush=True)
        return
    if (root/"out").exists() and not a.verify_only:
        raise FileExistsError("existing D output; refusing to replace a checkpoint")
    print(f"preflight_started_at={stamp()} phase=hash-inputs-and-B",flush=True)
    for k,rec in {**lock["shared"],**lock["b_evidence"],"python":lock["interpreter"]}.items():
        if sha(rec["path"])!=rec["sha256"]:
            raise ValueError("input hash mismatch: "+k)
    import numpy,torch
    actual=lock["matched_b_fields"]
    if torch.__version__!=actual["torch_version"] or numpy.__version__!=actual["numpy_version"]:
        raise ValueError("B runtime version differs")
    print("preflight=passed command="+shlex.join(argv),flush=True)
    if a.verify_only:
        return
    # The archived B sampler returns these exact source objects and original indices.
    # Observe only its result, without consuming RNG or changing return objects.
    import train_binding_course as training
    import name_value_identity as ext
    observed=DrawAudit(training.sample_update)
    training.sample_update=observed
    sys.argv=argv
    sys.dont_write_bytecode=True
    os.chdir(root)
    try:
        training.main(extension=ext)
    finally:
        with (root/"draws.json").open("x",encoding="utf8") as f:
            json.dump(observed.snapshot(),f,indent=2)
    audit=verify(root,lock)
    with (root/"verified.json").open("x",encoding="utf8") as f:
        json.dump(audit,f,indent=2)
    print("terminal_verification="+json.dumps(audit),flush=True)


if __name__=="__main__":
    main()
