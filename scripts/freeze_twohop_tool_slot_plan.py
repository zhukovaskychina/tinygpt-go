"""Freeze the training-only 6-slot plan, matched control indices and tool-cell coverage."""
import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tarfile

import twohop_tool_slot_plan as plan


ROOT=Path(__file__).resolve().parents[1]
UPSTREAM=ROOT/"out/twohop-whole-scene-h-20261202-v2/engine/g-role-v2"
DATA=ROOT/"data/multihop-six-replay/tool-supplement-v1"
SEED=42


def write(path,obj):
    with path.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(obj,f,ensure_ascii=False,indent=2)
        f.write("\n")


def require(ok,message):
    if not ok:raise ValueError(message)


def freeze(out):
    require(not out.exists(),"output already exists")
    sys.path.insert(0,str(UPSTREAM))
    import g_role_trainer as trainer
    require(plan.sha(Path(trainer.__file__))=="4fd2eb673edb17602f6c01aee5965481638a04f69eb2319cb9f21ad222a98ede","changed immutable sampler")
    path=DATA/"supplement.jsonl"
    original=trainer.SupplementSampler(path,SEED)
    variant=plan.ToolSampler(path,SEED)
    original_proof=json.loads((DATA/"audit.json").read_bytes())
    require(original_proof["supplement_sha256"]==plan.SUPPLEMENT_SHA and original_proof["overlap_with_old_or_eval"]==0 and
            original_proof["reservation"]["matched_reserved_names"]==0,"unverified original training trajectories")
    out.mkdir(parents=True)
    out.joinpath("twohop_tool_slot_plan.py").write_bytes(Path(plan.__file__).read_bytes())
    cells=defaultdict(list)
    for i,r in enumerate(variant.plan.rows):
        tag=plan.bucket(r)
        if tag:cells["/".join(tag)].append(i)
    eligible=out/"eligible-train-indices.json"
    write(eligible,{"source_sha256":plan.SUPPLEMENT_SHA,"zero_based":True,"rows_by_target_stratum":dict(cells),
        "donors":[i for i,r in enumerate(variant.plan.rows) if r["task"] in plan.DONORS]})
    counts=[Counter(),Counter()];distinct=[set(),set()];hashes=[hashlib.sha256(),hashlib.sha256()];prefix={}
    with (out/"paired-512-updates.jsonl").open("x",encoding="utf-8",newline="\n") as sample:
        for step in range(1,2049):
            draws=[original.draw(),variant.draw()]
            require(draws[0]==variant.last_control and all(len(a)==6 for a in draws),"baseline RNG diverged")
            ids=[]
            for j,draw in enumerate(draws):
                inds=[i for _,i in draw]
                require(len(set(inds))==6,"duplicate within supplementary update")
                ids.append(inds);distinct[j].update(inds);hashes[j].update(struct.pack("<6I",*inds))
                for label,i in draw:
                    r=variant.plan.rows[i]
                    require(label==(r["tool_family"],r["tool_cell"]),"reported family is not the true source row label")
                    counts[j][r["task"]]+=1
            for a,b in zip(*ids):
                if a!=b:
                    require(variant.plan.rows[a]["task"] in plan.DONORS and plan.bucket(variant.plan.rows[b]) is not None,"invalid reassignment")
            if step<=512:sample.write(json.dumps({"step":step,"control":ids[0],"repair":ids[1]},separators=(",",":"))+"\n")
            if step in (64,256,512,2000,2048):
                prefix[str(step)]={"control":dict(counts[0]),"repair":dict(counts[1]),"source_index_sha256":[h.hexdigest() for h in hashes],
                                  "distinct_indices":[len(i) for i in distinct],"additional_target_by_stratum":dict(variant.plan.counts),
                                  "reassigned_slots":variant.plan.replaced}
    lock={"schema":"twohop-tool-six-repair-v1","deployment":False,"seed":SEED,"source_sha256":plan.SUPPLEMENT_SHA,
          "source_rows":len(variant.plan.rows),"original_train_selection_proof_sha256":plan.sha(DATA/"audit.json"),
          "g_role_trainer_sha256":plan.sha(Path(trainer.__file__)),"eligible_sha256":plan.sha(eligible),
          "sampler_sha256":plan.sha(out/"twohop_tool_slot_plan.py"),"paired_512_sha256":plan.sha(out/"paired-512-updates.jsonl"),
          "budget":{"ordinary_six_capability":48,"supplementary_tool":6,"new_task":66,"total":120},
          "target_stratum_eligible_rows":{k:len(v) for k,v in cells.items()},"exposure_prefixes":prefix,
          "controlled_comparison":"same source, seed and global samples; only eligible native simple add/multiply/time supplementary positions change",
          "eligible_input":"pre-existing training-only supplement; all row numbers refer to its zero-based line index"}
    write(out/"tool-repair.json",lock)
    members=["twohop_tool_slot_plan.py","tool-repair.json","eligible-train-indices.json","paired-512-updates.jsonl"]
    archive=out/"tool-six-repair-v1.tar.xz"
    with tarfile.open(archive,"x:xz",format=tarfile.USTAR_FORMAT,preset=6) as tar:
        for name in members:
            data=(out/name).read_bytes();item=tarfile.TarInfo(name);item.size=len(data);tar.addfile(item,io.BytesIO(data))
    with tarfile.open(archive,"r:xz") as tar:
        require(set(tar.getnames())==set(members) and all(hashlib.sha256(tar.extractfile(k).read()).hexdigest()==plan.sha(out/k)
                for k in members),"archive read-back failure")
    delivery={"bytes":archive.stat().st_size,"archive_sha256":plan.sha(archive),"lock_sha256":plan.sha(out/"tool-repair.json")}
    write(out/"delivery.json",delivery);print(json.dumps(delivery))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args();freeze(a.out)
