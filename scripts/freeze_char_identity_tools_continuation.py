"""Freeze the C-v2 incremental tar.xz against the original A and approved char-diagnostic references."""
import argparse
import io
import json
from pathlib import Path
import tarfile

from freeze_char_identity_continuation import CHAR, ROOT, archive_refs
from run_char_identity_continuation import BUNDLE, CHAR_STAGES, digest, read, require_hash


def build(dest):
    old=ROOT/"out/char-foundation-continuation-20261202-v1/lock.json"
    require_hash(old,"50b2e5b47e0eadff12d80f94af34da58b5d27392f040ffe712c9308a3c54780c")
    lock=read(old)
    supplement=ROOT/"data/multihop-six-replay/tool-supplement-v1"
    audit=read(supplement/"audit.json")
    require_hash(supplement/"supplement.jsonl",audit["supplement_sha256"])
    files={f"train-{s}.jsonl":CHAR/f"train-{s}.jsonl" for s in CHAR_STAGES}
    for name in ("run_char_identity_continuation.py","run_char_identity_tools_continuation.py","train_char_identity_tools.py"):
        files[name]=BUNDLE/name
    files.update({"supplement.jsonl":supplement/"supplement.jsonl","supplement-audit.json":supplement/"audit.json"})
    for name,expected in lock["bundle"].items():
        require_hash(files[name],expected)
    lock.update(schema="char-identity-tools-continuation-v2",
                bundle={name:digest(path) for name,path in files.items()},
                a_trainer_origin=lock["a"]["course/scripts/train_binding_course.py"],
                approved_enhanced_replay_sha256=digest(ROOT/"data/multihop-six-replay/v2-public-info-proof/replay.jsonl"))
    data=(json.dumps(lock,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode()
    dest.mkdir(parents=True,exist_ok=False)
    (dest/"lock.json").write_bytes(data)
    packet=dest/"char-identity-tools-continuation-v2.tar.xz"
    with tarfile.open(packet,"x:xz",preset=6,format=tarfile.USTAR_FORMAT) as tf:
        for name,path in sorted(files.items()):
            member=tarfile.TarInfo(name);member.size=path.stat().st_size
            with path.open("rb") as f:
                tf.addfile(member,f)
        member=tarfile.TarInfo("lock.json");member.size=len(data)
        tf.addfile(member,io.BytesIO(data))
    hashes=archive_refs(packet,lambda n:True)
    if hashes!={**lock["bundle"],"lock.json":digest(dest/"lock.json")}:
        raise ValueError("archive readback mismatch")
    report={"file":packet.name,"sha256":digest(packet),"bytes":packet.stat().st_size,"members":hashes}
    (dest/"delivery.json").write_bytes((json.dumps(report,indent=2)+"\n").encode())
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    build(p.parse_args().out)
