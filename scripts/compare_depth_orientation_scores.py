"""Compare old swaps and interior turns on one weight; keep the two independent panels separate."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
from itertools import groupby
import json
from pathlib import Path

OLD="22ea12e36bc7286d4d632d26cf460beecf13c19df823cb98e90ec4d38856ec2f"
DIR="8813c349e3983a6e01e71e7467c3fdf3c27fa59a20b885fc9ea5bbe8308addfd"
CORE={"forward-loss","reverse-loss","forward-gain","reverse-gain"}


def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def inspect(folder,pack):
    inputs=json.loads((folder/"inputs.json").read_bytes())
    summary=json.loads((folder/"summary.json").read_bytes())
    file=folder/"raw.jsonl.gz";digests=inputs["sha256"]
    if digests["manifest.json"]!=pack or summary["raw_sha256"]!=sha(file):
        raise ValueError("unrecognized input package or changed raw predictions")
    counts=defaultdict(Counter);seen=set()
    with gzip.open(file,"rb") as f:
        for (sid,cohort),it in groupby(map(json.loads,f),lambda r:(r["scene"],r["cohort"])):
            rs=list(it);core=[r for r in rs if r["cell"] in CORE and r["world"] in ("base","cut")]
            if (sid,cohort) in seen or len(core)!=16 or len({r["id"] for r in rs})!=48 or len(rs)!=48:
                raise ValueError("incomplete scene")
            seen.add((sid,cohort));c=counts[cohort]
            c["scenes"]+=1;c["all48"]+=all(r["correct"] for r in rs);c["all16_changed"]+=all(r["correct"] for r in core)
            c["changed_exact"]+=sum(r["correct"] for r in core);c["changed_rows"]+=len(core)
            c["rows"]+=48;c["exact"]+=sum(r["correct"] for r in rs)
            c["format_and_stop"]+=sum(r["format_ok"] and r["finish_reason"] in ("eos","newline") for r in rs)
            c["sum_conditional_CE"]+=sum(r["three_class_ce"] for r in rs)
    for cohort,c in counts.items():
        c["mean_conditional_CE"]=c.pop("sum_conditional_CE")/c["rows"]
        ref=summary["whole_scene"][cohort+"/all/all48"]
        if (ref["correct"],ref["n"])!=(c["all48"],c["scenes"]):raise ValueError("native scene summary disagrees")
    return inputs,counts


def compare(old,directions):
    left,l=inspect(old,OLD);right,r=inspect(directions,DIR)
    for k in ("depth","split","limit","greedy_tokens","batch_size","device","torch"):
        if left[k]!=right[k]:raise ValueError("unequal scoring setting "+k)
    def invariant(inputs):
        changing={"manifest.json","depth_course_format.py",inputs["source"]["file"]}
        return sorted(v for k,v in inputs["sha256"].items() if k not in changing)
    if invariant(left)!=invariant(right):raise ValueError("different checkpoint, persona or scoring code")
    common=set(l)&set(r)
    if not common:raise ValueError("no common name cohort")
    for k in common:
        if l[k]["scenes"]!=r[k]["scenes"]:raise ValueError("unequal common cohort counts")
    return {"depth":left["depth"],"split":left["split"],"scene_limit_per_cohort":left["limit"],
            "full_default_prefix":left["limit"]==0,"shared_scoring_sha256":invariant(left),
            "common_cohorts":sorted(common),"old_tail_swap":l,"interior_direction":r,
            "raw_sha256":[sha(p/"raw.jsonl.gz") for p in (old,directions)],
            "interpretation":"Independent panels. Read both all48, all16_changed and conditional CE by name cohort."}


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ("old","direction","out"):ap.add_argument("--"+k,type=Path,required=True)
    a=ap.parse_args();result=compare(a.old,a.direction)
    with a.out.open("x",encoding="utf8",newline="\n") as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write("\n")
