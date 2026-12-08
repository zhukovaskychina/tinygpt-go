"""Freeze the realized triad visits, schedules, name ledgers, native scorer and independent text checks."""
import argparse
import hashlib
from pathlib import Path
import tarfile

from prepare_small_query_triad import save
from prepare_small_visit_rename import DIAG,RELEASE,ROOT
from verify_role_expansion import read,require,sha


def package(independent):
    pack=DIAG/"small-query-triad-visit-rename-v1"
    engine=ROOT/"out/small-query-triad-release-20261202-v1/extracted"
    previous=read(engine/"files.json")["files"]
    manifest=read(pack/"manifest.json")
    files={k:pack/k for k in (*manifest["files"],"manifest.json")}
    require(all(sha(pack/k)==v["sha256"] for k,v in manifest["files"].items()),"changed optimizer/score input")
    require(sha(pack/"train.jsonl")==read(RELEASE/"actual-text-audit.json")["train_sha256"],"different audited optimizer input")
    for name in ("eval_small_query_triad.py","eval_binding_multihop.py","persona.json","tools/torch_gpt.py","tools/torch_train.py"):
        require(sha(engine/name)==previous[name],"original native evaluation resources differ")
        files[name]=engine/name
    files["actual-text-audit.json"]=RELEASE/"actual-text-audit.json"
    certdir=ROOT/"out/triad-visit-rename-independent-20261202-v1"
    files.update({"independent/"+p.name:p for p in (certdir/"geometry.json",certdir/"sampler.json",
                  certdir/"historical-guard-preflight.json",certdir/"additional-exclusions.txt",certdir/"historical-open-entities.txt",*independent)})
    for name in ("eligible-training-names.txt","protected-complete-names.txt","grammar-seam-exclusions.txt"):
        files["name-policy/"+name]=RELEASE/"name-policy-v2"/name
    for name in ("prepare_small_visit_rename.py","small_visit_name_guard.py","prepare_visit_lexicon.py","refine_visit_name_policy.py",
                 "check_visit_name_text.py","package_visit_renamed_triad.py","audit_triad_visit_rename.py","audit_visit_rename_open_body.py","audit_visit_rename_stream.py"):
        files["provenance/"+name]=ROOT/"scripts"/name
    lock=RELEASE/"files.json"
    archive=RELEASE/"small-triad-visit-renamed-v1.tar.xz"
    require(not lock.exists() and not archive.exists(),"choose a new release")
    save(lock,{"deployment":False,"files":{k:sha(p) for k,p in sorted(files.items())}})
    files["files.json"]=lock
    with tarfile.open(archive,"x:xz",preset=6,format=tarfile.USTAR_FORMAT) as tar:
        for name,p in sorted(files.items()):
            info=tarfile.TarInfo(name)
            info.size=p.stat().st_size
            with p.open("rb") as source:
                tar.addfile(info,source)
    checked=set()
    with tarfile.open(archive,"r|xz") as tar:
        for entry in tar:
            require(entry.isfile() and entry.name in files and entry.name not in checked,"unregistered archive member")
            digest=hashlib.sha256()
            with tar.extractfile(entry) as f:
                for block in iter(lambda:f.read(2**20),b""):
                    digest.update(block)
            require(digest.hexdigest()==sha(files[entry.name]),"archive member differs: "+entry.name)
            checked.add(entry.name)
    require(checked==set(files),"missing members in archive")
    rec=dict(archive=archive.name,sha256=sha(archive),bytes=archive.stat().st_size,members=len(checked),
             files_sha256=sha(lock),manifest_sha256=sha(pack/"manifest.json"),train_sha256=sha(pack/"train.jsonl"),
             fit_sha256=sha(pack/"fit.jsonl"),open_sha256=sha(pack/"open.jsonl"),actual_text_audit_sha256=sha(files["actual-text-audit.json"]))
    save(RELEASE/"delivery.json",rec)
    print(rec,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--independent",nargs="*",type=Path,default=[])
    package(p.parse_args().independent)
