"""Recover tool and chat retention on the I checkpoint while replaying actual name tasks."""
import argparse
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import random
import signal
import struct
import sys
import time
import traceback


BASE = Path("/root/autodl-tmp")
HERE = Path(__file__).resolve().parent
PARENT = "bde933f914c5e5dd26b85faccff997514586b8177c93e9b4623a83cc1a301bb6"
G_LOCK = "e8fbae5608948b68199b7b55831994006bbbe58fc05e4bbab63eddf04daf60ed"
NEW_QUOTAS = {"expanded":22,"mixed":10,"role":4,"hops2":2,"partner":2,"echo":2}
GATES = (128,512,1024)


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(p, value):
    tmp = p.with_name(p.name+".partial")
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
    tmp.replace(p)


def draws(step, rng, extra_rng, new, replay, supplement, chat, sampler, caps):
    picks = []
    for k,n in NEW_QUOTAS.items():
        for _ in range(n//2):
            picks.extend((new[k],i) for i in new[k].pair(rng))
    for cap in caps:
        indices = chat.draw(step,rng) if cap=="chat" else rng.choices(replay.by_cap[cap],k=8)
        picks.extend((replay,i) for i in indices)
    extra = extra_rng.choices(replay.by_cap["chat"],k=3)
    for tag in ("history","history","correction"):
        extra.append(extra_rng.choice(chat.eligible[tag]))
    picks.extend((replay,i) for i in extra)
    bonus = [entry for _ in range(4) for entry in sampler.draw()]
    picks.extend((supplement,i) for key,i in bonus)
    if len(picks)!=120 or len(bonus)!=24 or len(extra)!=6:
        raise ValueError("incorrect R optimizer batch")
    return picks, bonus


def setup(a):
    gbase = a.h_engine/"g-role-v2"
    if sha(gbase/"g-lock.json")!=G_LOCK:
        raise ValueError("changed original G training dependencies")
    lock = read(gbase/"g-lock.json")
    for name,checksum in lock["local_files"].items():
        if sha(gbase/name)!=checksum:
            raise ValueError("changed G component: "+name)
    a.a = BASE/"multihop-clean-20261201"
    a.role = BASE/"single-fact-role-course-20261202-v2"
    a.engine = BASE/"single-fact-role-engine-20261202-v1"
    a.bridge = a.a/"course/bridge-v2"
    a.c = BASE/"char-tools-continuation-20261202-pkg-v2"
    a.matched = a.a/"course/matched-binding-ac"
    a.rewire = a.a/"course/open-degree-rewire-v1"
    a.degree = a.h_engine/"degree"
    a.persona = Path("/root/runs/elementary-20m-runs/persona.json")
    local = read(HERE/"files.json")
    if sha(HERE/"files.json")!=a.script_lock or any(sha(HERE/n)!=v for n,v in local["files"].items()):
        raise ValueError("R engine differs from release lock")
    for group,files in lock["external"].items():
        for name,checksum in files.items():
            if sha(getattr(a,group)/name)!=checksum:
                raise ValueError("changed reference input: "+name)
    if sha(a.persona)!=lock["persona_sha256"]:
        raise ValueError("wrong persona")
    expand=read(a.role_expansion/"files.json"); mixed=read(a.mixed/"files.json"); tool=read(a.repair/"tool-repair.json")
    if (sha(a.role_expansion/"files.json")!=a.expansion_sha or sha(a.mixed/"files.json")!=a.mixed_sha
            or sha(a.repair/"tool-repair.json")!=a.repair_sha):
        raise ValueError("wrong expansion, mixed-length or tool repair roster")
    for folder, files in ((a.role_expansion,expand["files"]),(a.mixed,mixed["files"])):
        for n,v in files.items():
            if sha(folder/n)!=v:
                raise ValueError("changed name source or case file: "+n)
    for name,field in (("eligible-train-indices.json","eligible_sha256"),("twohop_tool_slot_plan.py","sampler_sha256"),
                       ("paired-512-updates.jsonl","paired_512_sha256")):
        if sha(a.repair/name)!=tool[field]:
            raise ValueError("changed tool replay input: "+name)
    original=read(a.parent_run);side=Path(str(a.parent)+".meta.json");candidate=read(side)
    if (sha(a.parent)!=a.init_sha or a.init_sha!=PARENT or original!=candidate or original["status"]!="gate-stopped"
            or original["steps_done"]!=2000 or not original.get("stopped_at") or original["checkpoint_sha256"]!=a.init_sha):
        raise ValueError("R can only repair the verified, terminal I2k candidate")
    prev=read(a.parent_run.parent.parent/"evaluations/step-2000/report.json")
    if (prev["checkpoint_sha256"]!=a.init_sha or set(prev["failures"])!={"A/chat","run1/tools"}
            or (prev["matrix"]["chat"]["cases_correct"],prev["matrix"]["tools"]["cases_correct"])!=(75,90)):
        raise ValueError("documented correction targets differ from real parent gate")
    paths={"expanded":a.role_expansion/"train.jsonl","mixed":a.mixed/"train.jsonl"}
    for key,ref,_,_ in lock["source_spec"]:
        group,rel=ref.split("/",1)
        if key in NEW_QUOTAS:
            paths[key]=getattr(a,group)/rel
    paths.update(replay=a.a/"replay/public-info-proof-v2.jsonl", supplement=a.c/"supplement.jsonl")
    sys.path[:0]=[str(gbase),str(a.engine),str(a.a/"tools"),str(a.repair)]
    record={"schema":"repaired-tools-v1","deployment":False,"init_sha256":a.init_sha,
            "source_rows_sha256":{k:sha(v) for k,v in paths.items()},"paths":{k:str(v) for k,v in paths.items()},
            "parent_run_sha256":sha(a.parent_run),"parent_report_sha256":sha(a.parent_run.parent.parent/"evaluations/step-2000/report.json"),
            "parent_weight":str(a.parent),"parent_run":str(a.parent_run),"parent_stopped_at":original["stopped_at"],"release_sha256":a.script_lock,
            "source_locks":{"expanded":a.expansion_sha,"mixed":a.mixed_sha,"tool_repair":a.repair_sha,"g":G_LOCK},
            "trainer_sha256":sha(Path(__file__)),"evaluator_sha256":sha(HERE/"eval_tool_repair_gate.py"),
            "tool_sampler_sha256":sha(a.repair/"twohop_tool_slot_plan.py"),"persona_sha256":sha(a.persona),
            "runtime_sha256":sha(sys.executable),"ordinary_trainer_sha256":sha(gbase/"g_role_trainer.py"),
            "batch":120,"steps":1024,"gates":GATES,"lr":0.00005,"seed":42,"replay_fraction":0.65,
            "new_quotas":NEW_QUOTAS,"per_update":{"new":42,"six":48,"extra_chat":6,"supplementary_tools":24},
            "replay_excluded":[],"training_loss":"native unweighted mean of per-row assistant-token means"}
    return paths,record


def train(a,paths,reg):
    import torch
    import torch_gpt as tg
    import torch_train as tt
    import g_role_trainer as g
    import chat_arithmetic_replay_plan as cp
    from twohop_tool_slot_plan import ToolSampler
    from eval_tool_repair_gate import evaluate
    folder=a.out/"train";folder.mkdir(exist_ok=False)
    started=now()
    print(f"started_at={started} parent={a.parent} deployment=false",flush=True)
    step=0;last=None;rec={**reg,"started_at":started,"steps_done":0}
    stopped=[]
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda signo,frame:stopped.append(signo))
    try:
        torch.manual_seed(42)
        rng=random.Random(42);extra_rng=random.Random("repaired-tools-v1/extra-chat/42")
        cfg,vocab,flat=tg.read_checkpoint(a.parent)
        if cfg!=read(Path(str(a.parent)+".meta.json"))["checkpoint_config"]:
            raise ValueError("configured architecture differs from parent")
        enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**read(a.persona))
        sources={k:g.Corpus(p,enc,prefix,tt.encode_row,cfg["context"],replay=k=="replay") for k,p in paths.items()}
        old,tool=sources["replay"],sources["supplement"]
        chat=cp.ChatReplayPlan(a.engine,paths["replay"],42,old.by_cap["chat"])
        sampler=ToolSampler(paths["supplement"],42)
        source_ids={sources[k]:j for j,k in enumerate(paths)}
        source_names={v:k for k,v in sources.items()}
        cap_by_index={i:cap for cap,indices in old.by_cap.items() for i in indices}
        actual_sources, actual_caps=Counter(),Counter()
        model=tg.GPT(cfg).to("cuda");model.load_flat(flat);del flat
        model.train();optimizer=torch.optim.Adam(model.parameters(),lr=reg["lr"],betas=(0.9,0.999),eps=1e-8)
        draws_sha=hashlib.sha256()
        meta={**reg,"started_at":started,"checkpoint_config":cfg,"optimizer":"fresh Adam","device":"cuda","amp_bfloat16":True,
              "source_order":list(paths),"source_rows":{k:len(v) for k,v in sources.items()},"old_cap_source_rows":{k:len(v) for k,v in old.by_cap.items()},
              "input_lock_sha256":sha(a.out/"inputs.json"),"torch_version":torch.__version__}
        save(folder/"inputs.json",meta)
        def snapshot(name):
            dest=folder/name
            temp=dest.with_name(name+".partial")
            if dest.exists():
                raise FileExistsError(dest)
            tg.write_checkpoint(str(temp),cfg,vocab,model.flat());temp.replace(dest)
            counts={k:step*n for k,n in NEW_QUOTAS.items()}
            counts.update(replay=54*step,supplement=24*step)
            wanted_caps={k:(14 if k=="chat" else 8)*step for k in g.CAPS}
            if dict(actual_sources)!=counts or dict(actual_caps)!=wanted_caps:
                raise ValueError("committed row identities disagree with source or capability quotas")
            v={**meta,"steps_done":step,"selected_at":now(),"checkpoint_sha256":sha(dest),"final_loss":last,
               "ordered_draws_sha256":draws_sha.hexdigest(),"source_rows_consumed":counts,
               "effective_source_epochs":{k:x/len(sources[k]) for k,x in counts.items()},
               "old_cap_consumed":{k:(14 if k=="chat" else 8)*step for k in g.CAPS},
               "total_tool_rows_consumed":32*step,"total_replay_rows_consumed":78*step,**sampler.statistics()}
            if sum(counts.values())!=120*step or sum(sampler.tally.values())!=24*step:
                raise ValueError("actual replay counters disagree")
            save(Path(str(dest)+".meta.json"),v)
            return dest,v
        timer=time.monotonic()
        with (folder/"ordered-draws.bin").open("xb") as trace:
            for update in range(1,1025):
                if stopped:
                    raise KeyboardInterrupt(f"signal {stopped[-1]}")
                batch,bonus=draws(update,rng,extra_rng,sources,old,tool,chat,sampler,g.CAPS)
                optimizer.zero_grad(set_to_none=True);total=0.
                for mb in g.microbatches(batch,16000,20000000):
                    with torch.autocast("cuda",dtype=torch.bfloat16):
                        loss=g.loss_sum(torch,model,mb,"cuda",tg.EOS)/120
                    loss.backward(); total+=loss.detach()
                value=total.item()
                if not math.isfinite(value):
                    raise FloatingPointError("nonfinite loss")
                optimizer.step();step,last=update,value
                sampler.tally.update(k for k,_ in bonus)
                actual_sources.update(source_names[s] for s,_ in batch)
                actual_caps.update(cap_by_index[idx] for s,idx in batch if s is old)
                raw=b"".join(struct.pack("<BI",source_ids[s],idx) for s,idx in batch)
                trace.write(raw);draws_sha.update(raw)
                if step==1 or step%32==0:
                    print(f"step={step} loss={value:.6f} elapsed={time.monotonic()-timer:.1f}s",flush=True)
                if step%128:
                    continue
                trace.flush()
                dest,rec=snapshot("candidate.json" if step==1024 else f"candidate.step{step}.json")
                if step not in GATES:
                    continue
                gate=evaluate(a,step,dest,rec["checkpoint_sha256"])
                failures=gate["hard_failures"]
                can_continue=not failures or gate["repair_only_remaining"]
                if step==1024 or not can_continue:
                    status="gate-stopped" if failures else "finished"
                    tkey="stopped_at" if failures else "finished_at"
                    rec.update(status=status,gate_failures=failures)
                    rec[tkey]=now()
                    save(Path(str(dest)+".meta.json"),rec);save(folder/"run.json",rec)
                    print(f"{tkey}={rec[tkey]} step={step} failures={failures}",flush=True)
                    return
    except BaseException as exc:
        rec={**reg,"started_at":started,"stopped_at":now(),"steps_done":step,"final_loss":last,
             "status":"stopped" if isinstance(exc,KeyboardInterrupt) else "failed","error":repr(exc)}
        save(folder/"run.json",rec);traceback.print_exc()
        print(f"stopped_at={rec['stopped_at']} step={step}",flush=True)
        raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("preflight","launch"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--script-lock",required=True)
    p.add_argument("--parent",type=Path,default=BASE/"expanded-name-role-I-20261202-v1/train/candidate.step2000.json")
    p.add_argument("--parent-run",type=Path,default=BASE/"expanded-name-role-I-20261202-v1/train/run.json")
    p.add_argument("--init-sha",default=PARENT)
    p.add_argument("--h-engine",type=Path,default=BASE/"twohop-whole-scene-H-engine-20261202-v2")
    p.add_argument("--role-expansion",type=Path,default=BASE/"single-fact-expanded-I-course-20261202-v1")
    p.add_argument("--expansion-sha",default="c9009a2b8c62c5d966c05b19360bef53457d59e901fd5f62466cf8d060fd124c")
    p.add_argument("--mixed",type=Path,default=BASE/"mixed-length-role-K-course-20261202-v1")
    p.add_argument("--mixed-sha",default="ecdf78c2cb1062163ef950c6bae3a3d99395fb6e5d5740fe2e380eb937346eab")
    p.add_argument("--repair",type=Path,default=BASE/"tools-six-repair-K-20261202-v1")
    p.add_argument("--repair-sha",default="865db4212be75ef43876e36d197d286969e483ec7ea73364a38b8320efa608df")
    p.add_argument("--eval-batch",type=int,default=32)
    a=p.parse_args()
    print(f"preflight_started_at={now()}",flush=True)
    paths,reg=setup(a)
    if a.action=="preflight":
        print(json.dumps(reg,ensure_ascii=False));return
    a.out.mkdir(parents=True,exist_ok=False);save(a.out/"inputs.json",reg)
    from eval_tool_repair_gate import evaluate
    zero=evaluate(a,0,a.parent,a.init_sha)
    if not zero["hard_failures"]:
        raise ValueError("actual zero-step baseline no longer shows the registered repair targets")
    with (a.out/"training.log").open("x",encoding="utf8",buffering=1) as log,redirect_stdout(log),redirect_stderr(log):
        train(a,paths,reg)
    done=read(a.out/"train/run.json")
    result={k:done.get(k) for k in ("status","deployment","steps_done","finished_at","stopped_at","gate_failures","checkpoint_sha256")}
    save(a.out/"result.json",result);print(json.dumps(result),flush=True)


if __name__=="__main__":
    main()
