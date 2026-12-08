"""Continue one ordinary model with fixed per-update bridge, foundation and replay quotas."""
from collections import Counter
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

import train_char_identity_tools as old
from bridge_name_objective import BridgeObjective


FOCUS=("one","two","distractor","broken")
KEEP=("echo","copy","identity","index","binding","partner","hops1","hops2")


def validate_quotas(focus,keep):
    if (len(focus)!=len(FOCUS) or len(keep)!=len(KEEP) or
            any(type(n)!=int or n<0 or n%2 for n in (*focus,*keep)) or not sum(focus) or sum(keep)<18 or
            not all(keep) or sum(focus)+sum(keep)!=66):
        raise ValueError("expected 4 focus + 8 foundation paired quotas, 66 total and >=18 foundation with every ability present")


def sample(rng,sources,quotas,old_replay,supp,supp_sampler):
    rows=[]
    for src,n in zip(sources,quotas,strict=True):
        for _ in range(n//2):
            rows.extend((src,i) for i in src.pair(rng))
    for c in old.CAPS:
        rows.extend((old_replay,rng.choice(old_replay.by_cap[c])) for _ in range(8))
    bonus=supp_sampler.draw()
    rows.extend((supp,i) for key,i in bonus)
    if len(rows)!=120 or Counter(k[0] for k,i in bonus)!=dict.fromkeys(old.TOOL_FAMILIES,1):
        raise ValueError("sampler violated the 120-row contract")
    return rows,bonus


def train(args,registry,at_gate):
    import numpy as np
    import torch
    sys.path.insert(0,str(args.a/"tools"))
    import torch_gpt as tg
    import torch_train as tt
    dest=args.out/"train"
    dest.mkdir(exist_ok=False)
    start=old.now()
    seed=args.seed
    torch.manual_seed(seed)
    rng=random.Random(seed)
    if args.device=="cpu":
        torch.set_num_threads(args.cpu_threads)
    cfg,vocab,flat=tg.read_checkpoint(args.init)
    model=tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    del flat
    if len(vocab)+2!=cfg["vocab_size"]:
        raise ValueError("expected native character vocabulary")
    enc=tg.Encoder(vocab)
    prefix=tt.PREFIX.format(**json.loads(args.persona.read_bytes()))
    objective=None
    if args.qk or args.value:
        sys.path.insert(0,str(args.bridge_scorer.parent))
        import audit_entity_bridge as audit
        if Path(audit.__file__).resolve()!=args.bridge_scorer.with_name("audit_entity_bridge.py").resolve():
            raise ValueError("unexpected bridge parser module path")
        objective=BridgeObjective(args.qk,args.value,audit.inspect_question)
    paths=[Path(p) for p in registry["new_paths"]]
    sources=[]
    for p in paths:
        ctor=objective.corpus if objective else old.Corpus
        sources.append(ctor(p,enc,prefix,tt.encode_row,cfg["context"]))
        print(f"encoded={p} rows={len(sources[-1])}",flush=True)
    replay=old.Corpus(args.replay,enc,prefix,tt.encode_row,cfg["context"],replay=True)
    supp=old.Corpus(args.c_pkg/"supplement.jsonl",enc,prefix,tt.encode_row,cfg["context"])
    sampler=old.SupplementSampler(args.c_pkg/"supplement.jsonl",seed)
    meta={"started_at":start,"deployment":False,"batch":120,"lr":args.lr,"seed":seed,"steps":args.steps,
          "init_sha256":registry["c"]["sha256"],"input_lock_sha256":old.sha(args.out/"inputs.json"),"checkpoint_config":cfg,
          "source_order":[*FOCUS,*KEEP],"new_rows":[len(s) for s in sources],"quotas":[*args.focus_quotas,*args.keep_quotas],
          "replay_rows":len(replay),"replay_counts":{c:len(v) for c,v in replay.by_cap.items()},"supplement_rows":len(supp),
          "old_replay_fraction":.45,"per_update":{"six_capability":48,"six_tool_families":6,"bridge":sum(args.focus_quotas),
          "foundation":sum(args.keep_quotas)},"optimizer":"Adam, fresh state","device":args.device,
          "amp_bfloat16":args.device=="cuda","torch_version":str(torch.__version__),"numpy_version":np.__version__,
          "qk_weight":args.qk,"value_identity_weight":args.value,"lm_weight":1,"source_rows_sha256":registry["training_hashes"]}
    if objective:
        meta.update(objective.prepare(model,sources))
    old.save_json(dest/"inputs.json",meta)
    print(f"started_at={start} init={args.init} steps={args.steps} deployment=false",flush=True)
    optimizer=torch.optim.Adam(model.parameters(),lr=args.lr,betas=(.9,.999),eps=1e-8)
    model.train()
    idx={s:i for i,s in enumerate([*sources,replay,supp])}
    trace=hashlib.sha256()
    total=Counter()
    loss_value=None
    done=0
    stop=[None]
    old_handlers={}
    def signal_stop(sig,frame):
        stop[0]=sig
    for sig in (signal.SIGTERM,signal.SIGINT):
        old_handlers[sig]=signal.signal(sig,signal_stop)
    def snapshot(name,status):
        path=dest/name
        if path.exists():
            raise FileExistsError(path)
        tmp=dest/(name+".partial")
        tg.write_checkpoint(str(tmp),cfg,vocab,model.flat())
        tmp.replace(path)
        expected=[n*done for n in (*args.focus_quotas,*args.keep_quotas,48,6)]
        if [total[i] for i in range(len(expected))]!=expected:
            raise ValueError("actual quota differs after optimizer step")
        record={**meta,"steps_done":done,"status":status,"final_loss":loss_value,"selected_at":old.now(),
                "new_rows_consumed":expected[:-2],"effective_new_epochs":[total[i]/len(s) for i,s in enumerate(sources)],
                "six_capability_rows_consumed":{k:8*done for k in old.CAPS},"supplement_rows_consumed":total[len(paths)+1],
                "draw_sha256":trace.hexdigest(),"checkpoint_sha256":old.sha(path),**sampler.statistics()}
        if objective:
            record.update(objective.statistics())
        if status=="finished":
            record["finished_at"]=old.now()
        if status=="stopped":
            record["stopped_at"]=old.now()
        old.save_json(Path(str(path)+".meta.json"),record)
        return path,record
    timer=time.monotonic()
    try:
        for step in range(1,args.steps+1):
            if stop[0] is not None:
                raise KeyboardInterrupt(f"signal {stop[0]}")
            picks,bonus=sample(rng,sources,meta["quotas"],replay,supp,sampler)
            optimizer.zero_grad(set_to_none=True)
            aggregate=None
            for mb in old.microbatches(picks,16000,20000000):
                ctx=torch.autocast("cuda",dtype=torch.bfloat16) if args.device=="cuda" else nullcontext()
                with ctx:
                    fn=objective.loss_sum if objective else old.loss_sum
                    loss=fn(torch,model,mb,args.device,tg.EOS)/120
                loss.backward()
                aggregate=loss.detach() if aggregate is None else aggregate+loss.detach()
            loss_value=aggregate.item()
            if not math.isfinite(loss_value):
                raise FloatingPointError(f"nonfinite loss at {step}")
            optimizer.step()
            done=step
            for src,i in picks:
                key=idx[src]; total[key]+=1; trace.update(struct.pack("<BI",key,i))
            sampler.tally.update(k for k,i in bonus)
            if step==1 or step%args.log_every==0 or step in args.gates:
                elapsed=time.monotonic()-timer
                with (dest/"training-curve.jsonl").open("a",encoding="utf8") as trace_file:
                    trace_file.write(json.dumps({"step":step,"loss":loss_value,"elapsed_seconds":elapsed})+"\n")
                print(f"step={step} loss={loss_value:.6f} elapsed={elapsed:.1f}s",flush=True)
            if step in args.gates or step%args.save_every==0 or step==args.steps:
                name="candidate.json" if step==args.steps else f"candidate.step{step}.json"
                path,rec=snapshot(name,"finished" if step==args.steps else "snapshot")
                if step in args.gates:
                    if args.device=="cuda":
                        torch.cuda.empty_cache()
                    reasons=at_gate(step,path,rec)
                    rec.update(gate_passed=not reasons,gate_failures=reasons)
                    old.save_json(Path(str(path)+".meta.json"),rec)
                    if reasons and args.gate_action=="stop" and step<args.steps:
                        rec.update(status="gate-stopped",stopped_at=old.now(),gate_failures=reasons)
                        old.save_json(Path(str(path)+".meta.json"),rec)
                        old.save_json(dest/"run.json",rec)
                        print(f"stopped_at={rec['stopped_at']} gate={step}",flush=True)
                        return rec
        old.save_json(dest/"run.json",rec)
        print(f"finished_at={rec['finished_at']}",flush=True)
        return rec
    except BaseException as exc:
        if isinstance(exc,KeyboardInterrupt) and done:
            _,record=snapshot(f"candidate.stopped.step{done}.json","stopped")
        else:
            record={**meta,"status":"failed","steps_done":done,"stopped_at":old.now()}
        old.save_json(dest/"run.json",{**record,"error":repr(exc)})
        raise
    finally:
        for sig,handler in old_handlers.items():
            signal.signal(sig,handler)
