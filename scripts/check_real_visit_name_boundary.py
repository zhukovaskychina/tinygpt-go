"""Exercise the signed S + three teachers on a real 144-row step and a restored second step."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import check_real_visit_premise_step as original
import visit_name_boundary_loss as b

ROOT=original.ROOT
OUT=original.OUT
DATA=ROOT/"data/reasoning-diagnostics"


def tensor_hash(tensors):
    digest=hashlib.sha256()
    for t in tensors:
        digest.update(t.detach().contiguous().numpy().tobytes())
    return digest.hexdigest()


def state_hash(model,opt):
    return dict(student=tensor_hash(model.parameters()),
                adam=tensor_hash([v for p in model.parameters() for v in
                                  (opt.state[p]["step"],opt.state[p]["exp_avg"],opt.state[p]["exp_avg_sq"])]))


def second(torch, models, optimizer, course, cfg, vocab, tmp, applied):
    import g_role_trainer as g
    import train_h_scene as h
    import torch_gpt as tg
    import torch_train as tt
    study=original.study
    olddraws=original.prior.HISTORY/"terminal/train/ordered-draws.bin"
    old=list(study.QUOTAS)[:10]
    picks=[(old[n],i) for n,i in struct.iter_unpack("<BI",olddraws.read_bytes()[600:1200])]
    picks += [("triad",i) for i in range(24,48)]
    files={**original.prior.inputs(),"triad":DATA/"small-query-triad-visit-rename-v1/train.jsonl"}
    wanted=defaultdict(set)
    for n,i in picks:
        wanted[n].add(i)
    rows={}
    for n,indices in wanted.items():
        with files[n].open("rb") as f:
            for i,line in enumerate(f):
                if i in indices:
                    rows[n,i]=json.loads(line)
                    if len(indices)==1 or all((n,v) in rows for v in indices):
                        break
    assert len(rows)==len(set(picks))
    path=tmp/"second144.jsonl"
    path.write_bytes(b"".join(json.dumps(rows[p],ensure_ascii=False).encode()+b"\n" for p in picks))
    prefix=tt.PREFIX.format(**json.loads((OUT/"small-query-triad-scorer-20261202-v1/persona.json").read_bytes()))
    enc=tg.Encoder(vocab)
    c=g.Corpus(path,enc,prefix,tt.encode_row,cfg["context"])
    target=h.positions(c,[{"rows":list(range(k,k+6))} for k in (120,126,132,138)],enc,tg.EOS)
    grouped=defaultdict(list)
    for k,(n,i) in enumerate(picks[:120]):
        label=rows[n,i].get("capability")
        teacher="tools" if n=="supplement" else (label if label in ("chat","tools") else None) if n=="replay" else "parent"
        grouped[teacher].append((c,k))
    def encode(q):
        return b.encode_decision(q,enc,prefix,tt.encode_row,cfg["context"],tg.EOS)
    def update(student,opt,applied):
        opt.zero_grad(set_to_none=True)
        native=0.
        for key,samples in grouped.items():
            for mb in g.microbatches(samples,1400,800000):
                loss,_,_=study.native_anchored_loss(student,models.get(key),mb,"cpu",tg.EOS,study.s.STRENGTH.get(key,0.))
                loss.backward()
                native+=float(loss.detach())
        for mb in g.microbatches([(c,i) for i in range(120,144)],1400,800000):
            loss=study.graph_loss(torch,g,student,mb,"cpu",tg.EOS,target)
            loss.backward()
            native+=float(loss.detach())
        aux,ids=b.side_loss(torch,student,course,2,range(24,48),encode,"cpu")
        (.25*aux).backward()
        grad=tensor_hash(p.grad for p in student.parameters())
        opt.step()
        applied.commit(2,ids)
        return dict(native=native,unweighted_boundary=float(aux.detach()),indices=ids,grad_sha256=grad,
                    applied=applied.snapshot(),**state_hash(student,opt))
    student=models["student"]
    checkpoint=tmp/"first-state.pt"
    torch.save(dict(model=student.state_dict(),adam=optimizer.state_dict(),applied=applied.snapshot(),
                    rng=torch.get_rng_state()),checkpoint)
    direct=update(student,optimizer,applied)
    restored=tg.GPT(cfg)
    resumed_optimizer=torch.optim.Adam(restored.parameters(),lr=1e-5)
    state=torch.load(checkpoint,map_location="cpu",weights_only=True)
    restored.load_state_dict(state.pop("model"))
    resumed_optimizer.load_state_dict(state.pop("adam"))
    torch.set_rng_state(state["rng"])
    branch=b.Applied(course,.25)
    branch.restore(1,state["applied"])
    again=update(restored,resumed_optimizer,branch)
    assert direct==again
    return dict(after_second=direct,restored_identical=True,original_144_sha256=b.sha(path),restart_file_sha256=b.sha(checkpoint))


def run(dest,weight):
    import torch
    sys.path.insert(0,str(ROOT/"tools"))
    import torch_gpt as tg
    course=b.Course(DATA/"name-end-boundary-v1/train.jsonl")
    captured={}
    models={}
    old_init=tg.GPT.__init__
    old_step=torch.optim.Adam.step
    old_read=tg.read_checkpoint
    def capture_vocabulary(path):
        config,vocab,weights=old_read(path)
        captured["vocab"]=vocab
        return config,vocab,weights
    def capture_model(instance,cfg):
        old_init(instance,cfg)
        models[list(original.WEIGHTS)[len(models)]]=instance
        captured["cfg"]=cfg
    def capture_opt(opt,*args,**kwargs):
        result=old_step(opt,*args,**kwargs)
        captured["opt"]=opt
        return result
    examples=[]
    def supervised(torch,student,study,step,picks,encode,device):
        rows=study.rows(step)
        inputs=[encode(r) for r in rows]
        values=b.chosen_losses(torch,student,inputs,device)
        for r,(prefix,gold),ce in zip(rows,inputs,values.detach()):
            examples.append(dict(id=r["id"],row=r["source_idx"],answer=r["answer"],role=r["decision_role"],
                                 predictor=len(prefix)-1,gold=gold,ce=float(ce)))
        assert list(picks)==list(range(24))
        # Run the actual worker's built-in loss as well, checking its outputs against the four positional losses.
        aux,ids=b.side_loss(torch,student,study,step,picks,
                             lambda r:inputs[[v["id"] for v in rows].index(r["id"])],device)
        assert torch.equal(values.mean(),aux)
        return aux,ids
    import visit_premise_loss as previous
    ref=OUT/"per-visit-renamed-triad-engine-20261202-v1/real-renamed-step.json"
    with TemporaryDirectory() as temp:
        tmp=Path(temp)
        with ExitStack() as stack:
            for obj,field,value in ((previous,"Course",lambda folder,file:course),(previous,"encode_decision",b.encode_decision),
                                    (previous,"side_loss",supervised),(tg.GPT,"__init__",capture_model),
                                    (torch.optim.Adam,"step",capture_opt),(tg,"read_checkpoint",capture_vocabulary)):
                stack.enter_context(patch.object(obj,field,value))
            original.run(tmp/"first.json",DATA/"small-query-triad-visit-rename-v1",course.path.parent,ref,weight)
        raw=json.loads((tmp/"first.json").read_bytes())
        baseline=json.loads((OUT/"per-visit-premise-first-ce-engine-20261202-v1/gradient-byte-proof-0.json").read_bytes())
        assert raw["native_flat_gradient_sha256"] == baseline["final_flat_gradient_sha256"]
        assert (raw["student_state_sha256_after"]==baseline["student_state_sha256_after"]) == (weight==0)
        output={k:raw[k] for k in ("weights","source_counts","teacher_masks","teacher_correct_tokens","native_144_loss",
                "native_flat_gradient_sha256","final_flat_gradient_sha256","student_state_sha256_before","student_state_sha256_after",
                "all_teacher_states_unchanged","full_first_update_source_rows","projections","started_at","finished_at")}
        output.update(weight=weight,boundary_mean_ce=raw["unweighted_side_first_ce"],total=raw["total_with_premises"],readouts=examples)
        if weight:
            draws=b.Applied(course,weight)
            draws.commit(1,[r["row"] for r in examples])
            output["restore"]=second(torch,models,captured["opt"],course,captured["cfg"],captured["vocab"],tmp,draws)
        output["finished_at"]=original.datetime.now().astimezone().isoformat(timespec="seconds")
        output.update(deployment=False,ephemeral_cpu_only=True,training_sha256=b.TRAIN_SHA)
    with dest.open("x",encoding="utf8") as f:
        json.dump(output,f,ensure_ascii=False,indent=2)
    print("checked",dest,b.sha(dest),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weight",type=float,choices=(0.,.25),required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    args.out.parent.mkdir(exist_ok=True,parents=True)
    run(args.out,args.weight)
