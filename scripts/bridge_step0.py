"""Fingerprint and copy only a completed, protocol-identical baseline from the bridge trainer."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from run_char_identity_continuation import digest,read,require_hash,save


V1_PACKET="5b5d3138a6be1dea1008aa4d05c65b24963b06000e45f163d8ea0629f8b03ae1"
STAGES=("binding","hops1","hops2","partner")
PANELS={"matrix":("summary.json","raw.jsonl"),
        "fit":("summary.json","raw.jsonl","inputs.json"),"dev":("summary.json","raw.jsonl","inputs.json"),
        "char-dev":("summary.json","raw.jsonl","inputs.json"),
        "original-fit":("inputs.json",*(f"{s}.{n}" for s in STAGES for n in ("summary.json","raw.jsonl")))}


def census(root):
    directory=root/"evaluations/step-0"
    reg=read(root/"inputs.json")
    identity=read(directory/"identity.json")
    if identity!={"step":0,"checkpoint_sha256":reg["c"]["sha256"],"input_lock_sha256":digest(root/"inputs.json")}:
        raise ValueError("invalid origin step0 identity")
    report=read(directory/"report.json")
    if any(report[k]!=v for k,v in identity.items()):
        raise ValueError("origin report does not correspond to step0")
    files={"identity.json":digest(directory/"identity.json"),"report.json":digest(directory/"report.json")}
    for name,names in PANELS.items():
        stamp=directory/name/"completed.json"
        value=read(stamp)
        attempt=value["attempt"]
        if (not re.fullmatch(r"attempt-[1-9]\d*",attempt) or
                set(value["outputs"]) not in (set(names),set(names)-{"inputs.json"}) or
                not set(value["outputs"])<=set(names)):
            raise ValueError("invalid completed panel "+name)
        files[f"{name}/completed.json"]=digest(stamp)
        for n in names:
            rel=f"{name}/{attempt}/{n}"
            files[rel]=digest(directory/rel)
            if n in value["outputs"] and value["outputs"][n]!=files[rel]:
                raise ValueError("completed output SHA differs: "+rel)
        if name=="matrix":
            continue
        p=directory/name/attempt
        policy=read(p/"inputs.json")
        model=policy["model_sha256"] if name=="char-dev" else policy["sha256"]["model"]
        if model!=identity["checkpoint_sha256"] or policy["tokens"]!=32 or any(
                policy[k]!=reg["options"][v] for k,v in (("batch_size","eval_batch"),("device","device"))):
            raise ValueError("panel model or decoding protocol mismatch: "+name)
        summaries=STAGES if name=="original-fit" else ("",)
        for stage in summaries:
            prefix=stage+"." if stage else ""
            if read(p/(prefix+"summary.json"))["raw_sha256"]!=files[f"{name}/{attempt}/{prefix}raw.jsonl"]:
                raise ValueError("raw mismatch in summary: "+name)
    value={"identity":identity,"files":files}
    key=hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return reg,files,key


def protocols(source,registry,lock,bridge,torch_version):
    directory=source/"evaluations/step-0"
    tools={k:lock["a"]["tools/"+k+".py"] for k in ("torch_gpt","torch_train")}
    stages=["one","two","distractor","broken"]
    for panel in ("fit","dev","char-dev","original-fit"):
        stamp=read(directory/panel/"completed.json")
        policy=read(directory/panel/stamp["attempt"]/"inputs.json")
        equal={"torch_version" if panel=="original-fit" else "torch":torch_version}
        model=registry["c"]["sha256"]
        persona=lock["persona_sha256"]
        hashes={"model":model,"persona":persona,**tools}
        if panel in ("fit","dev"):
            equal.update(limit_scenes=0,split=panel,opened=True,stages=stages)
            hashes.update(manifest=bridge["files"]["manifest.json"],script=bridge["scorer_files"]["eval_entity_bridge.py"],
                          measure_chunk=bridge["scorer_files"]["eval_binding_multihop.py"],
                          degree_control=bridge["files"][f"degree-control-{panel}.jsonl"])
            hashes.update({s:bridge["files"][f"{panel}-{s}.jsonl"] for s in stages})
            equal["sha256"]=hashes
        elif panel=="char-dev":
            ch=lock["char"]
            equal.update(split="dev",seed=2026120202,scenes_per_stratum=40,stages=["echo","copy","identity","index"],
                         model_sha256=model,persona_sha256=persona,frozen_draw_sha256=ch["frozen-draw.json"],
                         audit_sha256=ch["audit.json"],manifest_sha256=ch["pack/manifest.json"],
                         evaluator_sha256=ch["eval_char_identity_course.py"],greedy_scorer_sha256=ch["eval_binding_multihop.py"],
                         **{k+"_sha256":v for k,v in tools.items()})
        else:
            equal.update(greedy=True,limit_scenes=0,stages=list(STAGES))
            files=lock["a"]
            hashes.update(registry=files["course/fit-cases/selection.json"],script=files["course/fit-tools/eval_mixed_train_fit.py"],
                          measure_chunk=files["course/fit-tools/eval_binding_multihop.py"])
            # The historic scorer's 'partner' key is finally set to the frozen partner-case file;
            # the script SHA is separately checked by the immutable C reference contract.
            hashes.update({s:files["course/fit-cases/"+("partner/train.jsonl" if s=="partner" else f"train-{s}.jsonl")]
                           for s in STAGES})
            equal["sha256"]=hashes
        for key,value in equal.items():
            if policy.get(key)!=value:
                raise ValueError(f"incompatible source inference {panel}/{key}")


def materialize(source,destination,registry,expected):
    original,files,key=census(source)
    if key!=expected:
        raise ValueError("origin baseline fingerprint differs")
    if original["packet_sha256"] not in (registry["packet_sha256"],V1_PACKET):
        raise ValueError("unrecognized origin scoring engine")
    for field in ("c","bridge_lock_sha256","matrix_cases","python_sha256"):
        if field=="c":
            if original[field]["sha256"]!=registry[field]["sha256"]:
                raise ValueError("model identity differs")
        elif original[field]!=registry[field]:
            raise ValueError("baseline protocol mismatch: "+field)
    for field in ("device","eval_batch"):
        if original["options"][field]!=registry["options"][field]:
            raise ValueError("baseline decoding option mismatch: "+field)
    import torch
    protocols(source,registry,read(Path(__file__).with_name("c-references.json")),read(Path(registry["bridge_lock_path"])),str(torch.__version__))
    if destination.exists():
        raise FileExistsError(destination)
    temp=destination.with_name("step-0.importing")
    temp.mkdir(parents=True,exist_ok=False)
    root=source/"evaluations/step-0"
    for rel,h in files.items():
        if rel in ("identity.json","report.json"):
            continue
        target=temp/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(root/rel,target)
        require_hash(target,h)
    save(temp/"origin.json",{"source":str(source),"fingerprint":key,"files":files,
                             "input_lock_sha256":digest(source/"inputs.json"),"packet_sha256":original["packet_sha256"]})
    temp.rename(destination)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    print(census(p.parse_args().source)[2])
