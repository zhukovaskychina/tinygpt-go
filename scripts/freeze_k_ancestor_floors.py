"""Build K's fixed same-case G6k and I2k retention floors from their original raw receipts."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
from train_k_paired_structures import check,digest,load

ROOT=Path(__file__).resolve().parents[1]
EV=ROOT/"out/reasoning-expansion/clean-goal-20261201"
I=EV/"expanded-role-I-audit-20261202"
H=ROOT/"out/twohop-whole-scene-h-20261202-v2/engine"
sys.path.insert(0,str(H));import run_h_scene_gate as h


def panel(root,key):
    receipt=load(root/key/"completed.json");d=root/key/receipt["attempt"]
    for f,want in receipt["outputs"].items():check(digest(d/f)==want,"changed ancestor raw "+key+"/"+f)
    return d


def raw(path):
    with path.open("rb") as fp:return [json.loads(r) for r in fp]


def names(folder,split,n):
    filename=folder/(split+".raw.jsonl");summary=load(folder/(split+".summary.json"));check(digest(filename)==summary["raw_sha256"],"name receipt differs")
    groups=defaultdict(lambda:defaultdict(list))
    for r in raw(filename):
        ok=r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline")
        check(ok==r["correct"],"strict ancestral role marker differs")
        facet={"copy_left":"copy","copy_right":"copy","left":"position","right":"position","larger":"role","smaller":"role"}[r["slot"]]
        groups[r["group"]][facet].append(ok)
    check(len(groups)==n and all(all(len(c[k])==8 for k in ("copy","position","role")) for c in groups.values()),"ancestral names incomplete")
    result={}
    for f in ("copy","position","role"):
        key=f+"-all8";v={"n":n,"correct":sum(all(c[f]) for c in groups.values())}
        check(all(summary["whole_entity_pairs"][key][k]==a for k,a in v.items()),"old scores differ")
        result[key]=v
    return result


def freeze(out):
    anchors={}
    for step,tag in ((0,"G6k"),(2000,"I2k")):
        gate=I/f"step-{step}/evaluations/step-{step}";r=load(gate/"report.json")
        ident=load(gate/"identity.json");check(r["step"]==step and h.timestamp(r["finished_at"]) and all(r[k]==v for k,v in ident.items()),"wrong ancestral gate")
        m=panel(gate,"matrix");matrix=h.matrix_raw(m,EV/"matrix/cases.jsonl");check(matrix==r["matrix"],"wrong baseline six")
        role=panel(gate,"role");fixed={};sources={"matrix":digest(m/"raw.jsonl")}
        for cohort,groups in (("original",{"dev-known":120,"dev-novel":120}),("expansion",{"train":128,"dev-known":256})):
            d=role/cohort;check(load(d/"inputs.json")["model_sha256"]==r["checkpoint_sha256"],"old name scorer on another weight")
            for split,count in groups.items():
                for key,v in names(d,split,count).items():
                    name=cohort+"/"+split+"/"+key;check(all(r["role"][name][a]==b for a,b in v.items()),"role summary mismatch");fixed[name]=v
                sources[cohort+"/"+split]=digest(d/(split+".raw.jsonl"))
        old=panel(gate,"matched-name")
        for key,v in h.matched_name_groups(old/"raw.jsonl").items():
            check(r["retention"][key]==v,"wrong prior matched names");fixed[key]=v
        anchors[tag]={"checkpoint_sha256":r["checkpoint_sha256"],"matrix":matrix,"name_groups":fixed,"gate_sha256":digest(gate/"report.json"),"raw":sources|{"matched":digest(old/"raw.jsonl")}}
    check(anchors["G6k"]["checkpoint_sha256"]=="f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72","wrong G6k")
    with out.open("x",encoding="utf8",newline="\n") as fp:json.dump(anchors,fp,ensure_ascii=False,indent=2);fp.write("\n")


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);freeze(p.parse_args().out)
