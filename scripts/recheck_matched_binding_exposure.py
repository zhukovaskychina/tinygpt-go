"""Check later training sources against the exact public names in the fixed name panel."""
import argparse
import hashlib
import json
import tarfile
from collections import Counter
from pathlib import Path

from audit_held_name_exposure import NameMatcher


def scan(stream, matcher, expected):
    h=hashlib.sha256()
    rows=0
    counts=Counter()
    for raw in stream:
        h.update(raw)
        rows+=1
        for msg in json.loads(raw)["messages"]:
            counts.update(matcher.hits(msg["content"]))
    if h.hexdigest()!=expected:
        raise ValueError("source differs from the C launch lock")
    return {"sha256":h.hexdigest(),"rows":rows,"literal_occurrences":sum(counts.values()),
            "distinct_names":len(counts)},set(counts)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("pack","replay","c_bundle","c_lock","out"):
        p.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    with (a.pack/"mappings.jsonl").open(encoding="utf8") as f:
        groups={r["scene"]:set(r["names_in_role_order"]["public_novel"]) for r in map(json.loads,f)}
    names=set.union(*groups.values())
    if len(names)!=400 or len(groups)!=100:
        raise ValueError("wrong fixed panel")
    matcher=NameMatcher(sorted(names))
    lock=json.loads(a.c_lock.read_bytes())
    with a.replay.open("rb") as f:
        replay,hit1=scan(f,matcher,lock["approved_enhanced_replay_sha256"])
    with tarfile.open(a.c_bundle,"r:xz") as bundle,bundle.extractfile("supplement.jsonl") as f:
        tools,hit2=scan(f,matcher,lock["bundle"]["supplement.jsonl"])
    hits=hit1|hit2
    clean=sorted(g for g,ns in groups.items() if not hits&ns)
    report={"case_sha256":json.loads((a.pack/"manifest.json").read_bytes())["case_sha256"],
            "c_lock_sha256":hashlib.sha256(a.c_lock.read_bytes()).hexdigest(),
            "definition":"literal overlapping occurrences in individual model-visible message bodies",
            "replay":replay,"tool_supplement":tools,"tested_names":len(names),"matched_names":sorted(hits),
            "complete_unexposed_scenes":len(clean),"unexposed_scene_ids":clean}
    a.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:report[k] for k in ("replay","tool_supplement","complete_unexposed_scenes")}))


if __name__=="__main__":
    main()
