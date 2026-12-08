"""Freeze an audited K-v2 graph pack, scorer, and verified standalone archive."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile

from verify_role_expansion import read, require, sha


ROOT=Path(__file__).resolve().parents[1]


def write(p,obj):
    with p.open("x",encoding="utf8",newline="\n") as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write("\n")


def package(source,out):
    audit=out/"audit.json";receipt=read(audit);manifest=read(source/"manifest.json")
    require(receipt["verified"] and receipt["manifest_sha256"]==sha(source/"manifest.json") and
            all(receipt["files"][k]==sha(source/(k+".jsonl")) for k in ("train","open","fit")),"stale audit")
    files={p.name:p for p in source.iterdir() if p.is_file()}
    scorer=ROOT/"scripts/eval_twohop_paired_structures_v2.py"
    helper=ROOT/"scripts/eval_binding_multihop.py"
    require(sha(scorer)=="8cbe8db69385af07cd64cd79cd2905b2d9016d17063ee0edf29ccc520f5bc8b3" and
            sha(helper)=="fd3e6ae0c4f518a05c2f75b4d2ca1b33935df533f91708ba742d3017855ad9de","unregistered scorer")
    files.update({"eval_twohop_paired_structures.py":scorer,"eval_binding_multihop.py":helper,"audit.json":audit,
                  "twohop_direction_worlds.py":ROOT/"scripts/twohop_direction_worlds.py"})
    require(sha(files["twohop_direction_worlds.py"])==manifest["direction_geometry"],"wrong graph module")
    sums={k:sha(v) for k,v in sorted(files.items())}
    lock=out/"files.json"
    write(lock,{"files":sums,"deployment":False,"generator_sha256":manifest["generator_sha256"],
                "direction_geometry":manifest["direction_geometry"],"new_graph_training_data":"train.jsonl"})
    files["files.json"]=lock
    archive=out/"twohop-paired-structure-k-v2.tar.xz"
    with tarfile.open(archive,"x:xz",preset=6,format=tarfile.USTAR_FORMAT) as tar:
        for name,path in sorted(files.items()):
            data=path.read_bytes();info=tarfile.TarInfo(name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
    new=out/"extracted"
    new.mkdir()
    with tarfile.open(archive,"r:xz") as restored:
        require(set(restored.getnames())==set(files),"archive inventory mismatch")
        for name,p in files.items():
            raw=restored.extractfile(name).read()
            require(hashlib.sha256(raw).hexdigest()==sha(p),"archive read-back differs: "+name)
            (new/name).write_bytes(raw)
    info={"archive":sha(archive),"lock":sha(lock),"bytes":archive.stat().st_size,"manifest":sha(source/"manifest.json"),
          "scenes":sha(source/"scenes.json"),"audit":sha(audit),"scorer":sha(scorer)}
    write(out/"delivery.json",info);print(json.dumps(info))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();package(a.source,a.out)
