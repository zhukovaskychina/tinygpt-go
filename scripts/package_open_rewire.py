"""Package the audited open rewiring questions and greedy scorer into one standalone transfer."""
import argparse
import io
import json
from pathlib import Path
import tarfile

from prepare_open_rewire import sha


ROOT=Path(__file__).resolve().parents[1]


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--out",required=True,type=Path);a=ap.parse_args()
    source=ROOT/"data/reasoning-diagnostics/open-degree-rewire-v1"
    scripts=ROOT/"scripts"
    files={n:source/n for n in ("cases.jsonl","manifest.json","names-by-scene.json")}
    for name in ("eval_open_rewire.py","prepare_open_rewire.py","eval_binding_multihop.py",
                 "recheck_open_rewire_names.py","audit_held_name_exposure.py","audit_multihop_answer.py"):
        files[name]=scripts/name
    files["persona.json"]=ROOT/"data/persona/rabbit.json"
    a.out.mkdir(parents=True,exist_ok=False)
    hashes={k:sha(v) for k,v in files.items()}
    index=(json.dumps(hashes,indent=2,sort_keys=True)+"\n").encode()
    archive=a.out/"open-degree-rewire-v1.tar.xz"
    with tarfile.open(archive,"x:xz",format=tarfile.USTAR_FORMAT,preset=6) as tf:
        for k,p in sorted(files.items()):
            member=tarfile.TarInfo(k);member.size=p.stat().st_size
            with p.open("rb") as f:tf.addfile(member,f)
        member=tarfile.TarInfo("files.json");member.size=len(index);tf.addfile(member,io.BytesIO(index))
    import hashlib
    with tarfile.open(archive,"r:xz") as tf:
        expected=json.load(tf.extractfile("files.json"))
        actual={k:hashlib.file_digest(tf.extractfile(k),"sha256").hexdigest() for k in expected}
        if actual!=hashes:raise ValueError("archive readback mismatch")
    report={"file":archive.name,"sha256":sha(archive),"bytes":archive.stat().st_size,"files":hashes}
    (a.out/"delivery.json").write_bytes((json.dumps(report,indent=2)+"\n").encode());print(report["sha256"],report["bytes"])


if __name__=="__main__":main()
