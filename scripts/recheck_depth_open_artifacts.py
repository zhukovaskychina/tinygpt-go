"""Check selected new aliases against previously opened result JSONs and project sources."""
import argparse
import json
from pathlib import Path

from depth_course_format import read_plans
from prepare_depth_course import sha
from seal_name_corpus import ROOT,screen


def public_jsons():
    for p in (ROOT/"out").rglob("*.json"):
        name=p.relative_to(ROOT).as_posix().lower()
        if any(s in name for s in ("sealed","depth-course","/weights/")):
            continue
        with p.open("rb") as f:header=f.read(1024)
        if b'"config"' in header and (b'"vocabulary"' in header or b'"weights"' in header):
            continue
        yield p
    for folder in ("scripts","internal","tools"):
        yield from (p for p in (ROOT/folder).rglob("*") if p.is_file() and p.suffix.lower() in (".py",".go",".sh",".ps1",".md"))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ("pack","out"):ap.add_argument("--"+k,type=Path,required=True)
    a=ap.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    names=set()
    for h in range(3,10):
        for p in read_plans(a.pack/f"h{h}-open.jsonl.gz"):
            for arm in p["names"].get("synthetic_nested",[]):names.update(arm)
    paths=sorted(set(public_jsons()))
    headers={p.relative_to(ROOT).as_posix():sha(p) for p in paths}
    hits=screen(names,paths)
    result={"opened_only":True,"distinct_selected_synthetic_names":len(names),"additional_public_artifacts":len(paths),
            "input_bytes":sum(p.stat().st_size for p in paths),"matched_names":sorted(hits),"files_sha256":headers}
    a.out.write_bytes(json.dumps(result,ensure_ascii=False,separators=(",",":")).encode()+b"\n")
    print(len(paths),result["input_bytes"],len(names),len(hits),flush=True)
    if hits:raise SystemExit(1)


if __name__=="__main__":
    main()
