"""Package the fixed-quota trainer separately from a specific bridge curriculum release."""
import argparse
import ast
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile


ROOT=Path(__file__).resolve().parents[1]
MODULES=("run_bridge_stage.py","run_bridge_gpu.sh","bridge_step0.py","train_bridge_quotas.py","bridge_name_objective.py","run_char_identity_continuation.py","train_char_identity_tools.py",
         "name_value_identity.py","name_attention_objective.py","train_binding_course.py","train_name_attention.py","train_name_value.py")


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def encode(d):
    return (json.dumps(d,indent=2,ensure_ascii=False,sort_keys=True)+"\n").encode()


def score_files(entry):
    todo=[entry.resolve()]
    found={}
    while todo:
        p=todo.pop()
        if p.name in found:
            continue
        found[p.name]=sha(p)
        for n in ast.walk(ast.parse(p.read_bytes())):
            names=([n.module] if isinstance(n,ast.ImportFrom) and n.module else [v.name for v in n.names] if isinstance(n,ast.Import) else [])
            for name in names:
                candidate=p.with_name(name.split(".")[0]+".py")
                if candidate.exists() and candidate.name not in found:
                    todo.append(candidate)
    return found


def bind(pack,scorer,out):
    manifest=pack/"manifest.json"
    m=json.loads(manifest.read_bytes())
    if m["schema"]!="entity-bridge-v2" or m["controls_per_stage"]!=100 or set(m["stages"])!={"one","two","distractor","broken"}:
        raise ValueError("bridge stage manifest/schema or control scene count mismatch")
    hashes={"manifest.json":sha(manifest)}
    train=[]
    for n,record in m["files"].items():
        p=pack/n
        if p.resolve().parent!=pack.resolve() or sha(p)!=record["sha256"]:
            raise ValueError("invalid bridge file or checksum: "+n)
        hashes[n]=record["sha256"]
    for stage in m["stages"]:
        for split in ("train","fit","dev"):
            n=f"{split}-{stage}.jsonl"
            if n not in hashes or (split!="train" and m["files"][n]["scenes"]!=100):
                raise ValueError("incomplete bridge split "+n)
        train.append(pack/f"train-{stage}.jsonl")
    proc=subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck",*map(str,train)],
                        capture_output=True,encoding="utf8",check=True)
    screen=json.loads(proc.stdout)
    if screen["matched_reserved_names"] or screen["files"]!=4:
        raise ValueError("bridge reserved-name recheck failed")
    audit=pack/"audit.json"
    if json.loads(audit.read_bytes()).get("status")!="passed":
        raise ValueError("independent bridge audit missing")
    hashes[audit.name]=sha(audit)
    contract={"schema":"bridge-training-inputs-v1","files":hashes,"scorer":scorer.name,
              "scorer_files":{**score_files(scorer),**score_files(scorer.with_name("audit_entity_bridge.py"))},
              "reservation":screen,"source_manifest_sha256":hashes["manifest.json"]}
    with out.open("xb") as f:
        f.write(encode(contract))
    return sha(out)


def package(out):
    c=ROOT/"out/char-tools-continuation-20261202-v2/lock.json"
    if sha(c)!="45c9972cf147691ee956560c29ca82e733628b4710c03a4b466e775662ad6d4c":
        raise ValueError("unexpected C-v2 input contract")
    files={n:(ROOT/"scripts"/n).read_bytes() for n in MODULES}
    files["c-references.json"]=c.read_bytes()
    from run_bridge_stage import matrix_raw
    evidence=ROOT/"out/reasoning-expansion/clean-goal-20261201"
    a_matrix=evidence/"foundation-10k-final/raw/binding-foundation/final-matrix"
    cases=evidence/"matrix/cases.jsonl"
    if (sha(cases)!=json.loads(c.read_bytes())["a"]["matrix/cases.jsonl"] or
            sha(a_matrix/"raw.jsonl")!="aca372a5fb66e2cdc7672e5d82c4afedfa7fb2ad31edffc532de15e39deb4c76"):
        raise ValueError("unrecognized A final six-capability baseline")
    files["a-matrix.json"]=encode({"checkpoint_sha256":"680a14536608ccec7b19dd346351e3ea6964f42509d16e69436a7de05e02eac4",
            "raw_sha256":sha(a_matrix/"raw.jsonl"),"cases_sha256":sha(cases),"matrix":matrix_raw(a_matrix,cases)})
    files["packet.json"]=encode({"files":{n:hashlib.sha256(raw).hexdigest() for n,raw in files.items()},
                                "schema":"bridge-training-engine-v1","default_update":"48 bridge, 18 foundation, 48 old six, 6 extra tools"})
    out.mkdir(parents=True,exist_ok=False)
    for n,raw in files.items():
        (out/n).write_bytes(raw)
    dest=out/"bridge-stage-engine.tar.xz"
    with tarfile.open(dest,"x:xz",preset=6) as t:
        for n,raw in sorted(files.items()):
            info=tarfile.TarInfo(n);info.size=len(raw)
            t.addfile(info,io.BytesIO(raw))
    with tarfile.open(dest) as t:
        if {m.name:t.extractfile(m).read() for m in t.getmembers()}!=files:
            raise ValueError("tar.xz verification failed")
    (out/"delivery.json").write_bytes(encode({"sha256":sha(dest),"bytes":dest.stat().st_size,"file":dest.name}))
    return sha(dest)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="action",required=True)
    p=subs.add_parser("package")
    p.add_argument("--out",type=Path,required=True)
    b=subs.add_parser("bind")
    for k in ("pack","scorer","out"):
        b.add_argument("--"+k,type=Path,required=True)
    a=parser.parse_args()
    print(package(a.out) if a.action=="package" else bind(a.pack,a.scorer,a.out),flush=True)


if __name__=="__main__":
    main()
