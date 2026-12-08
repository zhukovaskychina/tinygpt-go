"""Append independently named, direction-only training and open depth panels to the frozen tail swaps."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from audit_k_twohop_printed_worlds import parse
from depth_direction_format import rows
from depth_name_isolation import possible_reserved
from prepare_depth_course import Pool, compact, put, raw
from prepare_twohop_paired_structures_v2 import broad_names
from seal_name_corpus import screen
from verify_role_expansion import DIAG, ROOT, read, records, require, sha

SEED="depth-directed-interior-v1-20261202"
DEPTH=DIAG/"depth-course-3to9-v2"
BASE=ROOT/"out/depth-course-open-20261202-v1"
PROFILES=("ordinary","same_first","ordinary","same_last")


def names():
    allowed,_,guard=broad_names()
    k2=DIAG/"twohop-paired-structure-k-v2"
    excluded={n for r in records(k2/"open.jsonl") for n in parse(r["question"]).nodes if len(n)>1}
    old_inventory=read(BASE/"name-inventory.json")
    orig=old_inventory["sources"]
    for file,info in orig.items():
        require(sha(ROOT/file)==info["sha256"],"historical training input changed "+file)
    extra=[DIAG/family/"train.jsonl" for family in ("one-fact-name-roles-v2-plain",
            "one-fact-role-expansion-v1","one-fact-mixed-length-v1","twohop-paired-structure-k-v1","twohop-paired-structure-k-v2")]
    extra+=sorted(DEPTH.glob("h*-train.jsonl"))
    require(len(extra)==12,"missing additional training sources")
    novel=set(old_inventory["public_novel"])
    exposed=screen(novel,extra)
    permitted={n for w,ns in allowed.items() if w>1 for n in ns
               if not any(n[i:j] in excluded for i in range(len(n)) for j in range(i+2,len(n)+1))}
    # All selected historical I identities already passed both directions against the earlier guard.
    forbidden_substrings={n[i:j] for n in excluded for i in range(len(n)) for j in range(i+2,len(n)+1)}
    permitted-=forbidden_substrings
    ktrain={n for r in records(k2/"train.jsonl") for n in parse(r["question"]).nodes}
    permitted&=ktrain
    novel={n for n in novel-exposed if not possible_reserved(n)}
    counts={str(k):sum(len(n)==k for n in permitted) for k in (2,3,4)}
    require(min(counts.values())>=120,"too few safe names for both views")
    receipt={"earlier_name_inventory_sha256":sha(BASE/"name-inventory.json"),"earlier_training_sources":orig,
             "extra_training_sources":{p.relative_to(ROOT).as_posix():sha(p) for p in extra},
             "historical_public_names_removed_by_extra_screen":len(exposed),"usable_public_names":len(novel),
             "usable_training_names_by_length":counts,"old_public_guard_sha256":guard,"K2_open_sha256":sha(k2/"open.jsonl")}
    return Pool(permitted),Pool(novel),receipt


def plan(h,i,split,rng):
    mixed=bool((i//4)%2)
    width=h+1+2*mixed
    n=5*width
    edges=width-1
    order=list(range(5*edges));rng.shuffle(order)
    # Equal slot masks for switched lane pairs cancel changes to global comparator counts.
    masks=[[rng.randrange(2) for _ in range(edges)] for _ in range(3)]
    first=rng.randint(1,h-2)
    last=rng.randint(first,h-2)
    return {"id":f"d{h}-{split}-{i:04d}","h":h,"split":split,"n":n,"profile":PROFILES[i%4],
            "mixed":mixed,"tag":bool((i//8)%2),"reverse":bool((i//16)%2),
            "small_query":bool((i//32)%2),"focus":[int(mixed),int(mixed)+h],
            "reverse_focus":bool((i//64)%2),"order":order,"length":2+i%3,
            "flip_first":first,"flip_last":last,"swaps":masks[0]*2+masks[1]+masks[2]*2,"names":{}}


def build(out,prior):
    require(not out.exists(),"choose a fresh destination")
    pre=read(prior)
    require(pre["pack_sha256"]==sha(DEPTH/"manifest.json") and set(pre["depths"])==set(map(str,range(3,10))),
            "prior shortcut audit not from the frozen depth package")
    for stage in pre["depths"].values():
        for v in stage.values():
            require(v["known_exact_h"]==v["known"] and v["unknown_disconnected"]==v["unknown"] and
                    v["binary_unknown_correct"]==v["rows"],"old shortcut was not confirmed")
    training,novel,sources=names()
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest=Path(tmp)/"packet";dest.mkdir()
        mf={"schema":"depth-interior-direction-v1","seed":SEED,"deployment":False,
            "legacy_packet_sha256":pre["pack_sha256"],"legacy_shortcut_audit_sha256":sha(prior),"depths":{},
            "name_inputs":sources,"generator_sha256":sha(Path(__file__)),
            "renderer_sha256":sha(Path(__file__).with_name("depth_direction_format.py"))}
        for h in range(3,10):
            rng=random.Random(f"{SEED}/{h}/train")
            train=dest/f"h{h}-train.jsonl";fit=dest/f"h{h}-fit.jsonl.gz";opened=dest/f"h{h}-open.jsonl.gz"
            bins=defaultdict(list);visible=set()
            with train.open("xb") as f:
                for i in range(256):
                    p=plan(h,i,"train",rng);put(p,"training",training,rng)
                    for ns in p["names"]["training"]:visible.update(ns)
                    for r in rows(p,"training"):f.write(raw(r))
                    bins[i%4].append(p)
            selected=[p for k in sorted(bins) for p in rng.sample(bins[k],25)]
            selected.sort(key=lambda p:p["id"]);compact(fit,selected)
            familiar=Pool(visible)
            rng=random.Random(f"{SEED}/{h}/open")
            def gen():
                for i in range(2000):
                    p=plan(h,i,"open",rng)
                    put(p,"familiar",familiar,rng);put(p,"public_novel",novel,rng)
                    yield p
            compact(opened,gen())
            mf["depths"][str(h)]={
                "train":{"file":train.name,"scenes":256,"rows":12288,"sha256":sha(train)},
                "fit":{"file":fit.name,"scenes":100,"sha256":sha(fit)},
                "open":{"file":opened.name,"existing_names_scenes_per_cohort":2000,"rows_per_cohort":96000,"sha256":sha(opened)},
                "actual_training_names":len(visible)}
            print("direction depth",h,"ready",flush=True)
        (dest/"manifest.json").write_bytes((json.dumps(mf,ensure_ascii=False,indent=2)+"\n").encode())
        dest.rename(out)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--prior-audit",type=Path,required=True)
    a=p.parse_args();build(a.out,a.prior_audit)
