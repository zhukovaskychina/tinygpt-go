"""Package the audited dialogs and self-contained native evaluation entry point."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile

from verify_role_expansion import DIAG,ROOT,read,require,sha


def write(path,data):
    with path.open("x",encoding="utf8",newline="\n") as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
        f.write("\n")


def package(pack,out,smoke):
    audit=read(out/"audit.json")
    mf=read(pack/"manifest.json")
    native=read(smoke/"inputs.json")
    require(audit["manifest_sha256"]==native["manifest"]==sha(pack/"manifest.json") and
            native["cases"]==sha(pack/"open.jsonl") and not native["full_panel"] and native["rows"]==36,
            "wrong dataset in native smoke or independent audit")
    require(all(sha(pack/k)==v["sha256"] for k,v in mf["files"].items()),"changed source")
    files={k:pack/k for k in (*mf["files"],"manifest.json")}
    files.update({"audit.json":out/"audit.json","persona.json":ROOT/"out/depth-course-direction-20261202-v1/release/extracted/persona.json",
                  "eval_small_query_triad.py":ROOT/"scripts/eval_small_query_triad.py",
                  "eval_binding_multihop.py":ROOT/"scripts/eval_binding_multihop.py",
                  "tools/torch_gpt.py":ROOT/"tools/torch_gpt.py","tools/torch_train.py":ROOT/"tools/torch_train.py"})
    require(all(sha(files[k])==native[field] for k,field in (("persona.json","persona"),("tools/torch_gpt.py","torch_gpt"),
            ("tools/torch_train.py","torch_train"),("eval_small_query_triad.py","scorer"),("eval_binding_multihop.py","greedy_and_CE"))),
            "executables differ from native score")
    for k in ("inputs.json","raw.jsonl","summary.json"):
        files["engineering-smoke/"+k]=smoke/k
    require(read(smoke/"summary.json")["raw_sha256"]==sha(smoke/"raw.jsonl"),"wrong raw outputs")
    for k in ("prepare_small_query_triad.py","audit_small_query_triad.py","package_small_query_triad.py"):
        files["provenance/"+k]=ROOT/"scripts"/k
    require(mf["generator_sha256"]==sha(files["provenance/prepare_small_query_triad.py"]) and
            audit["auditor_sha256"]==sha(files["provenance/audit_small_query_triad.py"]),"implementation drift")
    lock=out/"files.json"
    write(lock,{"deployment":False,"files":{k:sha(p) for k,p in sorted(files.items())}})
    files["files.json"]=lock
    archive=out/"small-query-triad.tar.xz"
    with tarfile.open(archive,"x:xz",preset=6,format=tarfile.USTAR_FORMAT) as tar:
        for name,path in sorted(files.items()):
            data=path.read_bytes()
            info=tarfile.TarInfo(name)
            info.size=len(data)
            tar.addfile(info,io.BytesIO(data))
    restored=out/"extracted"
    restored.mkdir()
    with tarfile.open(archive,"r:xz") as tar:
        require(sorted(tar.getnames())==sorted(files),"archive member mismatch")
        for name,path in files.items():
            data=tar.extractfile(name).read()
            require(hashlib.sha256(data).hexdigest()==sha(path),"archive bytes differ")
            dest=restored/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
    result={k:sha(p) for k,p in (("archive",archive),("lock",lock),("manifest",pack/"manifest.json"),
            ("train",pack/"train.jsonl"),("fit",pack/"fit.jsonl"),("open",pack/"open.jsonl"),
            ("audit",out/"audit.json"),("scorer",files["eval_small_query_triad.py"]))}
    result["bytes"]=archive.stat().st_size
    write(out/"delivery.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack",type=Path,default=DIAG/"small-query-triad-v1")
    p.add_argument("--out",type=Path,default=ROOT/"out/small-query-triad-release-20261202-v1")
    p.add_argument("--smoke",type=Path,default=ROOT/"out/small-query-triad-scorer-20261202-v1/G6k-open-36")
    a=p.parse_args()
    package(a.pack,a.out,a.smoke)
