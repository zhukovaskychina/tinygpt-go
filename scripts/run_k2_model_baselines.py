"""Run the two registered ancestor checkpoints through full K-v2 fit and open evaluation, serially."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys


BASE=Path("/root/autodl-tmp")
PACK=BASE/"twohop-paired-K-course-20261202-v2"
TOOLS=BASE/"multihop-clean-20261201/tools"
PERSONA=Path("/root/runs/elementary-20m-runs/persona.json")
MODELS={
    "G6k":(BASE/"single-fact-role-G-20261202-v1/train/candidate.json",
           "f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72",6000),
    "I2k":(BASE/"expanded-name-role-I-20261202-v1/train/candidate.step2000.json",
           "bde933f914c5e5dd26b85faccff997514586b8177c93e9b4623a83cc1a301bb6",2000),
}


def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def write(p,x):
    p.write_bytes((json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def require(x,msg):
    if not x:raise ValueError(msg)


def run(out,batch):
    out.mkdir(exist_ok=False)
    start=now();receipts={};phase="preflight"
    try:
        manifest=PACK/"files.json"
        require(sha(manifest)=="cb7b5213a79cea57e788b1f879b28653e156759f90407a987295682937df1a20","wrong K2 lock")
        for p,h in json.loads(manifest.read_bytes())["files"].items():require(sha(PACK/p)==h,"K2 SHA drift "+p)
        require(sha(PERSONA)=="8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888","persona changed")
        for name,h in (("torch_gpt.py","0ddce756da3fb498ec33e0485345cea20478e6c3487bb3083aa559ed748f8b15"),
                       ("torch_train.py","9d97cdcd93ccc85e93c8d410e9d224ad4423752bea1dc468e7b74e4f7ec11158")):
            require(sha(TOOLS/name)==h,"wrong frozen model implementation")
        for label,(path,h,step) in MODELS.items():
            side=Path(str(path)+".meta.json");meta=json.loads(side.read_bytes())
            require(sha(path)==h==meta["checkpoint_sha256"] and meta["steps_done"]==step and meta["deployment"] is False,
                    "ancestor identity differs")
            receipts[label]={"model":str(path),"weight_sha256":h,"sidecar_sha256":sha(side),"selected_step":step}
        write(out/"registry.json",{"started_at":start,"deployment":False,"model_receipts":receipts,"batch":batch,
             "tokens":32,"pack_lock":sha(manifest),"runner_sha256":sha(Path(__file__)),"persona_sha256":sha(PERSONA),"device":"cuda"})
        print(f"ancestor_baselines_started_at={start} device=cuda batch={batch}",flush=True)
        finished={}
        for label,(path,h,_) in MODELS.items():
            for split in ("fit","open"):
                phase=label+"-"+split; sub=out/phase
                print(f"panel_started_at={now()} phase={phase}",flush=True)
                cmd=[sys.executable,"-u",str(PACK/"eval_twohop_paired_structures.py"),"--pack",str(PACK),"--tools",str(TOOLS),
                    "--persona",str(PERSONA),"--model",str(path),"--out",str(sub),"--split",split,"--tokens","32",
                    "--device","cuda","--batch-size",str(batch)]
                subprocess.run(cmd,check=True)
                result=json.loads((sub/"summary.json").read_bytes());inp=json.loads((sub/"inputs.json").read_bytes())
                require(inp["model"]==h and inp["cases"]==sha(PACK/(split+".jsonl")) and result["row_count"]==1536 and
                        result.get("full_panel") is True and result["scenes"]==128 and result["raw_sha256"]==sha(sub/"raw.jsonl"),"partial panel")
                finished[phase]={"completed_at":now(),"results_sha256":sha(sub/"summary.json"),"raw_sha256":result["raw_sha256"],
                    "all12":result["strict_groups"]["all/all12"],"direction_all12":result["strict_groups"]["direction/all12"],
                    "rewire_all12":result["strict_groups"]["rewire/all12"]}
                print(f"panel_finished_at={now()} phase={phase} all12={finished[phase]['all12']}",flush=True)
        write(out/"completion.json",{"started_at":start,"finished_at":now(),"deployment":False,"panels":finished})
        print("finished_at="+now(),flush=True)
    except BaseException as exc:
        write(out/"failure.json",{"started_at":start,"stopped_at":now(),"phase":phase,"error":repr(exc)})
        print(f"stopped_at={now()} phase={phase} error={exc!r}",flush=True)
        raise


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--batch-size",type=int,default=8);a=p.parse_args();run(a.out,a.batch_size)
