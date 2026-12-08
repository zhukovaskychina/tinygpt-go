#!/usr/bin/env python3
"""A trainer fork with 66 paired new rows, 48 six-capability replay rows and six stratified tool rows."""
import argparse
import array
from collections import Counter, defaultdict
import contextlib
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import random
import signal
import sys
import time
import traceback

CAPS = ("math", "reasoning", "chat", "essay", "tools", "cot")
TOOL_FAMILIES = ("math-follow","math-three","weather-follow","city-choice","temperature","other-tool")


class SupplementSampler:
    """Draw one trajectory per family; shuffled cycles cover each eligible cell and each trajectory."""
    def __init__(self, path, seed):
        self.rng = random.Random(f"{seed}/supplement")
        self.cells = defaultdict(list)
        self.rows = defaultdict(list)
        self.cell_bags = defaultdict(list)
        self.row_bags = defaultdict(list)
        self.tally = Counter()
        with path.open("rb") as f:
            for i,line in enumerate(f):
                r = json.loads(line)
                family,cell = r["tool_family"],r["tool_cell"]
                if r["capability"] != "tools" or family not in TOOL_FAMILIES:
                    raise ValueError("invalid supplementary tool family")
                key = family,cell
                if key not in self.rows:
                    self.cells[family].append(key)
                self.rows[key].append(i)
        if set(self.cells) != set(TOOL_FAMILIES):
            raise ValueError("missing supplementary tool family")

    def take(self, key, bags, options):
        bag = bags[key]
        if not bag:
            bag.extend(options[key])
            self.rng.shuffle(bag)
        return bag.pop()

    def draw(self):
        keys=[self.take(f,self.cell_bags,self.cells) for f in TOOL_FAMILIES]
        return [(k,self.take(k,self.row_bags,self.rows)) for k in keys]

    def statistics(self):
        return {"supplement_rows_consumed_by_cell":{"/".join(k):self.tally[k] for k in self.rows},
                "supplement_epochs_by_cell":{"/".join(k):self.tally[k]/len(v) for k,v in self.rows.items()}}


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def save_json(path, data):
    tmp = path.with_name(path.name + ".partial")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


class Corpus:
    def __init__(self, path, encoder, prefix, encode_row, max_seq, replay=False):
        self.path = path
        self.ids = array.array("I")
        self.mask = bytearray()
        self.offsets = array.array("Q", [0])
        self.members = []
        self.row_group = array.array("i")
        self.singletons = []
        self.by_cap = {c: [] for c in CAPS}
        groups = {}
        with path.open(encoding="utf-8") as f:
            for line_no, line in enumerate(f, 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                messages = row["messages"]
                if not messages or len(messages) % 2 or any(m["role"] != ("assistant" if i % 2 else "user")
                                                            for i,m in enumerate(messages)):
                    raise ValueError(f"{path}:{line_no}: invalid user/assistant dialogue")
                try:
                    ids, mask = encode_row(row, encoder, prefix)
                except KeyError as exc:
                    raise ValueError(f"{path}:{line_no}: character absent from checkpoint: {exc}") from exc
                if len(ids) > max_seq:
                    raise ValueError(f"{path}:{line_no}: {len(ids)} tokens exceeds limit {max_seq}")
                if not any(mask[1:]):
                    raise ValueError(f"{path}:{line_no}: empty loss mask")
                idx = len(self.offsets) - 1
                self.ids.extend(ids)
                self.mask.extend(mask)
                self.offsets.append(len(self.ids))
                if replay:
                    cap = row.get("capability")
                    if cap not in self.by_cap:
                        raise ValueError(f"{path}:{line_no}: invalid replay capability {cap!r}")
                    self.by_cap[cap].append(idx)
                else:
                    group = row.get("counterfactual_group") or row.get("group")
                    if group is None:
                        self.row_group.append(-1)
                        self.singletons.append(idx)
                        continue
                    if group not in groups:
                        groups[group] = len(self.members)
                        self.members.append([])
                    g = groups[group]
                    self.members[g].append(idx)
                    self.row_group.append(g)
        if len(self) == 0:
            raise ValueError(f"{path}: empty corpus")
        if replay:
            if any(not rows for rows in self.by_cap.values()):
                raise ValueError(f"{path}: missing replay capability")
        else:
            for members in self.members:
                if len(members) == 1:
                    self.singletons.extend(members)

    def __len__(self):
        return len(self.offsets)-1

    def length(self, i):
        return self.offsets[i + 1] - self.offsets[i]

    def pair(self, rng):
        # Uniform anchor gives row-uniform sampling even when scene sizes differ.
        i = rng.randrange(len(self))
        g = self.row_group[i]
        members = self.members[g] if g >= 0 else ()
        if len(members) < 2:
            j = rng.choice(self.singletons)
        else:
            j = rng.choice(members)
            while j == i:
                j = rng.choice(members)
        return [i, j]


def sample_update(rng, new_sources, weights, replay, supplement, sampler, *, chat_plan=None, step=None):
    samples = []
    counts = [0] * len(new_sources)
    for source_idx in rng.choices(range(len(new_sources)), weights=weights, k=33):
        source = new_sources[source_idx]
        samples.extend((source, i) for i in source.pair(rng))
        counts[source_idx] += 2
    for cap in CAPS:
        if cap == "chat" and chat_plan is not None:
            samples.extend((replay, i) for i in chat_plan.draw(step, rng))
        else:
            samples.extend((replay, rng.choice(replay.by_cap[cap])) for _ in range(8))
    bonus=sampler.draw()
    samples.extend((supplement,idx) for key,idx in bonus)
    if (sum(counts)!=66 or len(samples)!=120 or
            [key[0] for key,idx in bonus]!=list(TOOL_FAMILIES)):
        raise ValueError("per-update course/replay/tool budget violated")
    return samples, counts, bonus


def microbatches(samples, token_budget, attention_budget):
    # Selection is already complete. Splitting here changes padding and memory, never row inclusion.
    current = []
    for sample in sorted(samples, key=lambda x: x[0].length(x[1])):
        size = sample[0].length(sample[1])
        if current and ((len(current)+1)*size > token_budget or (len(current)+1)*size**2 > attention_budget):
            yield current
            current = []
        current.append(sample)
    if current:
        yield current


def loss_sum(torch, model, samples, device, eos):
    import numpy as np
    import torch.nn.functional as F
    span = max(c.length(i) for c, i in samples)
    ids = np.full((len(samples), span), eos, dtype=np.int64)
    mask = np.zeros((len(samples), span), dtype=np.bool_)
    for j, (source, i) in enumerate(samples):
        length, start = source.length(i), source.offsets[i]
        ids[j, :length] = np.frombuffer(source.ids, dtype=np.uint32, count=length, offset=start*4)
        mask[j, :length] = np.frombuffer(source.mask, dtype=np.uint8, count=length, offset=start)
    token_ids = torch.from_numpy(ids).to(device)
    valid = torch.from_numpy(mask).to(device)[:, 1:]
    logits = model(token_ids[:, :-1])
    gold = token_ids[:, 1:][valid]
    token_losses = F.cross_entropy(logits[valid].float(), gold, reduction="none")
    inverse_lengths = valid.sum(dim=1).float().reciprocal()
    weights = inverse_lengths[:,None].expand_as(valid)[valid]
    return (token_losses * weights).sum()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for opt in ("init", "persona", "replay", "tool-supplement", "out-dir"):
        ap.add_argument("--"+opt, type=Path, required=True)
    ap.add_argument("--tools", type=Path, default=Path(__file__).resolve().parents[1]/"tools")
    ap.add_argument("--new", type=Path, action="append", required=True)
    ap.add_argument("--weights", help="comma-separated source weights, one per --new (default equal)")
    ap.add_argument("--chat-replay-plan", type=Path,
                    help="frozen training-only seven general plus one targeted chat sampling plan")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--batch", type=int, choices=[120], default=120)
    ap.add_argument("--steps", type=int, required=True)
    ap.add_argument("--lr", type=float, default=0.0001)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-seq", type=int, default=0)
    ap.add_argument("--token-budget", type=int, default=16000)
    ap.add_argument("--attention-budget", type=int, default=20000000)
    ap.add_argument("--log-every", type=int, default=250)
    ap.add_argument("--save-every", type=int, default=2000)
    ap.add_argument("--cpu-threads", type=int)
    args = ap.parse_args()
    if min(args.batch,args.steps,args.token_budget,args.attention_budget,args.log_every,args.save_every) < 1 or args.batch%30:
        ap.error("budgets must be positive, batch must be a multiple of 30")
    if args.log_every > 500 or args.max_seq < 0 or not math.isfinite(args.lr) or args.lr <= 0:
        ap.error("invalid log interval, max sequence length or learning rate")
    if args.amp and not args.device.startswith("cuda"):
        ap.error("--amp requires CUDA bf16")
    weights = [float(x) for x in args.weights.split(",")] if args.weights else [1.]*len(args.new)
    if len(weights) != len(args.new) or any(not math.isfinite(x) or x <= 0 for x in weights):
        ap.error("each --new source needs one positive finite weight")
    args.out_dir.mkdir(parents=True, exist_ok=False)
    started = now()
    print(f"started_at={started} init={args.init} replay={args.replay} out={args.out_dir}",flush=True)
    sys.path.insert(0, str(args.tools))
    import numpy as np
    import torch
    import torch_gpt as tg
    import torch_train as training
    n_done, last_loss, last_saved_step = 0, None, 0
    meta = {"deployment":False, "started_at":started, "steps":args.steps, "batch":args.batch,
            "lr":args.lr, "seed":args.seed, "new_fraction":0.55, "replay_fraction":0.45,
            "six_capability_replay_fraction":0.40, "supplement_fraction":0.05,
            "supplement_rows_per_update":6, "total_tool_rows_per_update":14,
            "per_update":{"new":66,"six_capability_replay":48,"tool_supplement":6},
            "supplement_rng_seed":f"{args.seed}/supplement", "six_capability_rng_seed":args.seed,
            "replay_excluded_capabilities":[], "replay_rows_per_cap_per_update":args.batch//15,
            "optimizer":"Adam; new state", "loss":"mean of per-assistant-row token means",
            "log_every":args.log_every, "save_every":args.save_every, "device":args.device,
            "amp":args.amp, "token_budget":args.token_budget, "attention_budget":args.attention_budget,
            "torch_version":torch.__version__, "numpy_version":np.__version__}
    stop_signal = None
    def request_stop(signum, frame):
        nonlocal stop_signal
        stop_signal = signum
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    try:
        freeze = {"init":args.init,"persona":args.persona,"replay":args.replay,"tool_supplement":args.tool_supplement,"trainer":Path(__file__),
                  "torch_gpt":Path(tg.__file__),"torch_train":Path(training.__file__)}
        if args.chat_replay_plan:
            import chat_arithmetic_replay_plan as chat_sampling
            freeze.update(chat_plan_lock=args.chat_replay_plan/"lock.json",
                          chat_indices=args.chat_replay_plan/"indices.json",
                          chat_sampler=Path(chat_sampling.__file__))
        freeze.update({f"new{i}":p for i,p in enumerate(args.new)})
        meta["inputs"] = {k:{"path":str(p),"sha256":sha(p)} for k,p in freeze.items()}
        save_json(args.out_dir/"inputs.json", meta)
        if args.cpu_threads:
            torch.set_num_threads(args.cpu_threads)
        torch.manual_seed(args.seed)
        rng = random.Random(args.seed)
        cfg, vocab, flat = tg.read_checkpoint(args.init)
        if cfg["vocab_size"] != len(vocab) + 2:
            raise ValueError("expected a character checkpoint without byte fallback")
        enc = tg.Encoder(vocab)
        prefix = training.PREFIX.format(**json.loads(args.persona.read_text(encoding="utf-8")))
        max_seq = min(cfg["context"], args.max_seq or cfg["context"])
        new = []
        for p in args.new:
            if stop_signal is not None:
                raise KeyboardInterrupt(f"signal {stop_signal}")
            new.append(Corpus(p,enc,prefix,training.encode_row,max_seq))
            print(f"encoded={p} rows={len(new[-1])}", flush=True)
        old = Corpus(args.replay,enc,prefix,training.encode_row,max_seq,replay=True)
        chat_plan = None
        if args.chat_replay_plan:
            chat_plan = chat_sampling.ChatReplayPlan(args.chat_replay_plan, args.replay, args.seed, old.by_cap["chat"])
            meta["chat_sampling"] = "seven uniform, one targeted; history/history/correction"
        supplement = Corpus(args.tool_supplement,enc,prefix,training.encode_row,max_seq)
        sampler=SupplementSampler(args.tool_supplement,args.seed)
        print(f"encoded={args.replay} rows={len(old)}", flush=True)
        meta.update(max_seq=max_seq, new_rows=[len(s) for s in new], source_weights=weights,
                    supplement_rows=len(supplement),supplement_cells={f:len(sampler.cells[f]) for f in TOOL_FAMILIES},
                    replay_rows=len(old), replay_counts={c:len(old.by_cap[c]) for c in CAPS},
                    checkpoint_config=cfg)
        model = tg.GPT(cfg).to(args.device)
        model.load_flat(flat)
        del flat
        model.train()
        opt = torch.optim.Adam(model.parameters(), lr=args.lr, betas=(0.9,0.999), eps=1e-8)
        timer, loss_acc, interval = time.monotonic(), 0., 0
        consumed = [0]*len(new)
        targeted_chat = Counter()
        def snapshot(filename):
            nonlocal last_saved_step
            path = args.out_dir/filename
            tmp = path.with_name(path.name+".partial")
            tg.write_checkpoint(str(tmp),cfg,vocab,model.flat())
            tmp.replace(path)
            record = dict(meta, steps_done=n_done, final_loss=last_loss, selected_at=now(),
                          checkpoint_sha256=sha(path), new_rows_consumed=list(consumed),
                          effective_new_epochs=[n/len(s) for n,s in zip(consumed,new)],
                          effective_replay_epochs_by_cap={c:n_done*8/len(old.by_cap[c]) for c in CAPS},
                          supplement_rows_consumed=sum(sampler.tally.values()),
                          effective_supplement_epochs=sum(sampler.tally.values())/len(supplement),
                          total_replay_rows_consumed=n_done*48+sum(sampler.tally.values()),
                          total_tool_rows_consumed=n_done*8+sum(sampler.tally.values()),
                          **sampler.statistics())
            if sum(consumed)!=66*n_done or sum(sampler.tally.values())!=6*n_done:
                raise ValueError("checkpoint exposure disagrees with successful optimizer updates")
            if chat_plan:
                if sum(targeted_chat.values()) != n_done:
                    raise ValueError("targeted chat count disagrees with optimizer steps")
                record["targeted_chat_draws"] = dict(targeted_chat)
            save_json(path.with_name(path.name+".meta.json"), record)
            last_saved_step = n_done
            return record
        for step in range(1,args.steps+1):
            if stop_signal is not None:
                if n_done and last_saved_step != n_done:
                    record = snapshot(f"candidate.stopped.step{n_done}.json")
                    record.update(stopped_at=now(),status="stopped")
                    save_json(args.out_dir/f"candidate.stopped.step{n_done}.json.meta.json",record)
                raise KeyboardInterrupt(f"signal {stop_signal}")
            selected, counts, bonus = sample_update(rng,new,weights,old,supplement,sampler,
                                                    chat_plan=chat_plan,step=step)
            opt.zero_grad(set_to_none=True)
            step_total = None
            for mb in microbatches(selected,args.token_budget,args.attention_budget):
                ctx = torch.autocast("cuda",dtype=torch.bfloat16) if args.amp else contextlib.nullcontext()
                with ctx:
                    loss = loss_sum(torch,model,mb,args.device,tg.EOS)/args.batch
                loss.backward()
                step_total = loss.detach() if step_total is None else step_total + loss.detach()
            step_loss = step_total.item()
            if not math.isfinite(step_loss):
                raise FloatingPointError(f"nonfinite loss at step {step}")
            opt.step()
            n_done, last_loss = step, step_loss
            if chat_plan:
                targeted_chat[chat_plan.target_kind(step)] += 1
            sampler.tally.update(key for key,idx in bonus)
            consumed = [a+b for a,b in zip(consumed,counts)]
            loss_acc += step_loss
            interval += 1
            if step == 1 or step % args.log_every == 0 or step == args.steps:
                print(f"step={step} loss={loss_acc/interval:.6f} elapsed={time.monotonic()-timer:.1f}s "
                      f"rows={args.batch} new=66 replay=54 six_caps=48 tool_supplement=6 total_tools=14",flush=True)
                loss_acc, interval = 0., 0
            if step % args.save_every == 0 and step != args.steps:
                snapshot(f"candidate.step{step}.json")
        final = snapshot("candidate.json")
        final.update(finished_at=now(),status="finished")
        save_json(args.out_dir/"candidate.json.meta.json",final)
        save_json(args.out_dir/"run.json",final)
        print(f"finished_at={final['finished_at']}",flush=True)
    except BaseException as exc:
        finished = now()
        record = dict(meta,status="stopped" if isinstance(exc,KeyboardInterrupt) else "failed",
                      stopped_at=finished,steps_done=n_done,last_saved_step=last_saved_step,
                      final_loss=last_loss,error=repr(exc))
        save_json(args.out_dir/"run.json",record)
        traceback.print_exc()
        print(f"status={record['status']} steps_done={n_done}",flush=True)
        print(f"finished_at={finished}",flush=True)
        raise SystemExit(130 if isinstance(exc,KeyboardInterrupt) else 1)


if __name__ == "__main__":
    main()

