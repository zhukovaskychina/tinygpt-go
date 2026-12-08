"""Freeze a standalone native evaluator with the equal-real-name-degree courses and shams."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile

from package_small_query_triad import write
from verify_role_expansion import DIAG,ROOT,read,require,sha


def package(source,out):
    earlier=ROOT/"out/small-query-triad-release-20261202-v1/extracted"
    native=out/"G6k-open-36"
    audit=read(out/"audit.json")
    smoke=read(native/"inputs.json")
    mf=read(source/"manifest.json")
    require(audit["verified"] and audit["manifest_sha256"]==smoke["manifest"]==sha(source/"manifest.json") and
            smoke["split"]=="open" and smoke["smoke_per_stage"]==1 and not smoke["full_panel"],"unverified case set")
    require(read(native/"summary.json")["raw_sha256"]==sha(native/"raw.jsonl"),"smoke output changed")
    files={f:source/f for f in (*mf["files"],"manifest.json")}
    require(all(sha(files[n])==s["sha256"] for n,s in mf["files"].items()),"cases changed since audit")
    files["audit.json"]=out/"audit.json"
    files["score_equal_degree_triad.py"]=ROOT/"scripts/score_equal_degree_triad.py"
    for name in ("eval_small_query_triad.py","eval_binding_multihop.py","tools/torch_gpt.py","tools/torch_train.py","persona.json"):
        files[name]=earlier/name
    for file,k in {"score_equal_degree_triad.py":"scorer","eval_small_query_triad.py":"row_metrics",
                   "eval_binding_multihop.py":"greedy_and_CE","tools/torch_train.py":"torch_train",
                   "tools/torch_gpt.py":"torch_gpt","persona.json":"persona"}.items():
        require(sha(files[file])==smoke[k],"wrong native input "+file)
    for name in ("raw.jsonl","summary.json","inputs.json"):
        files["engineering-smoke/"+name]=native/name
    for name in ("prepare_equal_degree_triad.py","audit_equal_degree_triad.py","package_equal_degree_triad.py",
                 "prepare_small_query_triad.py","audit_small_query_triad.py"):
        files["provenance/"+name]=ROOT/"scripts"/name
    require(sha(files["provenance/prepare_equal_degree_triad.py"])==mf["generator_sha256"] and
            sha(files["provenance/audit_equal_degree_triad.py"])==audit["auditor_sha256"],"source drift")
    lock=out/"files.json"
    write(lock,dict(deployment=False,train_only="train.jsonl",files={k:sha(p) for k,p in sorted(files.items())}))
    files["files.json"]=lock
    archive=out/"small-query-equal-degree.tar.xz"
    with tarfile.open(archive,"x:xz",format=tarfile.USTAR_FORMAT,preset=6) as tar:
        for name,p in sorted(files.items()):
            data=p.read_bytes()
            info=tarfile.TarInfo(name)
            info.size=len(data)
            tar.addfile(info,io.BytesIO(data))
    target=out/"extracted"
    target.mkdir()
    with tarfile.open(archive,"r:xz") as tar:
        require(sorted(tar.getnames())==sorted(files),"archive member mismatch")
        for name,path in files.items():
            data=tar.extractfile(name).read()
            require(hashlib.sha256(data).hexdigest()==sha(path),"archive member changed")
            p=target/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(data)
    receipt={name:sha(p) for name,p in (("archive",archive),("lock",lock),("audit",out/"audit.json"),
             ("scorer",files["score_equal_degree_triad.py"]),("manifest",files["manifest.json"]),("train",files["train.jsonl"]),
             ("fit",files["fit.jsonl"]),("open",files["open.jsonl"]),("fit_sham",files["fit-sham.jsonl"]),("open_sham",files["open-sham.jsonl"]))}
    receipt["bytes"]=archive.stat().st_size
    write(out/"delivery.json",receipt)
    print(json.dumps(receipt))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack",type=Path,default=DIAG/"small-query-equal-degree-v1")
    p.add_argument("--out",type=Path,default=ROOT/"out/small-query-equal-degree-release-20261202-v1")
    a=p.parse_args()
    package(a.pack,a.out)
