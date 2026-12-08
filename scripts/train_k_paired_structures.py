"""Train the ordinary GPT with complete counterfactual graphs and single-fact name replay."""
from collections import Counter, defaultdict
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import random
import signal
import struct
import sys
import time

LABELS=("是","否","无法确定")
KINDS=("path-sham","gain-loss")
REPS=("base","augmented")
REVIEW=("echo","copy","identity","index","binding","partner","hops1","hops2","one","two","distractor","broken")
SOURCES=("graph","expanded","mixed","role",*REVIEW,"replay","tool_supplement")


def check(condition,reason):
    if not condition:raise ValueError(reason)


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def load_graph(root):
    source=root/"train.jsonl"
    with source.open("rb") as fp:rows=[json.loads(s) for s in fp]
    index=load(root/"scenes.json");by_kind=defaultdict(list);seen=set();used=set()
    ids={r["id"] for r in rows}
    check(len(ids)==len(rows),"duplicate printed graph row")
    for sc in index:
        name,kind=sc["scene"],sc["kind"]
        check(name not in seen and kind in KINDS and set(sc["representations"])==set(REPS),"invalid scene index")
        seen.add(name);variants=[]
        for rep in REPS:
            indices=sc["representations"][rep]
            check(len(indices)==6 and len(set(indices))==6 and all(type(i) is int and 0<=i<len(rows) and i not in used for i in indices),"invalid training source offsets")
            used.update(indices);cells={};worlds=Counter()
            for i in indices:
                r=rows[i];w=r["world"];key=(w,r["cell"])
                check(key not in cells and r["scene"]==name and r["representation"]==rep and r["answer"] in LABELS and
                      r["messages"]==[{"role":"user","content":r["question"]},{"role":"assistant","content":"答案："+r["answer"]+"。"}],
                      "registry row does not match printed scene/answer")
                cells[key]=(r["answer"],r["direction"]);worlds[w]+=1
            check(Counter(a for a,_ in cells.values())==dict.fromkeys(LABELS,2),"unbalanced six answers")
            check(sorted(worlds.values())==([2,2,2] if kind=="path-sham" else [3,3]),"wrong world membership")
            if kind=="gain-loss":
                check(all({a for (k,_),(a,_) in cells.items() if k==w}==set(LABELS) for w in worlds),"wrong gain/loss label balance")
            variants.append(cells)
        check(variants[0]==variants[1],"the two surface variants disagree about a world/cell decision")
        by_kind[kind].append(sc)
    check(used==set(range(len(rows))) and set(by_kind)==set(KINDS) and len(by_kind[KINDS[0]])==len(by_kind[KINDS[1]]),"incomplete graph source or unbalanced kinds")
    return by_kind


class Stream:
    def __init__(self,by_kind,seed):
        self.items=by_kind
        self.rng={k:random.Random(f"{seed}/K/graph/{k}") for k in KINDS}
        self.bags={k:[] for k in KINDS}

    def draw(self):
        picked=[]
        for k in KINDS:
            if not self.bags[k]:
                self.bags[k]=list(self.items[k])
                self.rng[k].shuffle(self.bags[k])
            picked.append(self.bags[k].pop())
        return picked


def review_at(step):
    return [REVIEW[((step-1)*8+i)%len(REVIEW)] for i in range(8)]


def draw(step,rng,sources,stream,chat,tool,caps):
    pair_scenes=stream.draw()
    picks=[("graph",idx) for sc in pair_scenes for rep in REPS for idx in sc["representations"][rep]]
    for name,n in [("expanded",7),("mixed",4),("role",2),*((s,1) for s in review_at(step))]:
        for _ in range(n):
            pair=sources[name].pair(rng)
            check(len(pair)==2,"incomplete name/review pair")
            picks.extend((name,i) for i in pair)
    for cap in caps:
        indices=chat.draw(step,rng) if cap=="chat" and chat is not None else [rng.choice(sources["replay"].by_cap[cap]) for _ in range(8)]
        picks.extend(("replay",i) for i in indices)
    bonus=tool.draw()
    check(len(bonus)==6 and all(0<=i<len(sources["tool_supplement"]) for _,i in bonus),"incomplete six tool slots")
    picks.extend(("tool_supplement",i) for _,i in bonus)
    check(len(picks)==120,"invalid total K batch")
    return picks,pair_scenes,bonus


def train(a,reg,callback,h):
    import torch
    sys.path.insert(0,str(a.a/"tools"))
    import torch_gpt as tg
    import torch_train as tt
    import g_role_trainer as g
    import train_h_scene as original
    sys.path.insert(0,str(a.tool_plan))
    from twohop_tool_slot_plan import ToolSampler
    root=a.out/"train";root.mkdir(exist_ok=False);start=g.now()
    meta={"deployment":False,"started_at":start,"init_sha256":reg["parent"]["checkpoint_sha256"],"batch":120,
          "source_rows_sha256":reg["source_sha256"],"settings":reg["settings"],"input_lock_sha256":digest(a.out/"inputs.json"),
          "source_order":list(SOURCES),"scene_registry_sha256":digest(a.graph/"scenes.json"),"optimizer":"fresh Adam",
          "first_weight":a.first_weight,"lr":a.lr,"steps":a.steps,"seed":a.seed,"ordinary_six_capability_per_step":8,
          "base_lm":"sum of mean assistant-only row losses divided by 120","auxiliary":"full-vocabulary first-answer CE over the 24 graph rows",
          "replay_fraction":0.45,"excluded_replay_capabilities":[]}
    done=0;last=None;trace=hashlib.sha256();visits=Counter();source_count=Counter();labels=Counter();chat_count=Counter();stops=[]
    handlers={s:signal.signal(s,lambda signum,frame:stops.append(signum)) for s in (signal.SIGINT,signal.SIGTERM)}
    print(f"started_at={start} steps={a.steps}",flush=True)
    try:
        for k in SOURCES:check(digest(Path(reg["sources"][k]))==reg["source_sha256"][k],"source differs: "+k)
        check(digest(a.parent)==meta["init_sha256"],"parent digest differs")
        cfg,vocab,weights=tg.read_checkpoint(a.parent)
        check(cfg["vocab_size"]==len(vocab)+2,"non-native vocabulary")
        torch.manual_seed(a.seed)
        if a.device=="cpu":torch.set_num_threads(a.cpu_threads)
        model=tg.GPT(cfg).to(a.device);model.load_flat(weights);del weights
        enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**load(a.persona));model.train()
        sources={}
        for k in SOURCES:
            sources[k]=g.Corpus(Path(reg["sources"][k]),enc,prefix,tt.encode_row,cfg["context"],replay=k=="replay")
            print(f"encoded={k} rows={len(sources[k])}",flush=True)
        graph=load_graph(a.graph);stream=Stream(graph,a.seed)
        groups=[{"rows":sc["representations"][rep]} for kind in KINDS for sc in graph[kind] for rep in REPS]
        targets=original.positions(sources["graph"],groups,enc,tg.EOS)
        rng=random.Random(a.seed);tool=ToolSampler(Path(reg["sources"]["tool_supplement"]),a.seed)
        chat=None
        if a.chat_plan:
            sys.path.insert(0,str(a.engine))
            from chat_arithmetic_replay_plan import ChatReplayPlan
            chat=ChatReplayPlan(a.engine,Path(reg["sources"]["replay"]),a.seed,sources["replay"].by_cap["chat"])
        source_ids={k:i for i,k in enumerate(SOURCES)}
        meta.update(source_rows={k:len(s) for k,s in sources.items()},graph_scenes={k:len(v) for k,v in graph.items()},
                    first_decision_coefficients=original.coefficients(24,a.first_weight),torch_version=str(torch.__version__),
                    device=a.device,amp_bfloat16=a.device=="cuda")
        g.save_json(root/"inputs.json",meta)
        optimizer=torch.optim.Adam(model.parameters(),lr=a.lr,betas=(.9,.999),eps=1e-8)
        since=time.monotonic()
        def snapshot(name):
            path=root/name;tmp=path.with_suffix(".partial")
            check(not path.exists() and not tmp.exists(),"checkpoint already exists")
            tg.write_checkpoint(str(tmp),cfg,vocab,model.flat());tmp.rename(path)
            side={**meta,"steps_done":done,"final_loss":last,"status":"snapshot","selected_at":g.now(),"checkpoint_sha256":digest(path),
                  "source_rows_consumed":dict(source_count),"first_token_counts":dict(labels),"scene_visits":dict(visits),
                  "draw_sha256":trace.hexdigest(),"targeted_chat_draws":dict(chat_count),"tool_statistics":tool.statistics()}
            g.save_json(Path(str(path)+".meta.json"),side)
            return path,side
        with (root/"ordered-draws.bin").open("xb") as tracefile,(root/"scene-draws.jsonl").open("x",encoding="utf8") as scene_log:
            for step in range(1,a.steps+1):
                if stops:raise KeyboardInterrupt(f"signal {stops[0]}")
                picks,scenes,bonus=draw(step,rng,sources,stream,chat,tool,g.CAPS)
                optimizer.zero_grad(set_to_none=True);total=None
                batches=[(sources[k],i) for k,i in picks]
                for mb in g.microbatches(batches,16000,20000000):
                    mode=torch.autocast("cuda",dtype=torch.bfloat16) if a.device=="cuda" else nullcontext()
                    with mode:loss=original.objective(torch,g,model,mb,a.device,tg.EOS,sources["graph"],targets,24,a.first_weight)
                    loss.backward()
                    total=loss.detach() if total is None else total+loss.detach()
                last=total.item();check(torch.isfinite(total).item(),"nonfinite K loss");optimizer.step();done=step
                payload=b"".join(struct.pack("<BI",source_ids[k],i) for k,i in picks);trace.update(payload);tracefile.write(payload)
                names=[s["scene"] for s in scenes];visits.update(names);source_count.update(k for k,_ in picks)
                labels.update(targets[i][2] for k,i in picks if k=="graph");tool.tally.update(cell for cell,_ in bonus)
                scene_log.write(json.dumps({"step":step,"scenes":names,"kinds":KINDS},separators=(",",":"))+"\n")
                if chat:chat_count[chat.target_kind(step)]+=1
                if step==1 or step%a.log_every==0 or step==a.steps:
                    print(f"step={step} loss={last:.6f} elapsed={time.monotonic()-since:.1f}s distinct_scenes={len(visits)}",flush=True)
                if step%a.save_every and step not in a.gates and step!=a.steps:continue
                tracefile.flush();scene_log.flush()
                ck,side=snapshot("candidate.json" if step==a.steps else f"candidate.step{step}.json")
                fail=callback(step,ck,side) if step in a.gates else []
                if fail or step==a.steps:
                    key="stopped_at" if fail else "finished_at";side.update(status="gate-stopped" if fail else "finished",gate_failures=fail)
                    side[key]=g.now();g.save_json(Path(str(ck)+".meta.json"),side);g.save_json(root/"run.json",side)
                    print(f"{key}={side[key]} step={done} failures={fail}",flush=True);return side
    except BaseException as err:
        side={**meta,"steps_done":done,"stopped_at":g.now(),"status":"stopped" if isinstance(err,KeyboardInterrupt) else "failed",
              "final_loss":last,"draw_sha256":trace.hexdigest(),"error":repr(err)}
        if done:
            ck,base=snapshot(f"candidate.interrupted.step{done}.json");side={**base,**side};g.save_json(Path(str(ck)+".meta.json"),side)
        g.save_json(root/"run.json",side);print(f"stopped_at={side['stopped_at']} steps={done} error={err!r}",flush=True);raise
    finally:
        for sig,handler in handlers.items():signal.signal(sig,handler)
