"""CPU-only full-cycle check of a four-row boundary replacement with auditable real examples."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct

from boundary_four_sampler import BoundaryFourSampler, TRAIN_SHA


def require(ok,why):
    if not ok:raise ValueError(why)


def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def interpret(text):
    m=re.fullmatch(r"([^比。]+)比([^比。]+)([大小])。(.*)",text)
    require(m is not None,"malformed single fact")
    a,b,w,q=m.groups()
    endings={"谁较大？":a if w=="大" else b,"谁较小？":b if w=="大" else a,
             "比字左边的名字是谁？":a,"比字右边的名字是谁？":b}
    if q in endings:ans=endings[q]
    else:
        e=re.fullmatch(r"请照抄这个名字：([^。]+)。",q)
        require(e is not None and e[1] in (a,b),"invalid copy")
        ans=e[1]
    return a,b,w,q,ans


def verify(source,out):
    with source.open("rb") as f:rs=list(map(json.loads,f))
    sampler=BoundaryFourSampler(source,42)
    replay=BoundaryFourSampler(source,42)
    total=set();full=Counter();short_cycle=Counter();set80=set();examples=[];running=hashlib.sha256();snapshots={}
    for i in range(1920):
        ids=sampler.draw(i);four=[rs[k] for k in ids]
        require(ids==replay.draw(i) and len(set(ids))==4 and not total.intersection(ids),"repetition or nondeterministic draw")
        total.update(ids);running.update(struct.pack("<4I",*ids))
        first,second,third,fourth=four
        require([r["boundary_variant"] for r in four]==["short","long","short","long"] and
                len({r["boundary_family"] for r in four})==1 and len({r["view"] for r in four})==1 and
                len({r["comparator"] for r in four})==1,"unmatched worlds")
        parsed=[interpret(r["question"]) for r in four]
        require(all((a,b,cmp)==parsed[j%2][:3] for j,(a,b,cmp,_,_) in enumerate(parsed)) and
                [p[-1] for p in parsed]==[r["answer"] for r in four] and
                second["answer"][:-1]==first["answer"] and third["answer"]==fourth["answer"] and first["answer"]!=third["answer"],
                "did not select both a changed answer and its same-fact invariant control")
        width=len(first["answer"]);task="copy" if first["slot"].startswith("copy_") else "role" if first["slot"] in ("larger","smaller") else "position"
        side="left" if parsed[0][0]==first["answer"] else "right"
        key=f"{width}-to-{width+1}/{task}/{side}/{parsed[0][2]}"
        require(width==2+i%2,"wrong alternating boundary")
        short_cycle[key]+=1;full[key]+=1
        require(first["boundary_family"] not in set80,"family repeated within 160 boundary blocks")
        set80.add(first["boundary_family"])
        if (i+1)%160==0:require(len(set80)==160,"unequal family coverage");set80.clear()
        if (i+1)%24==0:require(len(short_cycle)==24 and set(short_cycle.values())=={1},"unequal task/side/comparator");short_cycle.clear()
        if i<24:
            examples.append({"boundary_block":i,"stratum":key,"source_indices":ids,"rows":[
                {k:r[k] for k in ("id","question","answer","boundary_family","boundary_variant","slot")} for r in four]})
        if i+1 in (24,128,512,1024,1920):snapshots[str(i+1)]={"rows":4*(i+1),"unique_rows":len(total),"indices_u32_le_sha256":running.hexdigest()}
    require(len(total)==len(rs)==7680 and len(full)==24 and set(full.values())=={80},"incomplete epoch")
    next_epoch=tuple(sampler.draw(1920+j) for j in range(24))
    require(next_epoch!=tuple(replay.draw(j) for j in range(24)) and
            next_epoch==tuple(replay.draw(j) for j in range(1920,1944)),"cycle reset failed")
    require(sampler.draw(0)==tuple(examples[0]["source_indices"]),"random access failed")
    try:BoundaryFourSampler(source.with_name("dev-novel.jsonl"))
    except ValueError:pass
    else:raise AssertionError("accepted development data for training")
    out.mkdir(parents=True,exist_ok=False)
    for filename,obj in (("draw-examples.json",examples),("verification.json",{"source_sha256":TRAIN_SHA,"sampler_sha256":sha(Path(__file__).with_name("boundary_four_sampler.py")),
                          "verification_sha256":sha(Path(__file__)),"seed":42,"strata_full_cycle":full,"draw_prefix":snapshots,
                          "one_full_pass_boundary_blocks":1920,"rows_per_boundary_block":4,"train_families":160})):
        (out/filename).write_bytes((json.dumps(obj,indent=2,ensure_ascii=False)+"\n").encode())


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("--train",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    p=a.parse_args();verify(p.train,p.out)
