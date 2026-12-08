"""Create and read back the four-question auxiliary delta; its parent course is positively hash-locked."""
import argparse
import hashlib
import io
import tarfile
from pathlib import Path

from check_visit_path_premises import OUT,RELEASE,ROOT
from prepare_small_query_triad import save
from verify_role_expansion import read,require,sha


def package(independent):
    cert=read(RELEASE/"printed-audit.json")
    require(cert["sha256"]==sha(OUT/"train.jsonl") and cert["same_paragraph_two_verified_legs_groups"]==6000,
            "incorrect auxiliary data")
    files={k:OUT/k for k in ("manifest.json","train.jsonl","updates.jsonl")}
    files["printed-audit.json"]=RELEASE/"printed-audit.json"
    files["prior-training-audit.json"]=ROOT/"out/native-directed-premise-history-20261202-v1/audit.json"
    for i,p in enumerate(independent):
        files[f"independent/{i+1}-{p.name}"]=p
    for k in ("prepare_visit_path_premises.py","prepare_twohop_premise_probe.py","check_visit_path_premises.py",
              "audit_prior_premise_supervision.py","package_visit_path_premises.py"):
        files["provenance/"+k]=ROOT/"scripts"/k
    lock=RELEASE/"files.json"
    require(not lock.exists(),"existing output")
    save(lock,dict(deployment=False,files={k:sha(p) for k,p in sorted(files.items())}))
    files["files.json"]=lock
    out=RELEASE/"visit-premises-delta-v1.tar.xz"
    with tarfile.open(out,"x:xz",preset=6,format=tarfile.USTAR_FORMAT) as tf:
        for name,p in sorted(files.items()):
            info=tarfile.TarInfo(name);info.size=p.stat().st_size
            with p.open("rb") as fp:
                tf.addfile(info,fp)
    observed={}
    with tarfile.open(out,"r|xz") as tf:
        for entry in tf:
            require(entry.name in files and entry.name not in observed,"unregistered archive member")
            with tf.extractfile(entry) as fp:
                observed[entry.name]=hashlib.sha256(fp.read()).hexdigest()
    require(observed=={n:sha(p) for n,p in files.items()},"archive differs from inputs")
    delivery=dict(archive=out.name,bytes=out.stat().st_size,sha256=sha(out),files_sha256=sha(lock),
                  train_sha256=sha(OUT/"train.jsonl"),manifest_sha256=sha(OUT/"manifest.json"),members=len(files))
    save(RELEASE/"delivery.json",delivery)
    print(delivery,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--independent",type=Path,nargs="*",default=[])
    package(p.parse_args().independent)
