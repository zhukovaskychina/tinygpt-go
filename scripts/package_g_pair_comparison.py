"""Attach the exact registered G acquisition gate to the frozen changing-pair training comparison."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
from package_k_pair_objective import changed, digest, write_json

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"out/twohop-changing-pair-comparison-20261202-v1/engine"
ORDINARY=ROOT/"scripts/run_twohop_from_retained_g.py"
ORDINARY_SHA="873033e71599b90cd9ca0f90b1d5d0f23d14ee55d0e8c29ffc3f9cc21337751a"
COMPARISON_LOCK="02811e4187263dc06b4a33080cf3dcaf8d590249e652b92fd7c0d3cf9f4f72c8"
K_PLAIN_LOCK="6ceb1d23b4a5b9b8646bcd82c2f4df14e6227e84ee73502c5f8b0064127f271c"


def wrapper():
    original=ORDINARY.read_text(encoding="utf8")
    text=changed(original,'ENGINE = Path("/root/autodl-tmp/twohop-paired-K-engine-20261202-v2")','ENGINE = Path(__file__).resolve().parent')
    text=changed(text,K_PLAIN_LOCK,COMPARISON_LOCK)
    text=changed(text,"    import run_k_paired_gate as k",'''    import argparse, json
    import run_k_pair_logodds_gate as k
    check_args=argparse.ArgumentParser(add_help=False)
    check_args.add_argument("--g-control-lock-sha",required=True)
    checks,remaining=check_args.parse_known_args()
    sys.argv[1:]=remaining
    policy=ENGINE/"g-comparison-lock.json"
    k.check(k.digest(policy)==checks.g_control_lock_sha,"wrong named G comparison release")
    k.check_files(ENGINE,json.loads(policy.read_bytes())["files"])''')
    text=changed(text,'               inherited_name_targets=initial,','''               comparison_lock_sha256=checks.g_control_lock_sha,
               ordinary_control_sha256=k.digest(ENGINE/"ordinary-g-control.py"),
               inherited_name_targets=initial,''')
    text=changed(text,"            from train_k_paired_structures import train",
                 "            if a.pair_weight:\n                from train_k_pair_logodds import train\n"
                 "            else:\n                from train_k_paired_structures import train")
    return text


def build(dest):
    if digest(ORDINARY)!=ORDINARY_SHA or digest(BASE/"k-lock.json")!=COMPARISON_LOCK:
        raise ValueError("ordinary GPU control or underlying comparison release changed")
    old=json.loads((BASE/"k-lock.json").read_bytes())
    folder=dest/"engine";folder.mkdir(parents=True,exist_ok=False)
    for name,expected in {**old["engine_files"],"k-lock.json":COMPARISON_LOCK}.items():
        if digest(BASE/name)!=expected:
            raise ValueError(name)
        shutil.copyfile(BASE/name,folder/name)
    shutil.copyfile(ORDINARY,folder/"ordinary-g-control.py")
    source=wrapper();compile(source,"run_g_pair_logodds.py","exec")
    (folder/"run_g_pair_logodds.py").write_bytes(source.encode("utf8"))
    lock={"ordinary_gpu_control_sha256":ORDINARY_SHA,"ordinary_k_lock_sha256":K_PLAIN_LOCK,
          "k_lock_sha256":COMPARISON_LOCK,"ordinary_gate_steps":[0,256,1000,3000,6000],
          "ordinary_init":"f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72",
          "ordinary_inherited_I_name_deficits":21,"disabled_coefficient":0.0,"comparison_coefficient":0.1,
          "files":{p.name:digest(p) for p in sorted(folder.iterdir())}}
    write_json(folder/"g-comparison-lock.json",lock)
    packet=dest/"K-G6k-changing-pair-comparison-v1.tar.xz"
    with tarfile.open(packet,"x:xz",preset=6) as t:
        for p in sorted(folder.iterdir()):
            member=tarfile.TarInfo(p.name);member.size=p.stat().st_size
            with p.open("rb") as f:t.addfile(member,f)
    with tarfile.open(packet) as t:
        assert len(t.getnames())==len(set(t.getnames()))==len(list(folder.iterdir()))
        assert all(hashlib.sha256(t.extractfile(m).read()).hexdigest()==digest(folder/m) for m in t.getnames())
    report={"archive":packet.name,"bytes":packet.stat().st_size,"sha256":digest(packet),"g_lock_sha256":digest(folder/"g-comparison-lock.json"),
            "k_lock_sha256":COMPARISON_LOCK,"gpu_ordinary_control_sha256":ORDINARY_SHA,"wrapper_sha256":digest(folder/"run_g_pair_logodds.py")}
    write_json(dest/"delivery.json",report)
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    print(json.dumps(build(p.parse_args().out),indent=2))
