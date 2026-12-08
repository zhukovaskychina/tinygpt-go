"""Freeze the additive depth packet using the original evaluation runtime, then verify every decoded member."""
import argparse
import hashlib
import io
import json
import shutil
import tarfile
from pathlib import Path

from verify_role_expansion import ROOT,read,require,sha


def package(data,audits,out):
    require(not out.exists(),"release directory already exists")
    old=ROOT/"out/depth-course-open-20261202-v1"
    snapshot=read(old/"delivery.json")
    require(sha(old/snapshot["file"])==snapshot["sha256"],"old scoring package changed")
    require(read(audits/"audit.json")["pack_sha256"]==sha(data/"manifest.json"),"audit was not for this data")
    require(read(audits/"exposure-and-order.json")["training_literal_hits"]==0,"unverified training isolation")
    out.mkdir(parents=True);stage=out/"extracted";stage.mkdir()
    for p in data.iterdir():
        if p.is_file():shutil.copyfile(p,stage/p.name)
    tools=("eval_binding_multihop.py","eval_depth_course.py","prepare_open_rewire.py","persona.json",
           "tools/torch_gpt.py","tools/torch_train.py")
    with tarfile.open(old/snapshot["file"],"r:xz") as prev:
        for name in tools:
            with prev.extractfile(name) as f:content=f.read()
            require(hashlib.sha256(content).hexdigest()==snapshot["members"][name],"old runtime changed")
            path=stage/name;path.parent.mkdir(exist_ok=True)
            path.write_bytes(content)
    shutil.copyfile(ROOT/"scripts/depth_direction_format.py",stage/"depth_course_format.py")
    shutil.copyfile(ROOT/"scripts/compare_depth_orientation_scores.py",stage/"compare_depth_orientation_scores.py")
    proof=stage/"provenance";proof.mkdir()
    for name in ("audit.json","old-shortcut.json","exposure-and-order.json"):
        shutil.copyfile(audits/name,proof/name)
    digest={p.relative_to(stage).as_posix():sha(p) for p in sorted(stage.rglob("*")) if p.is_file()}
    (stage/"package.sha256").write_text("".join(v+"  "+k+"\n" for k,v in sorted(digest.items())),encoding="ascii",newline="\n")
    digest["package.sha256"]=sha(stage/"package.sha256")
    archive=out/"depth-interior-direction-3to9.tar.xz"
    with tarfile.open(archive,"x:xz",preset=6) as tar:
        for name in sorted(digest):
            f=stage/name
            info=tarfile.TarInfo(name);info.mode=0o644;info.size=f.stat().st_size
            with f.open("rb") as stream:tar.addfile(info,stream)
    with tarfile.open(archive,"r|xz") as tar:
        got={}
        for member in tar:
            with tar.extractfile(member) as s:got[member.name]=hashlib.file_digest(s,"sha256").hexdigest()
        require(got==digest,"archive readback failed")
    receipt={"archive":archive.name,"sha256":sha(archive),"bytes":archive.stat().st_size,"files":digest}
    (out/"delivery.json").write_bytes((json.dumps(receipt,indent=2)+"\n").encode())
    print(receipt["sha256"],receipt["bytes"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("data","audits","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();package(a.data,a.audits,a.out)
