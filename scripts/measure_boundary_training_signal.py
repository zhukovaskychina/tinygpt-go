"""Preselect a stratified train-only sample across one entire 1,920-draw cycle, then score S without updates."""
from collections import Counter,defaultdict
import hashlib
import json
import math
from pathlib import Path
import random
from statistics import fmean,median
import sys

import visit_name_boundary_loss as b


ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"out/per-visit-name-ending-engine-20261202-v1/train-signal"
SOURCE=ROOT/"data/reasoning-diagnostics/name-end-boundary-v1/train.jsonl"
S=ROOT/"out/reasoning-expansion/clean-goal-20261201/weights/mixed-2026-12-02-025654-anchored-role-repair-1024.json"
HASH="8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b"


def pick(course):
    sample=[]
    for band in range(8):
        by=defaultdict(list)
        for step in range(240*band+1,240*(band+1)+1):
            row=course.rows(step)[0]
            name=row["answer"]
            task="copy" if row["slot"].startswith("copy") else ("role" if row["slot"] in ("larger","smaller") else "position")
            side="left" if row["question"].startswith(name+"比") else "right"
            k=(len(name),task,side,row["comparator"])
            by[k].append(step)
        assert len(by)==24 and {len(v) for v in by.values()}=={10}
        for k,choices in sorted(by.items()):
            rng=random.Random(f"boundary-training-signal/20261202/{band}/{k}")
            sample.append((rng.choice(choices),*k))
    return sorted(sample)


def run():
    OUT.mkdir()
    course=b.Course(SOURCE)
    sample=pick(course)
    registration=dict(seed="boundary-training-signal/20261202",criterion="one actual draw per stratum per successive 240-block band",
                      training_sha256=b.TRAIN_SHA,model_sha256=HASH,sample=sample)
    lock=OUT/"selection.json"
    lock.write_bytes((json.dumps(registration,ensure_ascii=False,indent=2)+"\n").encode())
    assert b.sha(S)==HASH and len(sample)==192 and len({v[0] for v in sample})==192
    sys.path.insert(0,str(ROOT/"tools"))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    torch.set_num_threads(3)
    cfg,vocab,flat=tg.read_checkpoint(S)
    model=tg.GPT(cfg).requires_grad_(False).eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab)
    persona=ROOT/"out/per-visit-mixed-name-errors-20261202-v1/boundary-pack/persona.json"
    prefix=tt.PREFIX.format(**json.loads(persona.read_bytes()))
    jobs=[]
    for step,width,task,side,cmp in sample:
        for row in course.rows(step):
            input_ids,target=b.encode_decision(row,enc,prefix,tt.encode_row,cfg["context"],tg.EOS)
            jobs.append((input_ids,target,dict(step=step,source_index=row["source_idx"],id=row["id"],width=width,task=task,side=side,
                         comparator=cmp,role=row["decision_role"],world=row["boundary_variant"],name=row["answer"],family=row["boundary_family"])))
    scores=[]
    period=enc.encode("。")[0]
    with torch.inference_mode():
        for start in range(0,len(jobs),24):
            chunk=jobs[start:start+24]
            lens=[len(ids) for ids,_,_ in chunk]
            batch=torch.tensor([list(ids)+[tg.EOS]*(max(lens)-len(ids)) for ids,_,_ in chunk])
            logp=model(batch)[torch.arange(len(chunk)),torch.tensor(lens)-1].float().log_softmax(-1)
            for probs,(_,gold,row) in zip(logp,chunk):
                pred=int(probs.argmax())
                scores.append(dict(row,gold=gold,top1=pred,predicted_period=pred==period,expected_period=gold==period,
                                   correct=pred==gold,ce=-float(probs[gold]),gold_probability=math.exp(float(probs[gold]))))
    nodes=defaultdict(list)
    for s in scores:
        who,goal=s["role"].split("-");w=str(s["width"])
        for k in ("all","goal/"+goal,"who/"+who,"role/"+s["role"],"width/"+w,
                  "width/"+w+"/"+s["role"],"width/"+w+"/"+s["role"]+"/"+s["task"]):
            nodes[k].append(s)
    def summarize(rows):
        ce=sorted(v["ce"] for v in rows)
        return dict(n=len(rows),top1=sum(v["correct"] for v in rows),mean_ce=fmean(ce),median_ce=median(ce),
                    p90_ce=ce[math.ceil(.9*len(ce))-1],mean_gold_probability=fmean(v["gold_probability"] for v in rows),
                    ce_over_ln2=sum(v>math.log(2) for v in ce),wrong_period=sum(v["predicted_period"] and not v["expected_period"] for v in rows),
                    wrong_nonperiod=sum(not v["predicted_period"] and v["expected_period"] for v in rows),
                    wrong_char_for_char=sum(not v["correct"] and not v["predicted_period"] and not v["expected_period"] for v in rows))
    raw=OUT/"raw.jsonl"
    raw.write_bytes(b"".join((json.dumps(v,ensure_ascii=False)+"\n").encode() for v in scores))
    report=dict(deployment=False,updates=0,rows=len(scores),distinct_families=len({s["family"] for s in scores}),
                distinct_rows=len({s["source_index"] for s in scores}),selection_sha256=b.sha(lock),raw_sha256=b.sha(raw),
                script_sha256=b.sha(Path(__file__)),cases=registration["training_sha256"],model=HASH,torch=str(torch.__version__),
                stratum={k:summarize(v) for k,v in sorted(nodes.items())})
    path=OUT/"report.json";path.write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+"\n").encode())
    print(b.sha(path),report["stratum"]["all"],flush=True)


if __name__=="__main__":
    run()
