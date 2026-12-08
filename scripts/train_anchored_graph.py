"""Continue S with its original draws and three fixed teachers, plus two complete K scenes per update."""
from collections import Counter, defaultdict
from contextlib import nullcontext
import hashlib
import json
import math
from pathlib import Path
import random
import signal
import struct
import sys
import time

import train_anchored_role_repair as s
import train_k_paired_structures as k

QUOTAS={**s.QUOTAS,**s.OLD,"graph":24}
TEACHER_ID={None:0,"parent":1,"chat":2,"tools":3}
CAP_QUOTAS={"math":8,"reasoning":8,"chat":14,"essay":8,"tools":8,"cot":8}
S_TOTAL=120
BATCH=144
GRAPH_ROWS=24
FIRST_WEIGHT=.25


def native_anchored_loss(model,teacher,samples,device,eos,original_strength=1.):
    """CE / 144 and S's teacher-correct T² KL / 120, using one ordinary student forward."""
    from anchored_role_loss import batch_loss
    loss,kept,supervised=batch_loss(model,teacher,samples,device,eos,original_strength*BATCH/S_TOTAL)
    return loss/BATCH,kept,supervised


def graph_loss(torch,g,model,samples,device,eos,targets):
    """Every graph answer token contributes to native CE; decision tokens receive the extra K term."""
    selected=[targets[i][:2] for _,i in samples]
    first=None
    def select(ids):
        nonlocal first
        logits=model(ids)
        col,gold=torch.tensor(selected,device=device,dtype=torch.long).T
        decisions=logits[torch.arange(len(selected),device=device),col].float()
        first=torch.nn.functional.cross_entropy(decisions,gold,reduction="sum")
        return logits
    lm=g.loss_sum(torch,select,samples,device,eos)
    return lm/BATCH+FIRST_WEIGHT*first/GRAPH_ROWS


def draw(step,sources,eligible,chat,tool,rng,extra,stream):
    old,bonus=s.sample(step,sources,sources["replay"],sources["supplement"],eligible,chat,tool,rng,extra)
    scenes=stream.draw()
    graph=[("graph",i,None) for sc in scenes for rep in k.REPS for i in sc["representations"][rep]]
    picks=old+graph
    k.check(len(picks)==BATCH and Counter(n for n,_,_ in picks)==QUOTAS,"wrong anchored graph quota")
    return picks,scenes,bonus


class DrawHashes:
    def __init__(self):
        self.source_ids={n:i for i,n in enumerate(QUOTAS)}
        self.hashes={x:hashlib.sha256() for x in ("all","old","graph","teachers")}

    def consume(self,picks):
        raw=b"".join(struct.pack("<BI",self.source_ids[name],idx) for name,idx,_ in picks)
        teacher_ids=bytes(TEACHER_ID[label] for _,_,label in picks)
        projections={"all":raw,"old":raw[:5*S_TOTAL],
                     "graph":b"".join(struct.pack("<BI",0,idx) for _,idx,_ in picks[S_TOTAL:]),
                     "teachers":teacher_ids}
        for key,value in projections.items():self.hashes[key].update(value)
        return raw,teacher_ids

    def values(self):
        return {key:v.hexdigest() for key,v in self.hashes.items()}


def fit(a,reg,eligible,callback,h,proof):
    import torch
    sys.path.insert(0,str(a.a/"tools"))
    import torch_gpt as tg
    import torch_train as tt
    import g_role_trainer as g
    import train_h_scene as original
    sys.path.insert(0,str(a.engine));sys.path.insert(0,str(a.tool_plan))
    from chat_arithmetic_replay_plan import ChatReplayPlan
    from twohop_tool_slot_plan import ToolSampler
    root=a.out/"train";root.mkdir(exist_ok=False)
    meta={"deployment":False,"started_at":h.now(),"init_sha256":a.parent_sha,"batch":BATCH,"settings":reg["settings"],
          "input_lock_sha256":k.digest(a.out/"inputs.json"),"source_order":list(QUOTAS),"source_rows_sha256":reg["source_sha256"],
          "optimizer":"fresh Adam","teachers":reg["teachers"],"teacher_sha256":reg["teacher_sha256"],"teacher_temperature":2.,
          "teacher_strength":s.STRENGTH,"teacher_denominator":S_TOTAL,"native_ce_denominator":BATCH,"graph_first_denominator":GRAPH_ROWS,
          "graph_first_weight":FIRST_WEIGHT,"replay_fraction":78/BATCH,"excluded_replay_capabilities":[]}
    counts=Counter();caps=Counter();labels=Counter();visits=Counter();kept=Counter();teacher_tokens=Counter()
    trace=DrawHashes();done=0;last=None;interrupts=[]
    handlers={sig:signal.signal(sig,lambda num,frame:interrupts.append(num)) for sig in (signal.SIGINT,signal.SIGTERM)}
    print(f"started_at={meta['started_at']} steps={a.steps} batch={BATCH} deployment=false",flush=True)
    try:
        for name,path in reg["sources"].items():k.check(k.digest(Path(path))==reg["source_sha256"][name],"changed source "+name)
        k.check(k.digest(a.parent)==a.parent_sha,"changed student parent")
        torch.manual_seed(a.seed)
        if a.device=="cpu":torch.set_num_threads(a.cpu_threads)
        cfg,vocab,flat=tg.read_checkpoint(a.parent)
        model=tg.GPT(cfg).to(a.device);model.load_flat(flat);del flat
        model.train();teachers={}
        for key,path in reg["teachers"].items():
            k.check(k.digest(Path(path))==reg["teacher_sha256"][key],"changed teacher "+key)
            tc,tv,tw=tg.read_checkpoint(path);k.check(tc==cfg and tv==vocab,"teacher architecture or IDs differ")
            t=tg.GPT(tc).to(a.device);t.load_flat(tw);del tw
            teachers[key]=t.requires_grad_(False).eval()
        enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**k.load(a.persona));sources={}
        for name in QUOTAS:
            sources[name]=g.Corpus(Path(reg["sources"][name]),enc,prefix,tt.encode_row,cfg["context"],replay=name=="replay")
            print(f"encoded={name} rows={len(sources[name])}",flush=True)
        old=sources["replay"];by_cap={i:c for c,seq in old.by_cap.items() for i in seq}
        chat=ChatReplayPlan(a.engine,Path(reg["sources"]["replay"]),a.seed,old.by_cap["chat"])
        tool=ToolSampler(Path(reg["sources"]["supplement"]),a.seed)
        graph=k.load_graph(a.graph);stream=k.Stream(graph,a.seed)
        target=original.positions(sources["graph"],[{"rows":sc["representations"][rep]} for kind in k.KINDS for sc in graph[kind] for rep in k.REPS],enc,tg.EOS)
        eligible_count={**{n:len(v) for n,v in sources.items()},"binding":sum(map(len,eligible))}
        rng=random.Random(a.seed);extra=random.Random(f"repaired-tools-v1/extra-chat/{a.seed}")
        opt=torch.optim.Adam(model.parameters(),lr=a.lr,betas=(.9,.999),eps=1e-8)
        meta.update(source_rows={n:len(v) for n,v in sources.items()},eligible_rows=eligible_count,checkpoint_config=cfg,
                    torch_version=str(torch.__version__),device=a.device,amp_bfloat16=a.device=="cuda")
        h.save(root/"inputs.json",meta);since=time.monotonic()
        def snapshot(filename):
            ck=root/filename;tmp=ck.with_suffix(".partial")
            k.check(not ck.exists() and not tmp.exists(),"checkpoint already exists")
            tg.write_checkpoint(str(tmp),cfg,vocab,model.flat());tmp.rename(ck)
            side={**meta,"steps_done":done,"final_loss":last,"selected_at":h.now(),"status":"snapshot","checkpoint_sha256":k.digest(ck),
                  "source_rows_consumed":dict(counts),"old_cap_consumed":dict(caps),"first_token_counts":dict(labels),"scene_visits":dict(visits),
                  "effective_source_epochs":{n:v/eligible_count[n] for n,v in counts.items()},"teacher_total_tokens":dict(teacher_tokens),
                  "teacher_correct_tokens":dict(kept),"draw_hashes":trace.values(),"tool_statistics":tool.statistics()}
            h.save(Path(str(ck)+".meta.json"),side)
            return ck,side
        with (root/"ordered-draws.bin").open("xb") as bf,(root/"teachers.bin").open("xb") as tf,(root/"scene-draws.jsonl").open("x",encoding="utf8") as sf:
            for step in range(1,a.steps+1):
                if interrupts:raise KeyboardInterrupt(f"signal {interrupts[0]}")
                picks,scenes,bonus=draw(step,sources,eligible,chat,tool,rng,extra,stream)
                by_teacher=defaultdict(list)
                for name,idx,key in picks[:S_TOTAL]:by_teacher[key].append((sources[name],idx))
                opt.zero_grad(set_to_none=True);total=0.
                for key,samples in by_teacher.items():
                    for mb in g.microbatches(samples,9000,10000000):
                        with torch.autocast("cuda",dtype=torch.bfloat16,enabled=a.device=="cuda"):
                            loss,correct,n=native_anchored_loss(model,teachers.get(key),mb,a.device,tg.EOS,s.STRENGTH.get(key,0.))
                        loss.backward();total+=loss.detach()
                        if key is not None:
                            kept[key]+=int(correct);teacher_tokens[key]+=n
                graph_samples=[(sources["graph"],i) for _,i,_ in picks[S_TOTAL:]]
                for mb in g.microbatches(graph_samples,9000,10000000):
                    with torch.autocast("cuda",dtype=torch.bfloat16,enabled=a.device=="cuda"):
                        loss=graph_loss(torch,g,model,mb,a.device,tg.EOS,target)
                    loss.backward();total+=loss.detach()
                last=total.item()
                if not math.isfinite(last):raise FloatingPointError("nonfinite anchored graph loss")
                opt.step();done=step
                raw,teacher_ids=trace.consume(picks);bf.write(raw);tf.write(teacher_ids)
                scene_ids=[sc["scene"] for sc in scenes];visits.update(scene_ids)
                sf.write(json.dumps({"step":step,"scenes":scene_ids},separators=(",",":"))+"\n")
                counts.update(n for n,_,_ in picks);caps.update(by_cap[i] for n,i,_ in picks if n=="replay")
                labels.update(target[i][2] for _,i,_ in picks[S_TOTAL:]);tool.tally.update(key for key,_ in bonus)
                expected=proof.get(str(step))
                if expected:
                    k.check(all(expected[q]==v for q,v in trace.values().items()),"pre-registered draw prefix differs")
                    k.check(expected["teacher_total_tokens"]==dict(teacher_tokens),"pre-registered teacher token denominators differ")
                if step==1 or step%a.log_every==0 or step==a.steps:
                    print(f"step={done} loss={last:.6f} elapsed={time.monotonic()-since:.1f}s graph_scenes={len(visits)}",flush=True)
                if step%a.save_every and step not in a.gates and step!=a.steps:continue
                for f in (bf,tf,sf):f.flush()
                ck,side=snapshot("candidate.json" if step==a.steps else f"candidate.step{step}.json")
                failures=callback(step,ck,side) if step in a.gates else []
                if failures or step==a.steps:
                    key="stopped_at" if failures else "finished_at";side[key]=h.now()
                    side.update(status="gate-stopped" if failures else "finished",gate_failures=failures)
                    h.save(Path(str(ck)+".meta.json"),side);h.save(root/"run.json",side)
                    print(f"{key}={side[key]} step={done} failures={failures}",flush=True)
                    return side
    except BaseException as exc:
        failure={**meta,"status":"stopped" if isinstance(exc,KeyboardInterrupt) else "failed","steps_done":done,"final_loss":last,
                 "stopped_at":h.now(),"error":repr(exc),"draw_hashes":trace.values()}
        h.save(root/"run.json",failure)
        print(f"stopped_at={failure['stopped_at']} steps={done} error={exc!r}",flush=True)
        raise
    finally:
        for sig,handler in handlers.items():signal.signal(sig,handler)
