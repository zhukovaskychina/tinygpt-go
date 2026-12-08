"""Package the one-fact course, independent audit and standalone free-generation scorer."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile


def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def main():
    home=Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--pack",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();audit=json.loads((a.pack/"audit.json").read_bytes());manifest=a.pack/"manifest.json"
    if not audit["verified"] or audit["manifest_sha256"]!=sha(manifest):raise ValueError("missing audit for manifest")
    files={k:a.pack/k for k in ("train.jsonl","dev-known.jsonl","dev-novel.jsonl","manifest.json","reservation-recheck.json","audit.json")}
    config=json.loads(manifest.read_bytes())
    if "public_panel_exclusion_sha256" in config:
        panel=a.pack/"public-panel-exclusion.json"
        if sha(panel)!=config["public_panel_exclusion_sha256"]:raise ValueError("stale public panel audit")
        files[panel.name]=panel
    files["persona.json"]=home/"data/persona/rabbit.json"
    for k in ("eval_one_fact_name_roles.py","eval_binding_multihop.py"):files[k]=home/"scripts"/k
    hashes={k:sha(p) for k,p in files.items()}
    if hashes["eval_one_fact_name_roles.py"]!=audit["judge_sha256"]:raise ValueError("scorer was changed after review")
    schema=config["schema"]
    if schema not in ("one-fact-name-roles-v1","one-fact-name-roles-v2-plain"):raise ValueError("unknown data version")
    a.out.mkdir(parents=True,exist_ok=False);dest=a.out/(schema+".tar.xz")
    with tarfile.open(dest,"x:xz",preset=6,format=tarfile.USTAR_FORMAT) as tar:
        for k,path in sorted(files.items()):
            m=tarfile.TarInfo(k);m.size=path.stat().st_size
            with path.open("rb") as f:tar.addfile(m,f)
        raw=(json.dumps(hashes,indent=2,sort_keys=True)+"\n").encode()
        m=tarfile.TarInfo("files.json");m.size=len(raw);tar.addfile(m,io.BytesIO(raw))
    with tarfile.open(dest,"r:xz") as tar:
        for k,v in hashes.items():
            if hashlib.file_digest(tar.extractfile(k),"sha256").hexdigest()!=v:raise ValueError("archive readback mismatch")
    result={"bytes":dest.stat().st_size,"sha256":sha(dest),"files":hashes}
    (a.out/"delivery.json").write_bytes((json.dumps(result,indent=2)+"\n").encode());print(result["bytes"],result["sha256"])


if __name__=="__main__":main()
