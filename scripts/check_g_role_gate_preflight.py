"""Exercise the packaged preflight against the real local C2k and all frozen external files."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"out";DATA=ROOT/"data/reasoning-diagnostics"
EV=OUT/"reasoning-expansion/clean-goal-20261201"


def verify(packet,receipt,h_packet=None,h_degree=None):
    if receipt.exists():raise FileExistsError(receipt)
    def sha(p):
        with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
    lock=json.loads((packet/"g-lock.json").read_bytes());ex=lock["external"]
    with TemporaryDirectory(dir=packet) as temp:
        work=Path(temp)
        def bundle(group,path):
            dest=work/group;dest.mkdir()
            with tarfile.open(path) as t:
                for key in ex[group]:
                    target=dest/key;target.parent.mkdir(exist_ok=True,parents=True);target.write_bytes(t.extractfile(key).read())
            return dest
        engine=bundle("engine",OUT/"single-fact-role-engine-20261202-v1/role-engine-v1.tar.xz")
        matched=bundle("matched",OUT/"matched-binding-names-20261202-v1/matched-binding-names-ac.tar.xz")
        c=work/"c";c.mkdir();a=work/"a";a.mkdir()
        def link(target,src):
            target.parent.mkdir(parents=True,exist_ok=True);target.hardlink_to(src)
        for key in ex["c"]:link(c/key,DATA/"char-identity-course-v1"/key if key.startswith("train-") else ROOT/"data/multihop-six-replay/tool-supplement-v1"/key)
        for k in ex["a"]:
            if k.startswith("curriculum/"):p=DATA/"entity-binding-curriculum-v1"/Path(k).name
            elif k.startswith("partner/"):p=DATA/"name-partner-binding-v1"/Path(k).name
            elif k.startswith("replay/"):p=ROOT/"data/multihop-six-replay/v2-public-info-proof/replay.jsonl"
            elif k.startswith("matrix/"):p=EV/k
            else:p=ROOT/k
            if sha(p)==ex["a"][k]:link(a/k,p)
            else:
                with tarfile.open(EV/"matrix-tools.tar.xz") as t:
                    target=a/k;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(t.extractfile(k).read())
        with tarfile.open(OUT/"one-fact-name-roles-plain-20261202-v2/one-fact-name-roles-v2-plain.tar.xz") as t:
            role=work/"role";role.mkdir()
            for k in ex["role"]:(role/k).write_bytes(t.extractfile(k).read())
        model=work/"parent"/"candidate.step2000.json"
        link(model,EV/"weights/mixed-2026-12-02-004134-char-tools-warmstart-2k.json")
        link(Path(str(model)+".meta.json"),EV/"char-c-10k-final/train/candidate.step2000.json.meta.json")
        cmd=[sys.executable,str(packet/"run_g_role_gate.py"),"preflight","--parent",model,"--parent-sha",lock["six_references"]["C2k"]["weight"],
             "--parent-run",EV/"char-c-10k-final/train/run.json","--out",work/"absent","--lock-sha",sha(packet/"g-lock.json"),"--a",a,
             "--c",c,"--engine",engine,"--matched",matched,"--role",role,"--persona",matched/"persona.json","--bridge",DATA/"entity-bridge-course-v2",
             "--rewire",OUT/"open-degree-rewire-20261202-v1/local-packet"]
        if h_packet is not None:
            cmd[1]=str(h_packet/"run_h_scene_gate.py");cmd[cmd.index("--lock-sha")+1]=sha(h_packet/"h-lock.json")
            cmd.extend(["--parent-kind","C2k","--degree",h_degree])
        result=subprocess.run(list(map(str,cmd)),capture_output=True,encoding="utf8")
        if result.returncode:raise RuntimeError(result.stderr)
        verified=json.loads(result.stdout.splitlines()[-1])
        if (work/"absent").exists():raise AssertionError("preflight created a training output")
        summary={"verified":True,"lock_sha":sha(packet/"g-lock.json"),"verified_external_files":sum(map(len,ex.values())),"parent":verified["parent"],
                 "no_training_output":True}
        if h_packet is not None:
            summary.update(h_lock_sha256=sha(h_packet/"h-lock.json"),geometry=verified["degree_geometry"],
                           role_scope=verified["info"],settings=verified["settings"],external_source_files=verified["source_paths"],
                           tested_entry=sha(h_packet/"run_h_scene_gate.py"),input_file_sha256=sha(model))
            receipt.write_bytes((json.dumps(summary,ensure_ascii=False,indent=2)+"\n").encode());print(json.dumps(summary));return
        tests={}
        for arm,slug in (("E","*bridge-ce-replay-2k.json"),("F","*bridge-evidence-replay-2k.json")):
            src=EV/f"bridge-training-audit-20261202/{arm}";st=src/"step-2000"
            root=work/arm;original=root/"train";original.mkdir(parents=True)
            fixture_model=original/"candidate.step2000.json";link(fixture_model,next((EV/"weights").glob(slug)))
            snapshot=st/"train/candidate.step2000.json.meta.json";link(Path(str(fixture_model)+".meta.json"),snapshot)
            for rel in ("inputs.json",):
                link(root/rel,src/"start"/rel)
            for srcfile in (st/"evaluations/step-2000").rglob("*"):
                if srcfile.is_file() and (srcfile.name=="report.json" or "matrix" in srcfile.parts):link(root/srcfile.relative_to(st),srcfile)
            meta=json.loads(snapshot.read_bytes())
            # Only the terminal record is synthetic when the completed GPU run has not been archived.
            originals=list(src.rglob("run.json"))
            final=next((f for f in originals if json.loads(f.read_bytes()).get("status")=="finished"),None)
            if final:link(original/"run.json",final)
            else:
                fixture={**meta,"status":"finished","steps_done":6000,"finished_at":"fixture","checkpoint_sha256":"f"*64}
                (original/"run.json").write_text(json.dumps(fixture),encoding="utf8")
            armcmd=cmd.copy()
            for key,val in (("--parent",fixture_model),("--parent-sha",meta["checkpoint_sha256"]),("--parent-run",original/"run.json")):
                armcmd[armcmd.index(key)+1]=val
            checked=subprocess.run(list(map(str,armcmd)),capture_output=True,encoding="utf8")
            if checked.returncode:raise RuntimeError(checked.stderr)
            out=json.loads(checked.stdout.splitlines()[-1])
            tests[arm]={"checkpoint_sha256":out["parent"]["checkpoint_sha256"],"frozen_matrix_raw":out["parent"]["matrix_raw"],
                        "terminal_record":"actual" if final else "synthetic fixture","all_other_input_files":"actual"}
        summary["ef_validation"]=tests
        receipt.write_bytes((json.dumps(summary,ensure_ascii=False,indent=2)+"\n").encode())
        print(json.dumps(summary))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--packet",type=Path,required=True)
    parser.add_argument("--receipt",type=Path,required=True);parser.add_argument("--h-packet",type=Path);parser.add_argument("--h-degree",type=Path)
    args=parser.parse_args()
    if (args.h_packet is None)!=(args.h_degree is None):parser.error("supply both H packet and H degree root")
    verify(args.packet.resolve(),args.receipt,args.h_packet.resolve() if args.h_packet else None,args.h_degree.resolve() if args.h_degree else None)
