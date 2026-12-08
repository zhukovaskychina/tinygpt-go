"""One ephemeral CPU Adam update on the real S1024 + original three teachers and canonical first 144 training rows."""
import argparse
from array import array
from collections import Counter,defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import time

import audit_anchored_plus_graph_sampler as prior
import small_graph_course as course
import train_anchored_graph as study

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"out"
W=OUT/"reasoning-expansion/clean-goal-20261201/weights"
WEIGHTS={"student":W/"mixed-2026-12-02-025654-anchored-role-repair-1024.json",
         "parent":W/"mixed-2026-12-02-021752-expanded-name-role-2k.json",
         "chat":W/"mixed-2026-12-02-002857-binding-replay-foundation-10k.json",
         "tools":OUT/"elementary-20m/run1-full.json"}


def run(dest, visit_root, premise_root, reference, weight):
    import visit_premise_loss as premise
    renamed=1
    import torch
    sys.path[:0]=[str(ROOT/"tools"),str(prior.G),str(OUT/"twohop-whole-scene-h-20261202-v2/engine")]
    import torch_gpt as tg
    import torch_train as tt
    import g_role_trainer as g
    import train_h_scene as h
    sha=study.k.digest;torch.set_num_threads(4)
    started=datetime.now().astimezone().isoformat(timespec="seconds");timer=time.monotonic()
    reg=json.loads((OUT/"anchored-S-plus-K-144-engine-20261202-v2/real-S1024-preflight.json").read_bytes())["registration"]
    hashes={n:sha(p) for n,p in WEIGHTS.items()}
    assert hashes=={"student":reg["parent"]["checkpoint_sha256"],**reg["teacher_sha256"]}
    real=prior.HISTORY/"terminal/train/ordered-draws.bin"
    assert sha(real)==reg["parent"]["ordered_draws_sha256"]
    oldids=list(study.QUOTAS)[:10];old=[(oldids[n],i) for n,i in struct.iter_unpack("<BI",real.read_bytes()[:600])]
    small=ROOT/"data/reasoning-diagnostics/small-query-triad-v1";paths={**prior.inputs(),"triad":small/"train.jsonl"}
    triads=course.load_triads(small)
    s=course.Stream(triads,study.k.load_graph(OUT/"twohop-paired-structure-k-v2/extracted"),42,"triad-only")
    key,scenes=s.draw(1);graph_ids=[i for sc in scenes for rep in study.k.REPS for i in sc["representations"][rep]]
    from visit_triad_course import VisitIndex
    index=VisitIndex(visit_root,small)
    logical=old+[(key,i) for i in graph_ids]
    entries,visits=index.translate(1,scenes,[(n,i,None) for n,i in logical],renamed)
    picks=[(n,i) for n,i,t in entries]
    if renamed:paths["triad"]=visit_root/"train.jsonl"
    need=defaultdict(set)
    for n,i in picks:need[n].add(i)
    chosen={}
    for name,ix in need.items():
        with paths[name].open("rb") as f:chosen.update({(name,i):json.loads(line) for i,line in enumerate(f) if i in ix})
    assert len(chosen)==len(set(picks))
    print("verified frozen S and 3 teachers, 144 source rows",flush=True)
    models={};cfg=None;vocab=None
    for name,p in WEIGHTS.items():
        c,v,flat=tg.read_checkpoint(p)
        if cfg is not None:assert (c,v)==(cfg,vocab)
        cfg,vocab=c,v
        model=tg.GPT(c);model.load_flat(flat);del flat
        if name!="student":model.requires_grad_(False).eval()
        else:model.train()
        models[name]=model;print("loaded",name,flush=True)
    student=models["student"]
    def flat_hash(m):
        digest=hashlib.sha256()
        for p in m.parameters():digest.update(p.detach().contiguous().numpy().tobytes())
        return digest.hexdigest()
    before=flat_hash(student);teacher_before={k:flat_hash(v) for k,v in models.items() if k!="student"}
    enc=tg.Encoder(vocab)
    pp=OUT/"small-query-triad-scorer-20261202-v1/persona.json"
    assert sha(pp)==reg["persona_sha256"]
    prefix=tt.PREFIX.format(**json.loads(pp.read_bytes()))
    teacher_labels=[]
    for (source,_),r in zip(picks,[chosen[p] for p in picks]):
        if source=="graph" or source=="triad":t=None
        elif source=="supplement":t="tools"
        elif source=="replay":t=r["capability"] if r["capability"] in ("chat","tools") else None
        else:t="parent"
        teacher_labels.append(t)
    trace=course.DrawHashes();trace.consume([(source,i,t) for (source,i),t in zip(picks,teacher_labels)])
    with TemporaryDirectory() as td:
        root=Path(td);src=root/"actual-first144.jsonl"
        with src.open("x",encoding="utf8") as f:
            for p in picks:f.write(json.dumps(chosen[p],ensure_ascii=False)+"\n")
        corpus=g.Corpus(src,enc,prefix,tt.encode_row,cfg["context"])
        targets=h.positions(corpus,[{"rows":list(range(lo,lo+6))} for lo in (120,126,132,138)],enc,tg.EOS)
        opt=torch.optim.Adam(student.parameters(),lr=.00001,betas=(.9,.999),eps=1e-8)
        opt.zero_grad(set_to_none=True);tokens=Counter();kept=Counter();terms=Counter()
        grouped=defaultdict(list)
        for i,t in enumerate(teacher_labels[:120]):grouped[t].append((corpus,i))
        for t,samples in grouped.items():
            for mb in g.microbatches(samples,1400,800000):
                loss,correct,n=study.native_anchored_loss(student,models.get(t),mb,"cpu",tg.EOS,study.s.STRENGTH.get(t,0.))
                loss.backward();terms[t or "unanchored"]+=float(loss.detach())
                if t:tokens[t]+=n;kept[t]+=int(correct)
            print("backward",t,flush=True)
        for mb in g.microbatches([(corpus,i) for i in range(120,144)],1400,800000):
            loss=study.graph_loss(torch,g,student,mb,"cpu",tg.EOS,targets);loss.backward();terms["triad"]+=float(loss.detach())
        expected=json.loads(reference.read_bytes())
        assert terms==expected["loss_terms"]
        native_grads={n:float(v.grad.detach().norm()) for n,v in student.named_parameters()}
        assert native_grads==expected["parameter_gradient_norms"]
        def gradient_sha():
            digest=hashlib.sha256()
            for p in student.parameters():digest.update(p.grad.detach().contiguous().numpy().tobytes())
            return digest.hexdigest()
        native_gradient_sha=gradient_sha()
        aux_ce=0.;aux_ids=[];golds=[];positions=[]
        if weight:
            c=premise.Course(premise_root,visit_root/"train.jsonl")
            def encode_premise(row):
                x=premise.encode_decision(row,enc,prefix,tt.encode_row,cfg["context"],tg.EOS)
                golds.append(x[1]);positions.append(len(x[0])-1);return x
            loss,aux_ids=premise.side_loss(torch,student,c,1,[i for n,i in picks[120:]],encode_premise,"cpu")
            aux_ce=float(loss.detach());(weight*loss).backward()
            assert len(set(golds))==2 and len(aux_ids)==4 and aux_ce>0
        named_grads={n:float(v.grad.detach().norm()) for n,v in student.named_parameters() if v.grad is not None}
        final_gradient_sha=gradient_sha()
        assert (native_gradient_sha==final_gradient_sha)==(weight==0)
        norm=sum(v*v for v in named_grads.values())**.5
        assert len(named_grads)==len(list(student.parameters())) and 0<norm<float("inf")
        assert all(torch.isfinite(v.grad).all() for v in student.parameters()) and all(v.grad is None for n,m in models.items() if n!="student" for v in m.parameters())
        opt.step();after=flat_hash(student)
        assert before!=after and teacher_before=={k:flat_hash(v) for k,v in models.items() if k!="student"}
    assert all(v>0 for v in tokens.values()) and set(kept)==set(reg["teacher_sha256"])
    result={"deployment":False,"ephemeral_cpu_update_only":True,"saved_student":False,"started_at":started,"finished_at":datetime.now().astimezone().isoformat(timespec="seconds"),
            "elapsed_s":time.monotonic()-timer,"weights":hashes,"teacher_masks":tokens,"teacher_correct_tokens":kept,"source_counts":dict(Counter(n for n,_ in picks)),
            "scenes":[sc["scene"] for sc in scenes],"24_graph_rows":graph_ids,"full_first_update_source_rows":picks,"teacher_ids":teacher_labels,
            "first_tokens":dict(Counter(x[2] for x in targets.values())),"projections":trace.values(),"loss_terms":terms,"total_loss":sum(terms.values()),
            "student_state_sha256_before":before,"student_state_sha256_after":after,"all_teacher_states_unchanged":True,"gradient_norm":norm,"parameter_gradient_norms":named_grads,
            "cpu_threads":4,"cpu_float32":True,"lr":1e-5,"torch":str(torch.__version__)}
    ref=json.loads(reference.read_bytes())
    fields=("weights","teacher_masks","teacher_correct_tokens","source_counts","scenes","teacher_ids","first_tokens","student_state_sha256_before")
    assert all(result[k]==ref[k] for k in fields)
    assert result["full_first_update_source_rows"][:120]==[tuple(v) for v in ref["full_first_update_source_rows"][:120]]
    for key,term in terms.items():
        if key!="triad":assert term==ref["loss_terms"][key]
    assert result["full_first_update_source_rows"]==[tuple(v) for v in ref["full_first_update_source_rows"]]
    assert result["total_loss"]==ref["total_loss"] and result["projections"]==ref["projections"] and result["teacher_ids"]==ref["teacher_ids"]
    assert (after==ref["student_state_sha256_after"])==(weight==0)
    assert (named_grads==ref["parameter_gradient_norms"])==(weight==0)
    result.update(premise_weight=weight,native_144_loss=result["total_loss"],total_with_premises=result["total_loss"]+weight*aux_ce,
                  unweighted_side_first_ce=aux_ce,first_premise_ids=aux_ids,gold_ids=golds,predictor_positions=positions,native_grads_before_aux=native_grads,
                  native_flat_gradient_sha256=native_gradient_sha,final_flat_gradient_sha256=final_gradient_sha,
                  original_renamed_replay_sha256=sha(reference),immutable_teachers=True)
    with dest.open("x",encoding="utf8") as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print("finished_at",result["finished_at"],"gradient_norm",norm,"native_144_loss",result["native_144_loss"],
          "total_with_premises",result["total_with_premises"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--visits",type=Path,default=ROOT/"data/reasoning-diagnostics/small-query-triad-visit-rename-v1")
    p.add_argument("--premises",type=Path,default=ROOT/"data/reasoning-diagnostics/small-query-visit-premises-v1")
    p.add_argument("--premise-weight",type=float,choices=(0.,.25),required=True)
    p.add_argument("--reference",type=Path,default=OUT/"per-visit-renamed-triad-engine-20261202-v1/real-renamed-step.json")
    a=p.parse_args();a.out.parent.mkdir(parents=True,exist_ok=True);run(a.out,a.visits,a.premises,a.reference,a.premise_weight)
