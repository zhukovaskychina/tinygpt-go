"""Native triad-only segmented training with per-visit source mapping and both physical/logical traces."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import random
import signal
import sys
import time
from train_anchored_graph import (k, s, BATCH, S_TOTAL, GRAPH_ROWS, FIRST_WEIGHT, native_anchored_loss, graph_loss)
import run_anchored_graph_replay as replay
import small_graph_course as baseline
import visit_triad_course as naming
import visit_premise_loss as premises
from visit_triad_course import verify_prefix


def fit(a, reg, eligible, h, proof, start, end):
    import torch
    sys.path.insert(0,str(a.a/"tools"))
    import torch_gpt as tg
    import torch_train as tt
    import g_role_trainer as g
    import train_h_scene as original
    sys.path.insert(0,str(a.engine));sys.path.insert(0,str(a.tool_plan))
    from chat_arithmetic_replay_plan import ChatReplayPlan
    from twohop_tool_slot_plan import ToolSampler
    root=a.out/"train";root.mkdir(exist_ok=start > 0)
    meta={"deployment":False,"started_at":h.now(),"init_sha256":a.parent_sha,"batch":BATCH,"settings":reg["settings"],
          "input_lock_sha256":k.digest(a.out/"inputs.json"),"source_order":list(baseline.SOURCE_ORDER),"source_rows_sha256":reg["source_sha256"],
          "optimizer":"fresh Adam","teachers":reg["teachers"],"teacher_sha256":reg["teacher_sha256"],"teacher_temperature":2.,
          "teacher_strength":s.STRENGTH,"teacher_denominator":S_TOTAL,"native_ce_denominator":BATCH,"graph_first_denominator":GRAPH_ROWS,
          "graph_first_weight":FIRST_WEIGHT,"replay_fraction":78/BATCH,"excluded_replay_capabilities":[]}
    preserved_aux=preserved_native=None
    applied=premises.Applied(a.premise_course,a.premise_weight)
    counts=Counter();caps=Counter();labels=Counter();visits=Counter();kept=Counter();teacher_tokens=Counter()
    trace=baseline.DrawHashes();logical_trace=baseline.DrawHashes();done=0;last=None;interrupts=[]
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
        for name in baseline.SOURCE_ORDER:
            sources[name]=g.Corpus(Path(reg["sources"][name]),enc,prefix,tt.encode_row,cfg["context"],replay=name=="replay")
            print(f"encoded={name} rows={len(sources[name])}",flush=True)
        old=sources["replay"];by_cap={i:c for c,seq in old.by_cap.items() for i in seq}
        chat=ChatReplayPlan(a.engine,Path(reg["sources"]["replay"]),a.seed,old.by_cap["chat"])
        tool=ToolSampler(Path(reg["sources"]["supplement"]),a.seed)
        stream,target=naming.setup(a,sources,original,enc,tg.EOS)
        eligible_count={**{n:len(v) for n,v in sources.items()},"binding":sum(map(len,eligible))}
        rng=random.Random(a.seed);extra=random.Random(f"repaired-tools-v1/extra-chat/{a.seed}")
        opt=torch.optim.Adam(model.parameters(),lr=a.lr,betas=(.9,.999),eps=1e-8)
        meta.update(source_rows={n:len(v) for n,v in sources.items()},eligible_rows=eligible_count,checkpoint_config=cfg,
                    torch_version=str(torch.__version__),device=a.device,amp_bfloat16=a.device=="cuda")
        if start:
            state = replay.load_state(torch, root, start, a.device)
            model.load_state_dict(state['model'])
            opt.load_state_dict(state['adam'])
            replay.restore_rng(torch, state, a.device)
            done = start
            previous = k.load(root/f'candidate.step{start}.json.meta.json')
            for counter,key in ((counts,'source_rows_consumed'),(caps,'old_cap_consumed'),(labels,'first_token_counts'),
                                (visits,'scene_visits'),(teacher_tokens,'teacher_total_tokens'),(kept,'teacher_correct_tokens')):
                counter.update(previous[key])
            last = previous['final_loss']
            applied.restore(start,previous['applied_premises'])
            replay.restore_trace(root, start, trace)
            import struct
            with (root/"logical-draws.bin").open("rb") as f,(root/"teachers.bin").open("rb") as t:
                for _ in range(start):
                    raw=f.read(720);mask=t.read(144)
                    for key,data in (("all",raw),("old",raw[:600]),("teachers",mask),
                                     ("graph",b"".join(struct.pack("<BI",0,i) for _,i in struct.iter_unpack("<BI",raw[600:])))):
                        logical_trace.hashes[key].update(data)
                k.check(not f.read(1) and logical_trace.values()==previous["logical_draw_hashes"],"changed logical prefix")
            replay.restore_samplers(state['samplers'], rng, extra, stream, tool)
            replay.require(state['checkpoint_sha256'] == previous['checkpoint_sha256'], 'saved optimizer and model export differ')
            meta['started_at'] = k.load(root/'inputs.json')['started_at']
            del state
        else:
            h.save(root/'inputs.json',meta)
        replay.require(meta['torch_version']==reg["torch_version"],"PyTorch runtime changed")
        since=time.monotonic()
        def snapshot(filename):
            ck=root/filename;tmp=ck.with_suffix(".partial")
            k.check(not ck.exists() and not tmp.exists(),"checkpoint already exists")
            tg.write_checkpoint(str(tmp),cfg,vocab,model.flat());tmp.rename(ck)
            side={**meta,"steps_done":done,"final_loss":last,"selected_at":h.now(),"status":"snapshot","checkpoint_sha256":k.digest(ck),
                  "source_rows_consumed":dict(counts),"old_cap_consumed":dict(caps),"first_token_counts":dict(labels),"scene_visits":dict(visits),
                  "effective_source_epochs":{n:v/eligible_count[n] for n,v in counts.items()},"teacher_total_tokens":dict(teacher_tokens),
                  "teacher_correct_tokens":dict(kept),"draw_hashes":trace.values(),"logical_draw_hashes":logical_trace.values(),"tool_statistics":tool.statistics()}
            side.update(applied_premises=applied.snapshot(),last_native_144_loss=preserved_native,last_unweighted_premise_first_ce=preserved_aux)
            h.save(Path(str(ck)+".meta.json"),side)
            return ck,side
        binary_mode = 'ab' if start else 'xb'
        text_mode = 'a' if start else 'x'
        with (root/'ordered-draws.bin').open(binary_mode) as bf, (root/'teachers.bin').open(binary_mode) as tf, (root/'scene-draws.jsonl').open(text_mode,encoding='utf8') as sf, (root/"logical-draws.bin").open(binary_mode) as lf:
            for step in range(start+1,end+1):
                if interrupts:raise KeyboardInterrupt(f"signal {interrupts[0]}")
                logical,scenes,bonus=baseline.draw(step,sources,eligible,chat,tool,rng,extra,stream)
                picks,visit_records=a.visit_index.translate(step,scenes,logical,a.rename)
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
                graph_samples=[(sources["triad"],i) for _,i,_ in picks[S_TOTAL:]]
                for mb in g.microbatches(graph_samples,9000,10000000):
                    with torch.autocast("cuda",dtype=torch.bfloat16,enabled=a.device=="cuda"):
                        loss=graph_loss(torch,g,model,mb,a.device,tg.EOS,target)
                    loss.backward();total+=loss.detach()
                preserved_native=total.item()
                if a.premise_weight:
                    def encode_premise(row):
                        return premises.encode_decision(row,enc,prefix,tt.encode_row,cfg["context"],tg.EOS)
                    with torch.autocast("cuda",dtype=torch.bfloat16,enabled=a.device=="cuda"):
                        aux,aux_ids=premises.side_loss(torch,model,a.premise_course,step,[i for _,i,_ in picks[S_TOTAL:]],encode_premise,a.device)
                    (aux*a.premise_weight).backward()
                    preserved_aux=float(aux.detach())
                    total+=aux.detach()*a.premise_weight
                    del aux
                last=total.item()
                if not math.isfinite(last):raise FloatingPointError("nonfinite anchored graph loss")
                opt.step();done=step
                if a.premise_weight:applied.commit(step,aux_ids)
                raw,teacher_ids=trace.consume(picks);bf.write(raw);tf.write(teacher_ids)
                logical_raw,logical_teachers=logical_trace.consume(logical)
                k.check(teacher_ids==logical_teachers and logical_raw[:600]==raw[:600],"control batch changed")
                lf.write(logical_raw)
                scene_ids=[sc["scene"] for sc in scenes];visits.update(scene_ids)
                sf.write(json.dumps({"step":step,"source":"triad","scenes":scene_ids,"visits":[v["visit"] for v in visit_records]},separators=(",",":"))+"\n")
                counts.update(n for n,_,_ in picks);caps.update(by_cap[i] for n,i,_ in picks if n=="replay")
                labels.update(target[i][2] for _,i,_ in picks[S_TOTAL:]);tool.tally.update(key for key,_ in bonus)
                expected=proof.get(str(step))
                if expected:
                    k.check(all(expected[q]==v for q,v in logical_trace.values().items()),"pre-registered logical draw prefix differs")
                    k.check(expected["teacher_total_tokens"]==dict(teacher_tokens),"pre-registered teacher token denominators differ")
                if step==1 or step%a.log_every==0 or step==a.steps:
                    print(f"step={done} loss={last:.6f} elapsed={time.monotonic()-since:.1f}s graph_scenes={len(visits)}",flush=True)
                if step%a.save_every and step not in a.gates and step!=a.steps:continue
                for f in (bf,tf,sf,lf):f.flush()
                ck,side=snapshot("candidate.json" if step==a.steps else f"candidate.step{step}.json")
                if step == end:
                    if str(step) in proof:verify_prefix(a,reg,side,step,None)
                    opt.zero_grad(set_to_none=True)
                    del loss, total
                    if a.device == 'cuda':
                        torch.cuda.synchronize()
                        torch.cuda.empty_cache()
                    replay.save_state(torch, root, step, model, opt, side, rng, extra, stream, tool, a.device)
                    print(f"segment_finished_at={h.now()} step={done}", flush=True)
                    return side
    except BaseException as exc:
        failure={**meta,"status":"stopped" if isinstance(exc,KeyboardInterrupt) else "failed","steps_done":done,"final_loss":last,
                 "stopped_at":h.now(),"error":repr(exc),"draw_hashes":trace.values()}
        h.save(root/"run.json",failure)
        print(f"stopped_at={failure['stopped_at']} steps={done} error={exc!r}",flush=True)
        raise
    finally:
        for sig,handler in handlers.items():signal.signal(sig,handler)
