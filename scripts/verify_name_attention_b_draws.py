"""Offline replay of A and B row-index selection, no model load or optimizer updates."""
import argparse
import ast
import hashlib
import json
import random
import struct
import tarfile
import types
from pathlib import Path

from package_name_attention_b import ARTIFACTS, ROOT


def module(src):
    result=types.ModuleType("frozen_sampler")
    exec(compile(src,"<frozen-training-code>","exec"),result.__dict__)
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bundle",type=Path)
    args=ap.parse_args()
    lock=json.loads((args.bundle/"comparison.json").read_text(encoding="utf-8"))
    with tarfile.open(ARTIFACTS/"course-tools-v1.tar.xz") as archive:
        a_src=archive.extractfile("course/scripts/train_binding_course.py").read()
    b_src=(args.bundle/"train_binding_course.py").read_bytes()
    if hashlib.sha256(a_src).hexdigest()!=lock["a_trainer_sha256"]:
        raise ValueError("A training source changed")
    funcs=("Corpus","sample_update","microbatches","loss_sum")
    def bodies(src):
        return {node.name:ast.dump(node,include_attributes=False) for node in ast.parse(src).body if getattr(node,"name",None) in funcs}
    if bodies(a_src)!=bodies(b_src):
        raise ValueError("single-control contract violated")
    a,b=module(a_src),module(b_src)
    case=ROOT/"data/reasoning-diagnostics/entity-binding-curriculum-v1"
    paths=[case/"train-binding.jsonl",ROOT/"data/reasoning-diagnostics/name-partner-binding-v1/train.jsonl",
           case/"train-hops1.jsonl",case/"train-hops2.jsonl",ROOT/"data/multihop-six-replay/v1/replay.jsonl"]
    sources=[]
    for i,p in enumerate(paths):
        label=f"new{i}" if i<4 else "replay"
        with p.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=lock["shared_inputs"][label]["sha256"]:
                raise ValueError(f"local source mismatch: {label}")
        # The sampler only uses row count, groups and categories. Actual dialogue
        # metadata are read; a uniform stub sequence avoids building model inputs.
        sources.append(a.Corpus(p,None,None,lambda *args:([0,1],[False,True]),2,replay=(i==4)))
    rng_a,rng_b=random.Random(42),random.Random(42)
    digest=hashlib.sha256()
    totals=[0]*4
    lookup={s:i for i,s in enumerate(sources)}
    for _ in range(2000):
        xa,ca=a.sample_update(rng_a,sources[:4],[30,35,15,20],sources[4],120)
        xb,cb=b.sample_update(rng_b,sources[:4],[30,35,15,20],sources[4],120)
        if xa!=xb or ca!=cb:
            raise ValueError("row order differs within a comparison update")
        totals=[v+n for v,n in zip(totals,ca)]
        for source,idx in xa:
            digest.update(struct.pack("<BI",lookup[source],idx))
    if totals!=lock["a_2000"]["new_rows_consumed"]:
        raise ValueError("local replay disagrees with the real A 2000-step sidecar")
    print(json.dumps({"updates":2000,"batch":120,"row_draws":240000,"row_order_match":True,
                      "new_rows_consumed":totals,"replay_rows_per_cap":16000,
                      "row_sequence_sha256":digest.hexdigest(),
                      "digest_format":"for each sampled row local source 0..4 uint8 then row index uint32 little endian",
                      "compared_same_ast":funcs,"a_checkpoint":lock["a_2000"]["checkpoint_sha256"]},indent=2))


if __name__=="__main__":
    main()
