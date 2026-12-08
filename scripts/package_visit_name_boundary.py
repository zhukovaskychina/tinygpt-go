"""Freeze a lightweight name-boundary objective and gate runner on the previously released 144-row worker."""
import io
import json
import tarfile
from pathlib import Path

import run_visit_name_boundary_gate as driver


ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/"out/per-visit-name-ending-engine-20261202-v1"
NAMES=("run_visit_name_boundary_gate.py","compare_visit_boundary_arms.py",
       "visit_name_boundary_loss.py","boundary_four_sampler.py","score_name_end_boundary.py","measure_twohop_direction_response.py")


def main():
    folder=DEST/"engine"
    folder.mkdir()
    for name in NAMES:
        (folder/name).write_bytes((ROOT/"scripts"/name).read_bytes())
    course=driver.aux.Course(ROOT/"data/reasoning-diagnostics/name-end-boundary-v1/train.jsonl")
    doc=dict(schema="per-visit-ending-control-v1",deployment=False,native_rows=144,auxiliary_readouts=4,denominator=4,
             permitted_strength=[0.0,.25],control_engine=driver.VISIT_LOCK,numerical_worker=driver.WORKER_LOCK,
             boundary_files=driver.BOUNDARY_FILES,source_sha256=driver.aux.TRAIN_SHA,
             files={n:driver.aux.sha(folder/n) for n in NAMES},draws=driver.trace(course,(256,1000,3000,6000)),
             match=dict(parent="S1024",same_physical_144=True,same_three_teachers=True,native_gates=17,
                        primary="focus/copy/3, two strict native answers among 192 matched pairs",
                        terminal_step=6000,earlier_descriptive=[256,1000,3000],
                        descriptive_pass="gain at least one primary pair, nondecreasing 48-question family count, original retention gates pass, no matched drop >5pp in enrolled stability metrics",
                        guard_metrics=["six-capability","unchanged-partner controls","mixed-length/dev-novel",
                                       "small-open/rows,groups,format","paired-open/all12","degree-h2/all24"],
                        decision="An effect on names is independent of learning two-hop transfer; report scores and CE for both."))
    (folder/"boundary-engine-lock.json").write_bytes((json.dumps(doc,indent=2,ensure_ascii=False)+"\n").encode())
    output=DEST/"visit-name-ending-engine-v1.tar.xz"
    with tarfile.open(output,"x:xz",preset=6) as arc:
        for f in sorted(folder.iterdir()):
            data=f.read_bytes()
            entry=tarfile.TarInfo(f.name)
            entry.size=len(data)
            arc.addfile(entry,io.BytesIO(data))
    with tarfile.open(output,"r:xz") as arc:
        for f in folder.iterdir():
            assert arc.extractfile(f.name).read()==f.read_bytes()
    print(output,driver.aux.sha(output),driver.aux.sha(folder/"boundary-engine-lock.json"))


if __name__=="__main__":
    main()
