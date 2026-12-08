"""Check additional, subsequently frozen training inputs for literal exposure of public novel names."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

from audit_held_name_exposure import NameMatcher


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--pack",type=Path,default=Path(__file__).resolve().parent)
    ap.add_argument("--input",type=Path,action="append",required=True);ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    records=json.loads((a.pack/"names-by-scene.json").read_bytes())
    aliases={name:g for g,entry in records.items() for name in entry["public_novel"]["names"]}
    matcher=NameMatcher(sorted(aliases));found=set();sources={}
    for p in a.input:
        h=hashlib.sha256();n=0;hits=set()
        with p.open("rb") as f:
            for line in f:
                h.update(line);n+=1
                for m in json.loads(line)["messages"]:hits.update(matcher.hits(m["content"]))
        found.update(hits);sources[str(p)]={"sha256":h.hexdigest(),"rows":n,"matched_aliases":len(hits)}
    blocked={aliases[n] for n in found};eligible=sorted(set(records)-blocked)
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/"groups.txt").write_bytes("".join(k+"\n" for k in eligible).encode())
    m=json.loads((a.pack/"manifest.json").read_bytes())
    report={"case_sha256":m["cases_sha256"],"source_files":sources,"tested_names":len(aliases),
            "matched_names":len(found),"eligible_complete_scenes":len(eligible),"total_scenes":len(records)}
    (a.out/"audit.json").write_bytes((json.dumps(report,indent=2)+"\n").encode());print(json.dumps(report))


if __name__=="__main__":main()
