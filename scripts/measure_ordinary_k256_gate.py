"""Apply the frozen three-logit scorer to ordinary G-K256 after native panels are complete."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

BASE=Path("/root/autodl-tmp");OUT=BASE/"ordinary-G-K256-answer-change-20261202-v1"
RUN=BASE/"ordinary-twohop-from-retained-G-20261202-v1"
W=RUN/"train/candidate.step256.json"
SCORE=BASE/"twohop-answer-change-native-20261202-v1.py"
WT="32234c66e61a10d4abecf2fa0a80d43e09905297898e3b0631188af08a82bbd8"
SRC="f081d12acdb00ba406e1a3a65bbf72c24bf4fafc3c78f493379a84c35208dafc"


def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def now():return datetime.now().astimezone().isoformat(timespec="seconds")


def run():
    OUT.mkdir(exist_ok=False)
    side=Path(str(W)+".meta.json")
    record={"started_at":now(),"deployment":False,"ordinary_G_K256":str(W),"step":256,"panels":{}}
    try:
        if sha(W)!=WT or sha(SCORE)!=SRC or json.loads(side.read_bytes())["checkpoint_sha256"]!=WT:
            raise ValueError("wrong selected checkpoint or scorer")
        os.environ["CUDA_VISIBLE_DEVICES"]=""
        record.update(weight_sha256=WT,sidecar_sha256=sha(side),scorer_sha256=SRC,device="cpu",threads=3)
        for split in ("fit","open"):
            location=RUN/f"evaluations/step-256/paired-{split}/attempt-1"
            print(now(),split,"waiting for existing free-generation summary",flush=True)
            deadline=time.monotonic()+1800
            while not (location/"summary.json").is_file():
                if time.monotonic()>deadline:raise TimeoutError("missing native panel "+str(location))
                time.sleep(3)
            # Published summary is written after the full raw file; enforce the recorded digest.
            doc=json.loads((location/"summary.json").read_bytes())
            if sha(location/"raw.jsonl")!=doc["raw_sha256"]:raise ValueError("native raw changed")
            native=OUT/f"native-{split}";native.mkdir()
            for n in ("raw.jsonl","summary.json","inputs.json"):shutil.copyfile(location/n,native/n)
            dest=OUT/("K256-"+split)
            print(now(),split,"started CPU teacher forcing",flush=True)
            subprocess.run([sys.executable,"-u",str(SCORE),"--model",str(W),"--original",str(native),
                "--pack",str(BASE/"twohop-paired-K-course-20261202-v2"),"--tools",str(BASE/"multihop-clean-20261201/tools"),
                "--persona","/root/runs/elementary-20m-runs/persona.json","--out",str(dest),
                "--device","cpu","--cpu-threads","3"],check=True)
            summary=json.loads((dest/"summary.json").read_bytes())
            record["panels"][split]={"finished_at":now(),"raw":sha(native/"raw.jsonl"),"pairs":summary["pairs_sha256"],
                                      "logits":summary["logits_sha256"],"max_teacher_ce_difference":summary["max_ce_delta"]}
            print(now(),split,"complete",flush=True)
        record["finished_at"]=now();target="completion.json"
    except BaseException as e:
        record.update(stopped_at=now(),error=repr(e))
        (OUT/"failure.json").write_text(json.dumps(record,indent=2)+"\n");raise
    (OUT/target).write_text(json.dumps(record,indent=2)+"\n")


if __name__=="__main__":run()
