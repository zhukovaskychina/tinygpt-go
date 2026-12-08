"""Bundle the frozen open name panel, scored A arm and ordinary GPT evaluator."""
import argparse
import hashlib
import io
import tarfile
from pathlib import Path


def main():
    root=Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("pack","results","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    members={str(p.relative_to(a.pack).as_posix()):p for p in (a.pack/n for n in ("cases.jsonl","manifest.json","mappings.jsonl"))}
    for name in ("persona.json","independent-audit.json","c-v2-exposure.json","original-gpu-crosscheck.json",
                 "structured-cooccurrence.json","A/raw.jsonl","A/inputs.json","A/summary.json","A/controls.json"):
        members[name]=a.results/name
    for name in ("eval_matched_binding_names.py","eval_binding_multihop.py","summarize_matched_binding_controls.py"):
        members[name]=root/"scripts"/name
    for name in ("torch_gpt.py","torch_train.py"):
        members["tools/"+name]=root/"tools"/name
    if a.out.exists():
        raise FileExistsError(a.out)
    entries={name:path.read_bytes() for name,path in sorted(members.items())}
    entries["package.sha256"]="".join(f"{hashlib.sha256(raw).hexdigest()}  {name}\n" for name,raw in entries.items()).encode()
    with tarfile.open(a.out,"x:xz",preset=6) as t:
        for name,raw in entries.items():
            member=tarfile.TarInfo(name)
            member.size=len(raw)
            t.addfile(member,io.BytesIO(raw))
    with tarfile.open(a.out,"r:xz") as t:
        if set(t.getnames())!=set(entries) or any(t.extractfile(k).read()!=v for k,v in entries.items()):
            raise ValueError("bundle verification failed")
    print(hashlib.sha256(a.out.read_bytes()).hexdigest(),a.out.stat().st_size)


if __name__=="__main__":
    main()
