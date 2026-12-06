#!/usr/bin/env python3
"""Train one ordinary GPT checkpoint with exact per-update 60/40 replay and grouped new examples."""
import argparse
import array
import contextlib
from collections import Counter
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


def parse_replay_cap_weights(text):
    if not text:
        return {}
    weights = {}
    for item in text.split(","):
        name, sep, value = item.partition("=")
        name = name.strip()
        if not sep or name not in CAPS:
            raise ValueError(f"invalid replay capability weight: {item!r}")
        weight = float(value)
        if not math.isfinite(weight) or weight <= 0:
            raise ValueError(f"invalid replay capability weight: {item!r}")
        weights[name] = weight
    return weights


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
        self.cap_of = {}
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
                    self.cap_of[idx] = cap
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


class UnseenFirstSampler:
    """Shuffle each ungrouped source, consume rows once before reshuffling."""

    def __init__(self, corpus, rng):
        if any(group >= 0 for group in corpus.row_group):
            raise ValueError("unseen-first requires an ungrouped source")
        if len(corpus) < 2:
            raise ValueError("unseen-first requires at least two rows")
        self.corpus = corpus
        self.rng = rng
        self.pool = list(range(len(corpus)))
        rng.shuffle(self.pool)

    def pair(self):
        if len(self.pool) < 2:
            self.pool.extend(range(len(self.corpus)))
            self.rng.shuffle(self.pool)
        return [self.pool.pop(), self.pool.pop()]


def quota_counts(updates, pairs, simple_pairs):
    """Return exact [simple, mixed] pair counts for every update."""
    if not 0 <= simple_pairs <= updates * pairs:
        raise ValueError("invalid simple pair quota")
    base, remainder = divmod(simple_pairs, updates)
    return [[base + (1 if step < remainder else 0),
             pairs - base - (1 if step < remainder else 0)]
            for step in range(updates)]


def quota_counts_multi(updates, pairs, totals, rng):
    """Shuffle exact source slots into updates; preserve every source total."""
    if len(totals) < 2 or any(total < 0 for total in totals) or sum(totals) != updates * pairs:
        raise ValueError("source totals must be nonnegative and sum to pairs*updates")
    slots = [source for source, total in enumerate(totals) for _ in range(total)]
    rng.shuffle(slots)
    schedule = []
    for step in range(updates):
        counts = [0] * len(totals)
        for source in slots[step * pairs:(step + 1) * pairs]:
            counts[source] += 1
        schedule.append(counts)
    return schedule


def sample_update(rng, new_sources, weights, replay, batch, source_samplers=None,
                  pair_counts=None):
    if batch <= 0 or batch % 30:
        raise ValueError("batch must be a positive multiple of 30")
    pairs = (batch*3//5)//2
    if pair_counts is None:
        picks = rng.choices(range(len(new_sources)), weights=weights, k=pairs)
    else:
        if len(pair_counts) != len(new_sources) or sum(pair_counts) != pairs:
            raise ValueError("pair_counts must match sources and pair budget")
        picks = [source_idx for source_idx, n in enumerate(pair_counts) for _ in range(n)]
    samples = []
    counts = [0] * len(new_sources)
    for source_idx in picks:
        source = new_sources[source_idx]
        pair = (source_samplers[source_idx].pair() if source_samplers is not None
                else source.pair(rng))
        samples.extend((source, i) for i in pair)
        counts[source_idx] += 2
    for cap in CAPS:
        samples.extend((replay, rng.choice(replay.by_cap[cap])) for _ in range(batch//15))
    return samples, counts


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


def loss_sum_rows(torch, model, samples, device, eos):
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
    weighted = token_losses * weights
    row_index = valid.nonzero(as_tuple=False)[:, 0]
    row_losses = torch.zeros(len(samples), device=device).index_add_(0, row_index, weighted)
    return row_losses


def loss_sum(torch, model, samples, device, eos):
    return loss_sum_rows(torch, model, samples, device, eos).sum()


def main(extension=None):
    ap = argparse.ArgumentParser(description=__doc__)
    for opt in ("init", "persona", "replay", "out-dir"):
        ap.add_argument("--"+opt, type=Path, required=True)
    ap.add_argument("--tools", type=Path, default=Path(__file__).resolve().parents[1]/"tools")
    ap.add_argument("--new", type=Path, action="append", required=True)
    ap.add_argument("--weights", help="comma-separated source weights, one per --new (default equal)")
    ap.add_argument("--sampler", choices=("replacement", "unseen-first"), default="replacement")
    ap.add_argument("--source-pair-counts",
                    help="two-source total pair counts, e.g. 1300,8690")
    ap.add_argument("--replay-cap-weights",
                    help="comma-separated capability weights, e.g. chat=2,cot=2")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--batch", type=int, default=60)
    ap.add_argument("--steps", type=int, required=True)
    ap.add_argument("--lr", type=float, default=0.0001)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-seq", type=int, default=0)
    ap.add_argument("--token-budget", type=int, default=16000)
    ap.add_argument("--attention-budget", type=int, default=20000000)
    ap.add_argument("--log-every", type=int, default=250)
    ap.add_argument("--save-every", type=int, default=2000)
    ap.add_argument("--cpu-threads", type=int)
    if extension is not None:
        extension.add_arguments(ap)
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
    try:
        replay_cap_weights = parse_replay_cap_weights(args.replay_cap_weights)
    except ValueError as exc:
        ap.error(str(exc))
    objective = extension.create(args, ap) if extension is not None else None
    if objective is not None and replay_cap_weights:
        ap.error("--replay-cap-weights requires the standard trainer objective")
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
            "lr":args.lr, "seed":args.seed, "new_fraction":0.6, "replay_fraction":0.4,
            "replay_excluded_capabilities":[], "replay_rows_per_cap_per_update":args.batch//15,
            "replay_cap_weights":replay_cap_weights,
            "optimizer":"Adam; new state", "loss":"mean of per-assistant-row token means",
            "log_every":args.log_every, "save_every":args.save_every, "device":args.device,
            "amp":args.amp, "token_budget":args.token_budget, "attention_budget":args.attention_budget,
            "torch_version":torch.__version__, "numpy_version":np.__version__}
    if extension is not None:
        meta.update(extension.configuration(args))
    stop_signal = None
    def request_stop(signum, frame):
        nonlocal stop_signal
        stop_signal = signum
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    try:
        freeze = {"init":args.init,"persona":args.persona,"replay":args.replay,"trainer":Path(__file__),
                  "torch_gpt":Path(tg.__file__),"torch_train":Path(training.__file__)}
        freeze.update({f"new{i}":p for i,p in enumerate(args.new)})
        if extension is not None:
            freeze.update(extension.source_files())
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
            corpus = objective.corpus if objective else Corpus
            new.append(corpus(p,enc,prefix,training.encode_row,max_seq))
            print(f"encoded={p} rows={len(new[-1])}", flush=True)
        old = Corpus(args.replay,enc,prefix,training.encode_row,max_seq,replay=True)
        print(f"encoded={args.replay} rows={len(old)}", flush=True)
        meta.update(max_seq=max_seq, new_rows=[len(s) for s in new], source_weights=weights,
                    sampler=args.sampler, source_pair_counts=args.source_pair_counts,
                    replay_rows=len(old), replay_counts={c:len(old.by_cap[c]) for c in CAPS},
                    checkpoint_config=cfg)
        pair_schedule = None
        if args.source_pair_counts:
            totals = [int(x) for x in args.source_pair_counts.split(",")]
            pairs_per_update = (args.batch*3//5)//2
            if (len(totals) != len(new)
                    or sum(totals) != pairs_per_update * args.steps):
                ap.error("--source-pair-counts must have one total per source summing to pairs*steps")
            pair_schedule = quota_counts_multi(args.steps, pairs_per_update, totals, rng)
        source_samplers = None
        if args.sampler == "unseen-first":
            source_samplers = [UnseenFirstSampler(source, rng) for source in new]
        model = tg.GPT(cfg).to(args.device)
        model.load_flat(flat)
        del flat
        if objective is not None:
            meta.update(objective.prepare(model, new))
        model.train()
        opt = torch.optim.Adam(model.parameters(), lr=args.lr, betas=(0.9,0.999), eps=1e-8)
        timer, loss_acc, interval = time.monotonic(), 0., 0
        consumed = [0]*len(new)
        new_seen_counts = Counter()
        new_index = {id(source): k for k, source in enumerate(new)}
        loss_by_source_sum, loss_by_source_count = Counter(), Counter()
        loss_by_cap_sum, loss_by_cap_count = Counter(), Counter()

        def averages(sums, counts):
            return {k: sums[k]/counts[k] for k in sorted(sums) if counts[k]}

        def snapshot(filename):
            nonlocal last_saved_step
            path = args.out_dir/filename
            tmp = path.with_name(path.name+".partial")
            tg.write_checkpoint(str(tmp),cfg,vocab,model.flat())
            tmp.replace(path)
            unique_by_source = [sum(1 for key in new_seen_counts if key.startswith(f"{k}:"))
                                for k in range(len(new))]
            record = dict(meta, steps_done=n_done, final_loss=last_loss, selected_at=now(),
                          checkpoint_sha256=sha(path), new_rows_consumed=list(consumed),
                          source_count=len(new), new_seen_counts=dict(sorted(new_seen_counts.items())),
                          new_unique_ids=sorted(new_seen_counts),
                          new_unseen_ratio=[(len(s)-u)/len(s) for s,u in zip(new, unique_by_source)],
                          loss_by_source=averages(loss_by_source_sum, loss_by_source_count),
                          loss_by_capability=averages(loss_by_cap_sum, loss_by_cap_count),
                          effective_new_epochs=[n/len(s) for n,s in zip(consumed,new)],
                          effective_replay_epochs_by_cap={c:n_done*(args.batch//15)/len(old.by_cap[c]) for c in CAPS})
            if objective is not None:
                record.update(objective.statistics())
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
            selected, counts = sample_update(
                rng,new,weights,old,args.batch,source_samplers,
                pair_schedule[step-1] if pair_schedule else None)
            for source, i in selected:
                if source is not old:
                    new_seen_counts[f"{new_index[id(source)]}:{i}"] += 1
            opt.zero_grad(set_to_none=True)
            step_total = None
            row_loss_parts = []
            for mb in microbatches(selected,args.token_budget,args.attention_budget):
                ctx = torch.autocast("cuda",dtype=torch.bfloat16) if args.amp else contextlib.nullcontext()
                with ctx:
                    if objective is None:
                        row_losses = loss_sum_rows(torch,model,mb,args.device,tg.EOS)
                        if replay_cap_weights:
                            row_weights = [
                                replay_cap_weights.get(source.cap_of.get(i), 1.0)
                                if source is old else 1.0
                                for source, i in mb
                            ]
                            row_weights = torch.tensor(row_weights, device=row_losses.device)
                            loss = (row_losses * row_weights).sum()/args.batch
                        else:
                            loss = row_losses.sum()/args.batch
                        row_loss_parts.append((mb, row_losses.detach()))
                    else:
                        loss = objective.loss_sum(torch,model,mb,args.device,tg.EOS)/args.batch
                loss.backward()
                step_total = loss.detach() if step_total is None else step_total + loss.detach()
            for mb, row_losses in row_loss_parts:
                for (source, i), value in zip(mb, row_losses.tolist()):
                    if source is old:
                        source_label = "replay"
                        cap_label = source.cap_of.get(i, "unknown")
                    else:
                        source_label = f"new{new_index[id(source)]}"
                        cap_label = "new"
                    loss_by_source_sum[source_label] += value
                    loss_by_source_count[source_label] += 1
                    loss_by_cap_sum[cap_label] += value
                    loss_by_cap_count[cap_label] += 1
            step_loss = step_total.item()
            if not math.isfinite(step_loss):
                raise FloatingPointError(f"nonfinite loss at step {step}")
            opt.step()
            n_done, last_loss = step, step_loss
            consumed = [a+b for a,b in zip(consumed,counts)]
            loss_acc += step_loss
            interval += 1
            if step == 1 or step % args.log_every == 0 or step == args.steps:
                print(f"step={step} loss={loss_acc/interval:.6f} elapsed={time.monotonic()-timer:.1f}s "
                      f"rows={args.batch} new={args.batch*3//5} replay={args.batch*2//5}",flush=True)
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

