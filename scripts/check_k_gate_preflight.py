"""Exercise packaged K against the actual G6k, original sidecar/run, and all frozen local sources."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from freeze_k_paired_gate import ROOT,OUT,H,I,TOOL,DATA
from train_k_paired_structures import check,digest,load


def verify(k_engine,receipt,graph_root):
    ev=OUT/"reasoning-expansion/clean-goal-20261201"
    g=load(H/"g-role-v2/g-lock.json");external=g["external"]
    with TemporaryDirectory(dir=k_engine.parent) as td:
        work=Path(td)
        def hardlink(p,f):
            p.parent.mkdir(exist_ok=True,parents=True)
            try:p.hardlink_to(f)
            except OSError:
                import shutil
                shutil.copyfile(f,p)
        def unpack(group,archive):
            d=work/group;d.mkdir()
            with tarfile.open(archive) as t:
                for n in external[group]:
                    p=d/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(t.extractfile(n).read())
            return d
        e=unpack("engine",OUT/"single-fact-role-engine-20261202-v1/role-engine-v1.tar.xz")
        matched=unpack("matched",OUT/"matched-binding-names-20261202-v1/matched-binding-names-ac.tar.xz")
        a=work/"a";c=work/"c"
        for key in external["c"]:
            source=DATA/"char-identity-course-v1" if key.startswith("train-") else ROOT/"data/multihop-six-replay/tool-supplement-v1"
            hardlink(c/key,source/key)
        for key,expected in external["a"].items():
            if key.startswith("curriculum/"):p=DATA/"entity-binding-curriculum-v1"/Path(key).name
            elif key.startswith("partner/"):p=DATA/"name-partner-binding-v1"/Path(key).name
            elif key.startswith("replay/"):p=ROOT/"data/multihop-six-replay/v2-public-info-proof/replay.jsonl"
            elif key.startswith("matrix/"):p=ev/key
            else:p=ROOT/key
            if digest(p)==expected:hardlink(a/key,p)
            else:
                with tarfile.open(ev/"matrix-tools.tar.xz") as t:
                    dst=a/key;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(t.extractfile(key).read())
        gterm=ev/"single-fact-role-G-audit-20261202/terminal"
        model=work/"named/candidate.json";model.parent.mkdir()
        parent=ev/"weights/mixed-2026-12-02-015954-single-fact-role-6k.json"
        hardlink(model,parent);hardlink(Path(str(model)+".meta.json"),gterm/"train/run.json")
        args=[sys.executable,k_engine/"run_k_paired_gate.py","preflight","--h",H,"--degree",H.parent/"degree",
              "--parent-kind","G","--parent",model,"--parent-run",gterm/"train/run.json","--parent-sha",digest(parent),
              "--lock-sha",digest(k_engine/"k-lock.json"),"--a",a,"--c",c,"--role",OUT/"one-fact-name-roles-plain-20261202-v2/cpu-packet",
              "--matched",matched,"--persona",matched/"persona.json","--engine",e,"--pack",I,"--mix",OUT/"one-fact-mixed-length-audit-20261202-v1/extracted",
              "--graph",graph_root,"--tool-plan",TOOL,"--bridge",DATA/"entity-bridge-course-v2",
              "--rewire",OUT/"open-degree-rewire-20261202-v1/local-packet","--out",work/"never-created"]
        proc=subprocess.run(list(map(str,args)),encoding="utf8",capture_output=True)
        check(proc.returncode==0,proc.stderr)
        reg=json.loads(proc.stdout.splitlines()[-1])
        check(not (work/"never-created").exists() and reg["parent"]["step"]==6000 and
              reg["source_sha256"]==load(k_engine/"k-lock.json")["source_sha256"],"expected registered real parent/sources")
        with receipt.open("x",encoding="utf8",newline="\n") as f:
            json.dump({"no_training_output":True,"deployment":False,"registration":reg,"engine_sha256":digest(k_engine/"k-lock.json"),
                       "original_g_run_sha256":digest(gterm/"train/run.json"),"settings":reg["settings"]},f,ensure_ascii=False,indent=2);f.write("\n")
        print(receipt,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--engine",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--graph",type=Path,default=OUT/"twohop-paired-structure-k-v1/extracted")
    a=p.parse_args();verify(a.engine.resolve(),a.out.resolve(),a.graph.resolve())
