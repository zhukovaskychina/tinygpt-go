"""Experimental training-only H schedule and first-answer CE on ordinary GPT logits."""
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

from bridge_degree_six import LABELS, WholeSceneSampler, digest, require

SOURCE_NAMES = ("role", "echo", "copy", "identity", "index", "binding", "partner", "hops1", "hops2",
                "one", "two", "distractor", "broken")
ALL_SOURCES = (*SOURCE_NAMES, "replay", "tool_supplement")
REVIEW_QUOTAS = {36: (8,2,2,2,2,2,2,2,2,2,2,2), 24: (16,4,4,2,2,2,2,2,2,2,2,2)}


class SceneStream:
    """Wrap the frozen one-scene draws, also keeping 4/6-scene updates distinct across a pass boundary."""
    def __init__(self, original):
        self.original = original
        self.pending = []

    def take(self, n):
        require(1 <= n <= len(self.original.scenes), "insufficient distinct scenes")
        picked = {}
        deferred = []
        for_pending = iter(self.pending)
        while len(picked) < n:
            item = next(for_pending, None)
            if item is None:
                item = self.original.draw(6)[0]
            if item["scene"] in picked:
                deferred.append(item)
            else:
                picked[item["scene"]] = item
        self.pending = [*deferred, *for_pending]
        return list(picked.values())


def sample(rng, new, replay, supplement, supp_sampler, chat, scene_stream, scene_rows, step, g):
    scenes = scene_stream.take(scene_rows//6)
    picks = [(new[-1], i) for s in scenes for i in s["rows"]]
    for source, quota in zip(new[:-1], REVIEW_QUOTAS[scene_rows], strict=True):
        for _ in range(quota//2):
            picks.extend((source, i) for i in source.pair(rng))
    for cap in g.CAPS:
        indices = chat.draw(step, rng) if cap == "chat" and chat is not None else [
            rng.choice(replay.by_cap[cap]) for _ in range(8)]
        picks.extend((replay, i) for i in indices)
    bonus = supp_sampler.draw()
    require([cell[0] for cell, i in bonus] == list(g.TOOL_FAMILIES), "tool family quota drift")
    picks.extend((supplement, i) for cell, i in bonus)
    require(len(picks) == 120 and len({s["scene"] for s in scenes}) == scene_rows//6, "invalid H batch")
    return picks, scenes, bonus


def positions(broken, selected_scenes, enc, eos):
    targets = {tuple(enc.encode(f"答案：{label}。\n")+[eos]): label for label in LABELS}
    prefix = len(enc.encode("答案："))
    result = {}
    for scene in selected_scenes:
        labels = []
        for idx in scene["rows"]:
            lo, hi = broken.offsets[idx:idx+2]
            ids = broken.ids[lo:hi]
            active = [i for i, on in enumerate(broken.mask[lo:hi]) if i and on]
            label = targets.get(tuple(ids[i] for i in active))
            require(label in LABELS, "non-native or shifted scene answer")
            target = active[prefix]
            require(ids[target] == enc.encode(label)[0], "assistant first-answer token mismatch")
            result[idx] = (target-1, ids[target], label)
            labels.append(label)
        require(Counter(labels) == dict.fromkeys(LABELS,2), "unequal supervised source labels")
    return result


def objective(torch, g, model, mb, device, eos, broken, targets, scene_rows, weight):
    """Ordinary mean of row means plus weight times the full-vocabulary mean over scene decision positions."""
    if weight == 0:
        return g.loss_sum(torch, model, mb, device, eos)/120
    alignment = [(j,*targets[i][:2]) for j,(source,i) in enumerate(mb) if source is broken]
    if not alignment:
        return g.loss_sum(torch, model, mb, device, eos)/120
    selected_ce = None

    def forward(ids):
        nonlocal selected_ce
        logits = model(ids)
        batch, column, target = torch.tensor(alignment, dtype=torch.long, device=device).T
        selected_ce = torch.nn.functional.cross_entropy(logits[batch, column].float(), target, reduction="sum")
        return logits

    lm = g.loss_sum(torch, forward, mb, device, eos)/120
    return lm + (weight/scene_rows)*selected_ce


def draw_bytes(picks, sources):
    return b"".join(struct.pack("<BI", sources[src], idx) for src, idx in picks)


def coefficients(scene_rows, weight):
    return {label: {"rows_per_step":scene_rows//3,"ordinary_sum":scene_rows/(3*120*(10 if label == "无法确定" else 7)),
                    "auxiliary_sum":weight/3,"auxiliary_per_selected_row":weight/scene_rows} for label in LABELS}


def train(args, registry, on_snapshot):
    from datetime import datetime
    if (args.out/"train").exists():
        raise FileExistsError(args.out/"train")
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    print(f"started_at={started} parent={args.parent} deployment=false",flush=True)
    try:
        return _train(args,registry,on_snapshot)
    except BaseException as exc:
        # Failures during file verification, tokenization or device initialization precede the loop.
        run = args.out/"train/run.json"
        if run.parent.is_dir() and not run.exists():
            when = datetime.now().astimezone().isoformat(timespec="seconds")
            record = {"started_at":started,"stopped_at":when,"status":"failed","steps_done":0,"deployment":False,
                      "parent_sha256":registry["parent"]["checkpoint_sha256"],"error":repr(exc)}
            with run.open("x",encoding="utf8") as f:
                json.dump(record,f,ensure_ascii=False,indent=2)
            print(f"stopped_at={when} initialization_error={exc!r}",flush=True)
        raise


def _train(args, registry, on_snapshot):
    import torch
    import numpy
    sys.path.insert(0,str(args.a/"tools"))
    import torch_gpt as tg
    import torch_train as tt
    import g_role_trainer as g
    require(args.scene_scope in ("tiny_fit","all") and args.scene_rows in REVIEW_QUOTAS and
            math.isfinite(args.first_weight) and args.first_weight >= 0, "invalid H curriculum/CE")
    require(len(registry["source_paths"]) == len(SOURCE_NAMES), "wrong source count")
    train_dir = args.out/"train"
    train_dir.mkdir(exist_ok=False)
    start = g.now()
    sources = [Path(p) for p in registry["source_paths"]]
    replay_path = args.a/"replay/public-info-proof-v2.jsonl"
    supplement_path = args.c/"supplement.jsonl"
    source_hashes = {n:digest(p) for n,p in zip(ALL_SOURCES, [*sources,replay_path,supplement_path], strict=True)}
    cfg, vocab, flat = tg.read_checkpoint(args.parent)
    require(len(vocab)+2 == cfg["vocab_size"], "requires native character vocabulary")
    init_hash = digest(args.parent)
    require(init_hash == registry["parent"]["checkpoint_sha256"], "unlocked parent")
    torch.manual_seed(args.seed)
    if args.device == "cpu":
        torch.set_num_threads(args.cpu_threads)
    enc = tg.Encoder(vocab)
    prefix = tt.PREFIX.format(**json.loads(args.persona.read_bytes()))
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    del flat
    model.train()
    source_args = (enc, prefix, tt.encode_row, cfg["context"])
    new = []
    for path in sources:
        new.append(g.Corpus(path,*source_args))
        print(f"encoded={path} rows={len(new[-1])}",flush=True)
    old = g.Corpus(replay_path,*source_args,replay=True)
    supp = g.Corpus(supplement_path,*source_args)
    supplement = g.SupplementSampler(supplement_path,args.seed)
    chat = None
    if args.chat_plan:
        sys.path.insert(0,str(args.engine))
        from chat_arithmetic_replay_plan import ChatReplayPlan
        chat = ChatReplayPlan(args.engine,replay_path,args.seed,old.by_cap["chat"])
    sampler = WholeSceneSampler(args.degree,sources[-1],args.seed,scope=args.scene_scope)
    stream = SceneStream(sampler)
    targets = positions(new[-1],sampler.scenes,enc,tg.EOS)
    rng = random.Random(args.seed)
    source_index = {src:idx for idx,src in enumerate([*new,old,supp])}
    optimizer = torch.optim.Adam(model.parameters(),lr=args.lr,betas=(.9,.999),eps=1e-8)
    meta = {
        "schema":"h-whole-scene-train-v1","deployment":False,"started_at":start,"checkpoint_config":cfg,
        "init_sha256":init_hash,"input_lock_sha256":digest(args.out/"inputs.json"),"source_rows_sha256":source_hashes,
        "scene_index_sha256":digest(args.degree/"scenes.json"),"scene_scope":args.scene_scope,"scene_rows":args.scene_rows,
        "scene_count":len(sampler.scenes),"steps":args.steps,"gates":args.gates,"batch":120,"seed":args.seed,
        "device":args.device,"amp_bfloat16":args.device=="cuda","lr":args.lr,"source_order":ALL_SOURCES,
        "first_weight":args.first_weight,"first_decision_coefficients":coefficients(args.scene_rows,args.first_weight),
        "chat_plan":args.chat_plan,"source_rows":{n:len(s) for n,s in zip(ALL_SOURCES,[*new,old,supp],strict=True)},
        "review_quotas":dict(zip(SOURCE_NAMES[:-1],REVIEW_QUOTAS[args.scene_rows],strict=True)),
        "optimizer":"fresh Adam","torch_version":str(torch.__version__),"numpy_version":str(numpy.__version__),
        "log_every":args.log_every,"save_every":args.save_every,"capability_replay_fraction":0.40,
        "tool_supplement_fraction":0.05,"replay_excluded":[],"train_module_sha256":digest(Path(__file__)),
        "ordinary_lm_module_sha256":digest(Path(g.__file__)),
    }
    g.save_json(train_dir/"inputs.json",meta)
    draws = hashlib.sha256()
    counts = Counter()
    seen = Counter()
    first = Counter()
    targeted = Counter()
    done = 0
    last_loss = None
    stop = []
    handlers = {sig:signal.signal(sig,lambda signo,_:stop.append(signo)) for sig in (signal.SIGINT,signal.SIGTERM)}
    timer = time.monotonic()
    print(f"started_at={start} scene_scope={args.scene_scope} steps={args.steps}",flush=True)

    def save(name,status):
        path = train_dir/name
        if path.exists():
            raise FileExistsError(path)
        tmp = path.with_name(path.name+".partial")
        tg.write_checkpoint(str(tmp),cfg,vocab,model.flat())
        tmp.replace(path)
        require(counts["replay"] == 48*done and counts["tool_supplement"] == 6*done and
                all(first[l] == args.scene_rows*done//3 for l in LABELS), "actual optimizer quotas diverged")
        rec = {**meta,"steps_done":done,"status":status,"final_loss":last_loss,"selected_at":g.now(),
               "checkpoint_sha256":digest(path),"draw_sha256":draws.hexdigest(),"source_rows_consumed":dict(counts),
               "first_token_counts":dict(first),"scene_visits":dict(seen),"targeted_chat_draws":dict(targeted),
               "total_replay_rows_consumed":54*done,"scene_epochs":sum(seen.values())/len(sampler.scenes),
               "ordinary_six_capability_rows":dict.fromkeys(g.CAPS,8*done),**supplement.statistics()}
        g.save_json(Path(str(path)+".meta.json"),rec)
        return path,rec

    try:
        with (train_dir/"ordered-draws.bin").open("xb") as trace, (train_dir/"scene-draws.jsonl").open("x",encoding="utf8") as ids:
            for step in range(1,args.steps+1):
                if stop:
                    raise KeyboardInterrupt(f"signal {stop[0]}")
                picks, scenes, bonus = sample(rng,new,old,supp,supplement,chat,stream,args.scene_rows,step,g)
                optimizer.zero_grad(set_to_none=True)
                total = None
                for mb in g.microbatches(picks,16000,20000000):
                    mode = torch.autocast("cuda",dtype=torch.bfloat16) if args.device=="cuda" else nullcontext()
                    with mode:
                        loss = objective(torch,g,model,mb,args.device,tg.EOS,new[-1],targets,args.scene_rows,args.first_weight)
                    loss.backward()
                    total = loss.detach() if total is None else total + loss.detach()
                value = total.item()
                if not math.isfinite(value):
                    raise FloatingPointError(f"nonfinite loss at {step}")
                optimizer.step()
                done,last_loss = step,value
                raw = draw_bytes(picks,source_index)
                draws.update(raw)
                trace.write(raw)
                counts.update(ALL_SOURCES[source_index[src]] for src,idx in picks)
                first.update(targets[idx][2] for src,idx in picks if src is new[-1])
                selected = [s["scene"] for s in scenes]
                seen.update(selected)
                ids.write(json.dumps({"step":step,"scenes":selected},separators=(",",":"))+"\n")
                supplement.tally.update(k for k,i in bonus)
                if chat is not None:
                    targeted[chat.target_kind(step)] += 1
                if step==1 or step%args.log_every==0 or step==args.steps:
                    print(f"step={step} loss={value:.6f} elapsed={time.monotonic()-timer:.1f}s scenes={len(seen)}",flush=True)
                if step%args.save_every and step not in args.gates and step!=args.steps:
                    continue
                trace.flush(); ids.flush()
                path, rec = save("candidate.json" if step==args.steps else f"candidate.step{step}.json","snapshot")
                failures = on_snapshot(step,path,rec) if step in args.gates else []
                if failures or step==args.steps:
                    key = "stopped_at" if failures else "finished_at"
                    rec.update(status="gate-stopped" if failures else "finished",gate_failures=failures)
                    rec[key] = g.now()
                    g.save_json(Path(str(path)+".meta.json"),rec)
                    g.save_json(train_dir/"run.json",rec)
                    print(f"{key}={rec[key]} step={step} failures={failures}",flush=True)
                    return rec
    except BaseException as exc:
        record = {**meta,"status":"stopped" if isinstance(exc,KeyboardInterrupt) else "failed",
                  "steps_done":done,"stopped_at":g.now(),"final_loss":last_loss,"error":repr(exc),"draw_sha256":draws.hexdigest()}
        if done:
            path, snap = save(f"candidate.interrupted.step{done}.json","snapshot")
            record = {**snap, **record}
            g.save_json(Path(str(path)+".meta.json"),record)
        g.save_json(train_dir/"run.json",record)
        print(f"stopped_at={record['stopped_at']} step={done} error={exc!r}",flush=True)
        raise
    finally:
        for sig, handler in handlers.items():
            signal.signal(sig,handler)
