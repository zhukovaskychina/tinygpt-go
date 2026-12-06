#!/usr/bin/env python3
"""Bounded 60/40 units/replay training, using the unchanged tools/torch_gpt GPT.

Example: python -u scripts/train_units_contract.py --tools tools --init INIT.json
 --persona PERSONA.json --new units.jsonl --replay replay.jsonl --out-dir NEW_DIR --amp
Verify independently first with --verify-only --reference-trainer OLD.py --out-dir NEW_PROOF.
"""
import argparse
import array
from collections import Counter
import contextlib
from datetime import datetime
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import random
import signal
import struct
import sys
import time
import traceback

CAPS = ("math", "reasoning", "chat", "essay", "tools", "cot")
BASE_QUOTAS = dict(new=144, math=16, reasoning=20, chat=20, essay=4, tools=20, cot=16)
# Fixed before comparison, not fitted to the observed differences. bf16 permits rounding
# from changing GEMM batch shapes; CPU checks retain the much tighter FP32 gate.
TOLERANCES = {"fp32": {"loss": (2e-6, 2e-6), "gradient": (2e-6, 2e-5),
                       "parameter": (2e-6, 2e-5)},
              "bf16": {"loss": (0.02, 0.01), "gradient": (0.02, 0.1),
                       "parameter": (5e-4, 0.02)}}


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def save_json(path, payload):
    tmp = path.with_name(path.name + ".partial")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def quotas(batch):
    if batch <= 0 or batch % 240:
        raise ValueError("batch must be a positive multiple of 240")
    return {name: count * (batch // 240) for name, count in BASE_QUOTAS.items()}


def source_loss_weights(batch, balance_replay_loss=False):
    """Keep selection fixed; optionally restore equal six-capability loss mass."""
    counts = quotas(batch)
    return {name: ((batch / 15) / count if balance_replay_loss and name != "new" else 1.0)
            for name, count in counts.items()}


def sample_loss_weights(samples, weights):
    return [weights["new" if source.cap_index[i] == 255 else CAPS[source.cap_index[i]]]
            for source, i in samples]


def weighted_rows_sum(torch, row_losses, samples, device, weights):
    # One small host lookup/transfer per already selected microbatch. Apply after
    # each row's token mean; do not rebalance tokens, resample, or renormalize.
    row_weights = torch.tensor(sample_loss_weights(samples, weights), dtype=torch.float32, device=device)
    return (row_losses * row_weights).sum()


def check_inventory(inventory, batch, steps):
    if steps < 1:
        raise ValueError("steps must be positive")
    for name, count in quotas(batch).items():
        available = inventory.get(name, 0)
        if available < 1 or count * steps > 2 * available:
            raise ValueError(f"{name}: needs {count * steps} selections, inventory={available}; exceeds exposure cap 2")


class CycleSampler:
    """Independent seeded shuffled passes, hard maximum two selections per row."""
    def __init__(self, members, seed):
        self.members = array.array("I", members)
        if not self.members:
            raise ValueError("empty sampler")
        self.order = list(range(len(self.members)))
        self.rng = random.Random(seed)
        self.rng.shuffle(self.order)
        self.cursor = 0
        self.cycle = 1
        self.counts = bytearray(len(self.members))
        self.selected = 0
        self.digest = hashlib.sha256()
        self.preview = []

    def take(self, n):
        if n < 0 or self.selected + n > len(self.members) * 2:
            raise ValueError("selection would exceed per-row exposure cap 2")
        selected = []
        for _ in range(n):
            if self.cursor == len(self.order):
                self.rng.shuffle(self.order)
                self.cursor = 0
                self.cycle += 1
            local = self.order[self.cursor]
            self.cursor += 1
            self.counts[local] += 1
            row = self.members[local]
            selected.append(row)
            if len(self.preview) < 32:
                self.preview.append(row)
        self.selected += n
        self.digest.update(b"".join(struct.pack("<I", i) for i in selected))
        return selected

    def statistics(self):
        distribution = Counter(self.counts)
        return {"inventory": len(self.members), "selected_rows": self.selected,
                "unique_rows_seen": len(self.members) - distribution.get(0, 0),
                "max_exposure": max(self.counts), "effective_epochs": self.selected / len(self.members),
                "exposure_distribution": {str(k): v for k, v in sorted(distribution.items())},
                "exposure_sha256": hashlib.sha256(self.counts).hexdigest(),
                "membership_sha256": hashlib.sha256(self.members.tobytes()).hexdigest(),
                "ordered_selection_sha256": self.digest.hexdigest(), "ordered_preview": self.preview[:]}


class Corpus:
    """One encoding pass; contiguous compact arrays, no retained JSON row objects."""
    def __init__(self, path, encoder, prefix, encode_row, max_seq, replay=False):
        self.ids = array.array("I")
        self.mask = bytearray()
        self.offsets = array.array("Q", [0])
        self.supervised = array.array("I")
        self.loss_offsets = array.array("Q", [0])
        self.loss_positions = array.array("I")
        self.loss_targets = array.array("I")
        self.by_cap = {name: array.array("I") for name in CAPS}
        self.cap_index = bytearray()  # 255=new; 0..5 correspond exactly to CAPS.
        self.content_tokens = 0
        with Path(path).open(encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                messages = row.get("messages", [])
                if not messages or len(messages) % 2 or any(
                        m.get("role") != ("assistant" if i % 2 else "user") or
                        not isinstance(m.get("content"), str) for i, m in enumerate(messages)):
                    raise ValueError(f"{path}:{line_no}: invalid user/assistant dialogue")
                try:
                    ids, mask = encode_row(row, encoder, prefix)
                except KeyError as exc:
                    raise ValueError(f"{path}:{line_no}: OOV character {exc}") from exc
                count = sum(mask[1:])
                if len(ids) > max_seq or len(ids) < 2 or not count:
                    raise ValueError(f"{path}:{line_no}: invalid length/loss mask; tokens={len(ids)}, limit={max_seq}")
                idx = len(self)
                if replay:
                    cap = row.get("capability")
                    if cap not in self.by_cap:
                        raise ValueError(f"{path}:{line_no}: invalid capability {cap!r}")
                    self.by_cap[cap].append(idx)
                    self.cap_index.append(CAPS.index(cap))
                else:
                    self.cap_index.append(255)
                self.ids.extend(ids)
                self.mask.extend(mask)
                self.offsets.append(len(self.ids))
                self.supervised.append(count)
                positions = [i - 1 for i in range(1, len(ids)) if mask[i]]
                self.loss_positions.extend(positions)
                self.loss_targets.extend(ids[i + 1] for i in positions)
                self.loss_offsets.append(len(self.loss_positions))
                self.content_tokens += sum(len(m["content"]) for m in messages)
        if not len(self):
            raise ValueError(f"{path}: empty corpus")
        # Arrays no longer grow after exposing views.
        import numpy as np
        self.id_view = np.frombuffer(self.ids, dtype=np.uint32)
        self.mask_view = np.frombuffer(self.mask, dtype=np.uint8)
        self.loss_position_view = np.frombuffer(self.loss_positions, dtype=np.uint32)
        self.loss_target_view = np.frombuffer(self.loss_targets, dtype=np.uint32)

    def __len__(self):
        return len(self.offsets) - 1

    def length(self, index):
        return self.offsets[index + 1] - self.offsets[index]


def microbatches(samples, token_budget, attention_budget):
    """Sort only the already selected rows; padding never changes sample inclusion."""
    current = []
    for source, index in sorted(samples, key=lambda sample: sample[0].length(sample[1])):
        size = source.length(index)
        if size > token_budget or size * size > attention_budget:
            raise ValueError(f"row length {size} exceeds microbatch budget")
        if current and ((len(current) + 1) * size > token_budget or
                        (len(current) + 1) * size * size > attention_budget):
            yield current
            current = []
        current.append((source, index))
    if current:
        yield current


class BatchBuffers:
    """Reuse CPU staging storage; gather only supervised logits before FP32 CE.

    Transfers are deliberately blocking: CPU buffers may be reused immediately after
    backward. No asynchronous host overwrite race, padded-logit FP32 copy, GPU
    nonzero(), per-row .tolist(), or device synchronization for diagnostics.
    """
    def __init__(self):
        self.capacity = 0

    def loss_rows(self, torch, model, samples, device, eos):
        import numpy as np
        import torch.nn.functional as F
        span = max(source.length(i) for source, i in samples)
        n = len(samples)
        required = n * span
        if required > self.capacity:
            self.capacity = max(required, self.capacity * 2)
            self.ids = np.empty(self.capacity, dtype=np.int64)
            self.positions = np.empty(self.capacity, dtype=np.int64)
            self.targets = np.empty(self.capacity, dtype=np.int64)
            self.rows = np.empty(self.capacity, dtype=np.int64)
            self.weights = np.empty(self.capacity, dtype=np.float32)
        ids = self.ids[:required].reshape(n, span)
        ids.fill(eos)
        active = 0
        for row, (source, index) in enumerate(samples):
            start, length = source.offsets[index], source.length(index)
            ids[row, :length] = source.id_view[start:start + length]
            loss_start, loss_end = source.loss_offsets[index:index + 2]
            positions = source.loss_position_view[loss_start:loss_end]
            count = loss_end - loss_start
            end = active + count
            np.add(positions, row * (span - 1), out=self.positions[active:end])
            self.targets[active:end] = source.loss_target_view[loss_start:loss_end]
            self.rows[active:end] = row
            # Match the reference's FP32 reciprocal, including its rounding.
            self.weights[active:end] = np.float32(1) / np.float32(count)
            active = end
        token_ids = torch.from_numpy(ids).to(device)
        logits = model(token_ids[:, :-1])
        positions = torch.from_numpy(self.positions[:active]).to(device)
        gold = torch.from_numpy(self.targets[:active]).to(device)
        rows = torch.from_numpy(self.rows[:active]).to(device)
        weights = torch.from_numpy(self.weights[:active]).to(device)
        logits = logits.reshape(-1, logits.shape[-1]).index_select(0, positions).float()
        losses = F.cross_entropy(logits, gold, reduction="none") * weights
        return torch.zeros(n, device=device).index_add_(0, rows, losses)


def load_tools(path):
    sys.path.insert(0, str(Path(path).resolve()))
    import torch_gpt as tg
    import torch_train as training
    # Do not silently reuse a module from another tools path in an embedded process.
    for module in (tg, training):
        if Path(module.__file__).resolve().parent != Path(path).resolve():
            raise ValueError(f"already imported incompatible tools module: {module.__file__}")
    return tg, training


def adam(torch, model, lr, device):
    kwargs = dict(lr=lr, betas=(0.9, 0.999), eps=1e-8, weight_decay=0)
    if str(device).startswith("cuda"):
        try:
            return torch.optim.Adam(model.parameters(), fused=True, **kwargs), True
        except (TypeError, RuntimeError):
            pass
    return torch.optim.Adam(model.parameters(), **kwargs), False


def verify_equivalence(tools, reference_path, device="cpu", amp=False, balance_replay_loss=False):
    """No real checkpoint is read or mutated; compare three synthetic Adam updates."""
    import copy
    import numpy as np
    import torch
    tg, _ = load_tools(tools)
    spec = importlib.util.spec_from_file_location("units_reference_trainer", reference_path)
    reference = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reference)
    torch.manual_seed(314159)
    cfg = dict(dim=16, heads=4, layers=2, context=32, vocab_size=29, gelu=False)
    old = tg.GPT(cfg).to(device)
    new = copy.deepcopy(old)
    # Several lengths, assistant lengths, and two assistant spans exercise masking.
    source = object.__new__(Corpus)
    source.ids, source.mask = array.array("I"), bytearray()
    source.offsets, source.supervised = array.array("Q", [0]), array.array("I")
    source.loss_offsets = array.array("Q", [0])
    source.loss_positions, source.loss_targets = array.array("I"), array.array("I")
    source.cap_index = bytearray()
    rng = random.Random(123)
    lengths = (7, 12, 9, 15, 20, 8, 11) if balance_replay_loss else (7, 12, 9, 15, 20, 8)
    for row_index, length in enumerate(lengths):
        ids = [0] + [rng.randrange(2, 29) for _ in range(length - 2)] + [1]
        source.ids.extend(ids)
        mask = [0] * length
        for pos in (3, 4, length - 3, length - 2, length - 1):
            mask[pos] = 1
        source.mask.extend(mask)
        source.offsets.append(len(source.ids))
        source.supervised.append(sum(mask[1:]))
        positions = [i - 1 for i in range(1, length) if mask[i]]
        source.loss_positions.extend(positions)
        source.loss_targets.extend(ids[i + 1] for i in positions)
        source.loss_offsets.append(len(source.loss_positions))
        source.cap_index.append(255 if row_index == 0 else row_index - 1)
    source.id_view = np.frombuffer(source.ids, dtype=np.uint32)
    source.mask_view = np.frombuffer(source.mask, dtype=np.uint8)
    source.loss_position_view = np.frombuffer(source.loss_positions, dtype=np.uint32)
    source.loss_target_view = np.frombuffer(source.loss_targets, dtype=np.uint32)
    samples = [(source, i) for i in range(len(source))]
    weights = source_loss_weights(240, balance_replay_loss)
    opt_old = torch.optim.Adam(old.parameters(), lr=1e-4, betas=(0.9, 0.999), eps=1e-8)
    opt_new, fused = adam(torch, new, 1e-4, device)
    buffers = BatchBuffers()
    tolerances = TOLERANCES["bf16" if amp else "fp32"]
    report = dict(passed=True, device=device, amp=amp, tolerances=tolerances,
                  balance_replay_loss=balance_replay_loss, source_loss_weights=weights,
                  torch_version=torch.__version__, fused_adam=fused,
                  inputs={"reference": sha(reference_path), "trainer": sha(__file__),
                          "torch_gpt": sha(tg.__file__)}, updates=[])

    def compare(a, b, kind):
        atol, rtol = tolerances[kind]
        difference = (a - b).abs()
        valid = torch.all(difference <= atol + rtol * b.abs()).item()
        result = dict(passed=bool(valid), max_abs=float(difference.max().item()))
        report["passed"] &= bool(valid)
        return result

    for step in range(1, 4):
        opt_old.zero_grad(set_to_none=True)
        opt_new.zero_grad(set_to_none=True)
        ctx = lambda: torch.autocast("cuda", dtype=torch.bfloat16) if amp else contextlib.nullcontext()
        with ctx():
            old_rows = reference.loss_sum_rows(torch, old, samples, device, tg.EOS)
            if balance_replay_loss:
                # Independent reference lookup: fixed source order in this fixture
                # is new, then CAPS. Production lookup uses each corpus cap_index.
                reference_weights = torch.tensor([1.0, 1.0, 0.8, 0.8, 4.0, 0.8, 1.0], device=device)
                old_loss = (old_rows * reference_weights).sum() / len(samples)
            else:
                old_loss = old_rows.sum() / len(samples)
        old_loss.backward()
        new_loss = torch.zeros((), device=device)
        for mb in microbatches(samples, 40, 600):
            with ctx():
                new_rows = buffers.loss_rows(torch, new, mb, device, tg.EOS)
                part = (weighted_rows_sum(torch, new_rows, mb, device, weights)
                        if balance_replay_loss else new_rows.sum()) / len(samples)
            part.backward()
            new_loss += part.detach()
        record = dict(step=step, loss=compare(new_loss, old_loss.detach(), "loss"))
        new_grad = torch.cat([p.grad.flatten() if p.grad is not None else torch.zeros_like(p).flatten()
                              for p in new.parameters()])
        old_grad = torch.cat([p.grad.flatten() if p.grad is not None else torch.zeros_like(p).flatten()
                              for p in old.parameters()])
        record["gradient"] = compare(new_grad, old_grad, "gradient")
        opt_old.step()
        opt_new.step()
        record["parameter"] = compare(torch.cat([p.detach().flatten() for p in new.parameters()]),
                                       torch.cat([p.detach().flatten() for p in old.parameters()]), "parameter")
        report["updates"].append(record)
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tools", type=Path, default=Path(__file__).resolve().parents[1] / "tools")
    for name in ("init", "persona", "new", "replay", "out-dir", "reference-trainer"):
        ap.add_argument("--" + name, type=Path, required=name == "out-dir")
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--balance-replay-loss", action="store_true",
                    help="optional equal six-capability replay loss mass; preserves selected rows and total replay weight")
    ap.add_argument("--batch", type=int, default=240)
    ap.add_argument("--steps", type=int, default=2000)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-seq", type=int, default=0)
    ap.add_argument("--token-budget", type=int, default=16000)
    ap.add_argument("--attention-budget", type=int, default=20000000)
    ap.add_argument("--log-every", type=int, default=50)
    ap.add_argument("--save-every", type=int, default=500)
    ap.add_argument("--cpu-threads", type=int)
    ap.add_argument("--min-new-rows", type=int, default=288000)
    ap.add_argument("--min-content-tokens", type=int, default=40000000)
    args = ap.parse_args()
    try:
        counts = quotas(args.batch)
        weights = source_loss_weights(args.batch, args.balance_replay_loss)
    except ValueError as exc:
        ap.error(str(exc))
    if min(args.steps, args.token_budget, args.attention_budget, args.save_every, args.log_every) < 1:
        ap.error("steps and budgets must be positive")
    if args.log_every > 100 or args.save_every > 500 or args.max_seq < 0:
        ap.error("log-every must be <=100, save-every <=500, max-seq >=0")
    if not math.isfinite(args.lr) or args.lr <= 0 or min(args.min_new_rows, args.min_content_tokens) < 1:
        ap.error("learning rate and minimum inventories must be positive")
    if args.amp and not args.device.startswith("cuda"):
        ap.error("--amp requires CUDA bf16")
    if args.verify_only and not args.reference_trainer:
        ap.error("--verify-only requires --reference-trainer")
    if not args.verify_only and any(getattr(args, name) is None for name in ("init", "persona", "new", "replay")):
        ap.error("training requires --init, --persona, --new and --replay")
    args.out_dir.mkdir(parents=True, exist_ok=False)
    started = now()
    print(f"started_at={started} status=preflight out={args.out_dir}", flush=True)
    done, last_loss, saved_step = 0, None, 0
    stop_signal = None
    model = None
    completed_loss = None
    samplers = {}
    meta = dict(deployment=False, status="preflight", started_at=started, steps=args.steps,
                batch=args.batch, lr=args.lr, seed=args.seed, new_fraction=0.6, replay_fraction=0.4,
                replay_excluded_capabilities=[], per_update_quotas=counts, max_row_exposure=2,
                loss="mean of per-assistant-row token means; no auxiliary", gradient_clipping=False,
                optimizer="Adam; new state; betas=0.9,0.999; eps=1e-8; weight_decay=0",
                balance_replay_loss=args.balance_replay_loss, source_loss_weights=weights,
                loss_weight_formula="new=1; replay=(batch/15)/source_quota" if args.balance_replay_loss else "all rows=1",
                weighted_fractions={name: counts[name] * weights[name] / args.batch for name in counts},
                weighted_new_fraction=counts['new'] * weights['new'] / args.batch,
                weighted_replay_fraction=sum(counts[cap] * weights[cap] for cap in CAPS) / args.batch,
                amp=args.amp, device=args.device, token_budget=args.token_budget,
                attention_budget=args.attention_budget, log_every=args.log_every,
                save_every=args.save_every)
    def request_stop(signum, frame):
        nonlocal stop_signal
        stop_signal = signum
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    def exposure():
        return {name: sampler.statistics() for name, sampler in samplers.items()}

    def snapshot(filename):
        nonlocal saved_step, last_loss
        if completed_loss is not None:
            last_loss = float(completed_loss.item())
        path = args.out_dir / filename
        tmp = path.with_name(path.name + ".partial")
        tg.write_checkpoint(str(tmp), cfg, vocab, model.flat())
        tmp.replace(path)
        record = dict(meta, steps_done=done, final_loss=last_loss, selected_at=now(),
                      checkpoint_sha256=sha(path), exposure=exposure())
        save_json(path.with_name(path.name + ".meta.json"), record)
        saved_step = done
        return record

    try:
        import torch
        import numpy as np
        if args.cpu_threads:
            torch.set_num_threads(args.cpu_threads)
        if args.amp and not torch.cuda.is_bf16_supported():
            raise ValueError("CUDA device does not support bf16")
        tg, training = load_tools(args.tools)
        if args.verify_only:
            proof = verify_equivalence(args.tools, args.reference_trainer, args.device, args.amp, args.balance_replay_loss)
            proof.update(started_at=started, finished_at=now(), deployment=False)
            save_json(args.out_dir / "verification.json", proof)
            print(json.dumps(proof, ensure_ascii=False), flush=True)
            if not proof["passed"]:
                raise ArithmeticError("reference numerical equivalence failed")
            print(f"finished_at={proof['finished_at']}", flush=True)
            return
        freeze = dict(init=args.init, persona=args.persona, new=args.new, replay=args.replay,
                      trainer=Path(__file__), torch_gpt=Path(tg.__file__), torch_train=Path(training.__file__))
        meta["inputs"] = {name: dict(path=str(path), sha256=sha(path)) for name, path in freeze.items()}
        meta.update(torch_version=torch.__version__, numpy_version=np.__version__)
        meta.update(python_version=sys.version,
                    ordered_digest_encoding="concatenated little-endian uint32 corpus row indices, per source",
                    exposure_digest_encoding="one uint8 count per source member in original corpus order")
        save_json(args.out_dir / "inputs.json", meta)
        torch.manual_seed(args.seed)
        cfg, vocab, flat = tg.read_checkpoint(args.init)
        if cfg["vocab_size"] != len(vocab) + 2:
            raise ValueError("expected unchanged character vocabulary without byte fallback")
        enc = tg.Encoder(vocab)
        prefix = training.PREFIX.format(**json.loads(args.persona.read_text(encoding="utf-8")))
        max_seq = min(cfg["context"], args.max_seq or cfg["context"])
        new = Corpus(args.new, enc, prefix, training.encode_row, max_seq)
        print(f"encoded=new rows={len(new)} content_tokens={new.content_tokens}", flush=True)
        if stop_signal is not None:
            raise KeyboardInterrupt(f"signal {stop_signal}")
        replay = Corpus(args.replay, enc, prefix, training.encode_row, max_seq, replay=True)
        print(f"encoded=replay rows={len(replay)} content_tokens={replay.content_tokens}", flush=True)
        inventory = dict(new=len(new), **{cap: len(replay.by_cap[cap]) for cap in CAPS})
        check_inventory(inventory, args.batch, args.steps)
        if len(new) < args.min_new_rows:
            raise ValueError(f"new inventory {len(new)} < minimum {args.min_new_rows}")
        if new.content_tokens + replay.content_tokens < args.min_content_tokens:
            raise ValueError("combined unique-corpus content token inventory below minimum")
        # Fail before model allocation if any row can exceed execution budgets.
        for source in (new, replay):
            longest = max(source.length(i) for i in range(len(source)))
            if longest > args.token_budget or longest * longest > args.attention_budget:
                raise ValueError(f"max row length {longest} exceeds microbatch budget")
        sources = dict(new=new, **{cap: replay for cap in CAPS})
        samplers = {name: CycleSampler(range(len(new)) if name == "new" else replay.by_cap[name],
                                      args.seed + 1009 * index)
                    for index, name in enumerate(counts)}
        meta.update(inventory=inventory, content_tokens=dict(new=new.content_tokens, replay=replay.content_tokens),
                    content_tokens_exclude_persona=True, checkpoint_config=cfg, max_seq=max_seq,
                    expected_epochs={name: counts[name] * args.steps / inventory[name] for name in counts})
        model = tg.GPT(cfg).to(args.device)
        model.load_flat(flat)
        del flat
        model.train()
        opt, fused = adam(torch, model, args.lr, args.device)
        meta.update(fused_adam=fused, status="running")
        save_json(args.out_dir / "run.json", dict(meta, exposure=exposure(), steps_done=0))
        buffers = BatchBuffers()
        parameters = [p for p in model.parameters() if p.requires_grad]
        timer = time.monotonic()
        interval_loss = torch.zeros((), device=args.device)
        interval_count = 0
        last_log_time, last_log_step = timer, 0
        for step in range(1, args.steps + 1):
            if stop_signal is not None:
                raise KeyboardInterrupt(f"signal {stop_signal}")
            selected = [(sources[name], i) for name, count in counts.items()
                        for i in samplers[name].take(count)]
            opt.zero_grad(set_to_none=True)
            step_total = torch.zeros((), device=args.device)
            for mb in microbatches(selected, args.token_budget, args.attention_budget):
                if stop_signal is not None:
                    raise KeyboardInterrupt(f"signal {stop_signal}")
                ctx = torch.autocast("cuda", dtype=torch.bfloat16) if args.amp else contextlib.nullcontext()
                with ctx:
                    row_losses = buffers.loss_rows(torch, model, mb, args.device, tg.EOS)
                    loss = (weighted_rows_sum(torch, row_losses, mb, args.device, weights)
                            if args.balance_replay_loss else row_losses.sum()) / args.batch
                loss.backward()
                step_total += loss.detach()
            # One scalar synchronization per update, instead of one per microbatch
            # or parameter; fail before Adam mutates weights. Do not silently clip.
            # foreach norm uses the multi-tensor kernel on CUDA, instead of one
            # launch per parameter for each isfinite/any operation. Infinite
            # aggregate norms are rejected conservatively; gradients are unchanged.
            norms = torch.stack(torch._foreach_norm([p.grad for p in parameters if p.grad is not None]))
            finite = (torch.isfinite(norms).all() & torch.isfinite(step_total)).item()
            if not finite:
                raise FloatingPointError(f"nonfinite loss/gradient at step {step}")
            opt.step()
            done = step
            completed_loss = step_total
            interval_loss += step_total
            interval_count += 1
            if step == 1 or step % args.log_every == 0 or step == args.steps:
                current_time = time.monotonic()
                interval_mean = float((interval_loss / interval_count).item())
                last_loss = float(completed_loss.item())
                speed = (step - last_log_step) * args.batch / max(current_time - last_log_time, 1e-9)
                print(f"step={step} loss={interval_mean:.6f} elapsed={current_time - timer:.1f}s "
                      f"samples_per_s={speed:.1f} new={counts['new']} replay={args.batch - counts['new']}", flush=True)
                interval_loss.zero_()
                interval_count = 0
                last_log_time, last_log_step = current_time, step
            if step % args.save_every == 0 and step != args.steps:
                record = snapshot(f"candidate.step{step}.json")
                save_json(args.out_dir / "run.json", record)
        meta.update(status="finished", finished_at=now())
        final = snapshot("candidate.json")
        save_json(args.out_dir / "run.json", final)
        print(f"finished_at={meta['finished_at']}", flush=True)
    except BaseException as exc:
        ended = now()
        status = "stopped" if isinstance(exc, KeyboardInterrupt) else "failed"
        meta.update(status=status, **{"stopped_at" if status == "stopped" else "failed_at": ended})
        # Partial gradients never reach opt.step; serialize the latest completed
        # update only when finite. Retain any previous bounded periodic snapshot.
        snapshot_error = None
        if model is not None and done and done != saved_step:
            try:
                snapshot(f"candidate.{status}.step{done}.json")
            except BaseException as save_exc:
                snapshot_error = repr(save_exc)
        record = dict(meta, steps_done=done, last_saved_step=saved_step, final_loss=last_loss,
                      exposure=exposure(), error=repr(exc), snapshot_error=snapshot_error,
                      exposure_includes_unapplied_batch=any(s.selected > done * counts[name]
                                                           for name, s in samplers.items()))
        save_json(args.out_dir / "run.json", record)
        traceback.print_exc()
        print(f"status={status} steps_done={done}\nfinished_at={ended}", flush=True)
        raise SystemExit(130 if status == "stopped" else 1)


if __name__ == "__main__":
    main()
