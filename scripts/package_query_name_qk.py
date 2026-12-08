"""Release a small delta for the matched S1024 triad-only study after CPU equivalence and gradient checks."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import tarfile

from verify_role_expansion import ROOT,read,require,sha
from package_small_query_triad import write

OUT=ROOT/"out"
DEST=OUT/"query-name-qk-training-only-20261202-v1"
PLAIN=OUT/"anchored-S-plus-small-graph-144-engine-20261202-v1"
REF=OUT/"anchored-small-triad-training-audit-20261202-v1/step-0/inputs.json"
EQUAL=OUT/"small-query-equal-degree-release-20261202-v1"


def package(out):
    native=read(out/"native.json")
    paper=read(OUT/"query-name-qk-firstdraw-independent-20261202-v1/audit.json")
    plain=read(PLAIN/"delivery.json")
    require(native["selected_zero_based"]==dict(layer=3,head=8) and native["optimizer_updates"]==0 and
            native["source_files"]["query_name_qk_loss.py"]==paper["inputs"]["query_name_qk_loss.py"]==sha(ROOT/"scripts/query_name_qk_loss.py"),
            "auxiliary source does not match the two gradient fixtures")
    require(sha(REF)=="4afa459787b8600ceb4af07b782eb742d40e5cfea421a432e6e9a38bd5a73ab1" and
            read(REF)==read(PLAIN/"real-S1024-preflights.json")["triad-only"]["registration"],"wrong plain recipe")
    smoke=out/"cpu-native-control.log"
    require("OK" in smoke.read_text(encoding="utf8") and "test_zero_reproduces_plain_and_active_changes_only_learning" in smoke.read_text(encoding="utf8"),
            "missing two-step numerical training experiment")
    files={name:ROOT/"scripts"/name for name in ("run_qk_small_gate.py","qk_small_training.py","query_name_qk_loss.py",
            "score_fixed_query_name_head.py","probe_equal_degree_name_attention.py","test_query_name_qk_loss.py")}
    files.update({"plain-registration.json":REF,"head-selection-and-gradient.json":out/"native.json",
                  "first-draw-gradient.json":OUT/"query-name-qk-firstdraw-independent-20261202-v1/audit.json",
                  "analytic-gradient.json":OUT/"query-name-qk-independent-20261202-v1/audit.json",
                  "zero-native-optimizer.log":smoke})
    fixed=out/"S1024-fixed-head-open"
    obs=read(fixed/"inputs.json")
    require(obs["scorer"]==sha(files["score_fixed_query_name_head.py"]) and
            obs["model"]==read(REF)["parent"]["checkpoint_sha256"] and obs["full_panel"] and
            read(fixed/"summary.json")["raw_sha256"]==sha(fixed/"raw.jsonl"),"wrong original native head reference")
    files["S1024-fixed-head-reference.json"]=fixed/"summary.json"
    folder=out/"engine"
    folder.mkdir()
    for n,p in files.items():
        shutil.copyfile(p,folder/n)
    lock=dict(schema="S144-training-only-mid-QK-v1",deployment=False,files={n:sha(p) for n,p in sorted(files.items())},
              selected_layer_zero_based=3,selected_head_zero_based=8,primary_weight=.10,control_weight=0,scheduled_graph_rows=24,
              supervised_query_entities_per_step=48,plain_engine_lock=plain["triad_study_lock_sha256"],
              sampler=plain["sampler_sha256"],equal_degree_lock=read(EQUAL/"delivery.json")["lock"],calibration=sha(out/"native.json"),
              triad_train=native["train_sha256"],model_implementation=obs["torch_gpt"],row_encoding=obs["torch_train"])
    write(folder/"qk-lock.json",lock)
    packet=out/"qk-small-triad-delta-v1.tar.xz"
    with tarfile.open(packet,"x:xz",preset=6,format=tarfile.USTAR_FORMAT) as arc:
        for p in sorted(folder.iterdir()):
            raw=p.read_bytes()
            info=tarfile.TarInfo(p.name)
            info.size=len(raw)
            arc.addfile(info,io.BytesIO(raw))
    with tarfile.open(packet) as arc:
        require(set(arc.getnames())=={p.name for p in folder.iterdir()},"archive member inventory")
        for name in arc.getnames():
            require(hashlib.sha256(arc.extractfile(name).read()).hexdigest()==sha(folder/name),"archive member checksum")
    receipt=dict(archive=packet.name,sha256=sha(packet),bytes=packet.stat().st_size,lock=sha(folder/"qk-lock.json"),
                 base=plain["triad_study_lock_sha256"],equal=lock["equal_degree_lock"])
    write(out/"delivery.json",receipt)
    print(json.dumps(receipt))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=DEST)
    package(p.parse_args().out)
