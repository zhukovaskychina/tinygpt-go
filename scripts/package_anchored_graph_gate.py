"""Freeze the 11-source training-only S/K comparison with the unmodified K-v2 evaluation function."""
import argparse
import ast
import builtins
import hashlib
import json
from pathlib import Path
import shutil
import symtable
import tarfile
from package_k_pair_objective import BASE,BASE_LOCK,digest,write_json

ROOT=Path(__file__).resolve().parents[1]
S_DIR=ROOT/"out/anchored-role-repair-S-engine-20261202-v2"
S_LOCK="beee3bb41f959b373494631ea0ffc7e6ee75132cfc7a8042c9f187d82f5366fd"
PROOF=ROOT/"out/anchored-S-plus-K-144-sampler-20261202-v1/sampler-audit.json"
PROOF_SHA="f1d6edbb610fa38bd3e1cdc107c924a16b865120d6726c34f04a9c193087830c"


def build(out):
    if digest(BASE/"k-lock.json")!=BASE_LOCK or digest(S_DIR/"files.json")!=S_LOCK or digest(PROOF)!=PROOF_SHA:
        raise ValueError("the S/K releases or independent 6000-step audit changed")
    folder=out/"engine";folder.mkdir(parents=True,exist_ok=False)
    for directory,filename in ((BASE,"k-lock.json"),(S_DIR,"files.json")):
        raw=json.loads((directory/filename).read_bytes()); entries=raw.get("engine_files",raw.get("files"))
        for name,expected in entries.items():
            if digest(directory/name)!=expected:raise ValueError(name)
            shutil.copyfile(directory/name,folder/name)
        shutil.copyfile(directory/filename,folder/("s-release.json" if filename=="files.json" else filename))
    shutil.copyfile(PROOF,folder/"sampler144.json")
    for name in ("run_anchored_graph_gate.py","train_anchored_graph.py"):
        shutil.copyfile(ROOT/"scripts"/name,folder/name)
    source=(BASE/"run_k_paired_gate.py").read_text(encoding="utf8")
    fn=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=="evaluate")
    evaluation=("import json\nfrom run_k_paired_gate import BUNDLE, check, load, digest, fixed_name_floors\n"
                "from run_anchored_graph_gate import exposure\n\n"+ast.get_source_segment(source,fn)+"\n")
    expected=ast.dump(fn)
    assert ast.dump(ast.parse(evaluation).body[-1])==expected
    symbols=symtable.symtable(evaluation,"gate","exec")
    available=set(dir(builtins))|set(symbols.get_identifiers())
    def verify_scope(scope):
        for name in scope.get_symbols():
            if name.is_global() and name.is_referenced() and name.get_name() not in available:
                raise ValueError("missing gate dependency: "+name.get_name())
        for child in scope.get_children():verify_scope(child)
    verify_scope(symbols)
    (folder/"anchored_graph_k_evaluation.py").write_bytes(evaluation.encode("utf8"))
    lock={"k_lock_sha256":BASE_LOCK,"s_release_sha256":S_LOCK,"pre_registered_sampler_sha256":PROOF_SHA,
          "original_evaluate_function_sha256":hashlib.sha256(ast.get_source_segment(source,fn).encode()).hexdigest(),
          "s1024":"8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b",
          "batch":144,"original_s":120,"graph":24,"step_zero_or_new_regressions_stop":True,"deployment":False,
          "lr":1e-5,"gate_steps":[256,1000,3000,6000],
          "files":{f.name:digest(f) for f in sorted(folder.iterdir())}}
    write_json(folder/"study-lock.json",lock)
    packet=out/"anchored-S-plus-K-144-v2.tar.xz"
    with tarfile.open(packet,"x:xz",preset=6) as t:
        for p in sorted(folder.iterdir()):
            info=tarfile.TarInfo(p.name);info.size=p.stat().st_size
            with p.open("rb") as fp:t.addfile(info,fp)
    with tarfile.open(packet) as t:
        assert set(t.getnames())=={p.name for p in folder.iterdir()} and len(t.getnames())==len(set(t.getnames()))
        for n in t.getnames():assert hashlib.sha256(t.extractfile(n).read()).hexdigest()==digest(folder/n)
    result={"archive":packet.name,"bytes":packet.stat().st_size,"sha256":digest(packet),"study_lock_sha256":digest(folder/"study-lock.json"),
        "k_lock_sha256":BASE_LOCK,"s_lock_sha256":S_LOCK,"sampler_sha256":PROOF_SHA}
    write_json(out/"delivery.json",result);return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    print(json.dumps(build(p.parse_args().out),indent=2))
