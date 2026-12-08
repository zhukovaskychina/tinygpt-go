"""Screen new training messages and quantify the complementary comparator-order ceiling on old controls."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import groupby
import json
from pathlib import Path

from audit_k_twohop_printed_worlds import parse
from depth_course_format import read_plans, rows
from depth_name_isolation import possible_reserved
from prepare_twohop_paired_structures import freeze_names
from prepare_twohop_paired_structures_v2 import broad_names
from seal_name_corpus import screen
from verify_role_expansion import DIAG,records,require,sha


@lru_cache(maxsize=24)
def signs(text):
    return "".join(s[-1] for s in text.split("。")[1:])


def bounds(rs):
    bins=defaultdict(Counter);core=defaultdict(Counter)
    for r in rs:
        prefix,query=r["question"].rsplit("。",1)
        key=(signs(prefix),query)
        bins[key][r["answer"]]+=1
        if r["world"] in ("base","cut") and "stable" not in r["cell"]:core[key][r["answer"]]+=1
    n=sum(max(x.values()) for x in bins.values())
    m=sum(max(x.values()) for x in core.values())
    require(n==40 and m==8,"unexpected old comparator-order ceiling")
    return Counter(scenes=1,rows=48,best_rows=n,core_rows=16,best_core=m,all48=int(n==48))


def old(h):
    pack=DIAG/"depth-course-3to9-v2";st=defaultdict(Counter)
    with (pack/f"h{h}-train.jsonl").open("rb") as f:
        for _,g in groupby(map(json.loads,f),lambda r:r["scene"]):st["train"].update(bounds(g))
    for split in ("fit","open"):
        for p in read_plans(pack/f"h{h}-{split}.jsonl.gz"):
            for cohort in p["names"]:st[split+"/"+cohort].update(bounds(rows(p,cohort)))
    return h,st


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    require(not a.out.exists(),"output exists")
    protected=set()
    # Read the actual guard matcher outputs (including all substrings along suffix links).
    _,guards,_=broad_names()
    for guard in guards:
        for values in guard.output:protected.update(values)
    k2=DIAG/"twohop-paired-structure-k-v2/open.jsonl"
    protected.update(n for r in records(k2) for n in parse(r["question"]).nodes if len(n)>1)
    paths=sorted(a.pack.glob("h*-train.jsonl"))
    require(len(paths)==7 and not screen(protected,paths),"training literal overlaps a protected name")
    for file in paths:
        for r in records(file):
            require(all(not possible_reserved(m["content"]) for m in r["messages"]),"reserved name grammar in a message")
    with ProcessPoolExecutor(max_workers=4) as e:controls=dict(e.map(old,range(3,10)))
    result={"source_sha256":sha(Path(__file__)),"old_comparator_order_and_query_cap":controls,
            "protected_multichar_names":len(protected),"training_literal_hits":0,"reserved_three_character_stems_in_messages":0,
            "private_files_read":0,"all_training_sha256":{p.name:sha(p) for p in paths}}
    with a.out.open("x",encoding="utf8",newline="\n") as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write("\n")


if __name__=="__main__":
    main()
