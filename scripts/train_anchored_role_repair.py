"""Continue I2k with four-entity training replay and frozen old-capability teachers."""
import argparse
from collections import Counter, defaultdict
from contextlib import redirect_stdout, redirect_stderr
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
R_ENGINE = BASE / "old-tools-repair-R-engine-20261202-v1"
R_LOCK = "8279234c550f0dedf9a872e341ec3bf622616a1654873e4efb826ec2d95bf237"
QUOTAS = dict(expanded=12, mixed=4, role=4, binding=12, one=4, partner=2, hops2=2, echo=2)
OLD = dict(replay=54, supplement=24)
GATES = (128, 512, 1024)
STRENGTH = {"parent": 1.0, "tools": 1.0, "chat": 1.0}


def filtered_binding(source, cases):
    # The original view sampled entire training families. Exclude those and exact prompt duplicates.
    with cases.open(encoding="utf8") as f:
        opened = [json.loads(line) for line in f]
    excluded_groups = {row["group"] for row in opened}
    excluded_questions = {row["question"] for row in opened}
    groups = defaultdict(list)
    with source.open(encoding="utf8") as f:
        for idx, line in enumerate(f):
            row = json.loads(line)
            if row["split"] != "train":
                raise ValueError("binding replay has a non-training row")
            groups[row["group"]].append(idx)
            if row["question"] in excluded_questions:
                excluded_groups.add(row["group"])
    excluded = sorted(i for g, indices in groups.items() if g in excluded_groups for i in indices)
    eligible = [v for g,v in groups.items() if g not in excluded_groups]
    if not excluded or not eligible or any(len(group) != 6 for group in eligible):
        raise ValueError("binding exclusion did not preserve intact six-row training groups")
    return eligible, excluded


def read_args():
    import train_tool_repair as r
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("preflight", "launch"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--lock", required=True)
    a = p.parse_args()
    a.parent_run = BASE / "expanded-name-role-I-20261202-v1/train/run.json"
    a.parent = a.parent_run.parent / "candidate.step2000.json"
    a.init_sha = r.PARENT
    a.script_lock = R_LOCK
    a.h_engine = BASE / "twohop-whole-scene-H-engine-20261202-v2"
    a.role_expansion = BASE / "single-fact-expanded-I-course-20261202-v1"
    a.expansion_sha = "c9009a2b8c62c5d966c05b19360bef53457d59e901fd5f62466cf8d060fd124c"
    a.mixed = BASE / "mixed-length-role-K-course-20261202-v1"
    a.mixed_sha = "ecdf78c2cb1062163ef950c6bae3a3d99395fb6e5d5740fe2e380eb937346eab"
    a.repair = BASE / "tools-six-repair-K-20261202-v1"
    a.repair_sha = "865db4212be75ef43876e36d197d286969e483ec7ea73364a38b8320efa608df"
    a.eval_batch = 32
    return a


def register(a, r):
    release = HERE / "files.json"
    if r.sha(release) != a.lock or any(r.sha(HERE / name) != expected for name, expected in r.read(release)["files"].items()):
        raise ValueError("S release differs from the frozen inputs")
    paths, inherited = r.setup(a)
    original = r.read(a.h_engine / "g-role-v2/g-lock.json")
    for name, ref, _, _ in original["source_spec"]:
        if name in ("binding", "one"):
            group, rel = ref.split("/", 1)
            paths[name] = getattr(a, group) / rel
    paths = {key: paths[key] for key in (*QUOTAS, *OLD)}
    teachers = {"parent": a.parent, "tools": Path("/root/runs/elementary-20m-runs/run1.json"),
                "chat": a.a / "out/binding-foundation-v1/candidate.json"}
    teacher_shas = {"parent": a.init_sha, "tools": original["six_references"]["run1"]["weight"],
                    "chat": original["six_references"]["A"]["weight"]}
    for label, path in teachers.items():
        if r.sha(path) != teacher_shas[label]:
            raise ValueError("changed teacher weight " + label)
    previous = BASE / "old-tools-repair-R-20261202-v1/evaluations/step-128/report.json"
    if r.sha(previous) != "4ed357936f2bfe91b108567333742e9189613dfb2a8252b0224c96f8a679386b":
        raise ValueError("R failure diagnosis differs")
    cases = a.matched / "cases.jsonl"
    binding_groups, excluded = filtered_binding(paths["binding"], cases)
    ban_hash = hashlib.sha256(b"".join(struct.pack("<I", i) for i in excluded)).hexdigest()
    reg = {**inherited, "schema": "anchored-role-repair-v1", "source_rows_sha256": {k:r.sha(v) for k,v in paths.items()},
           "paths": {k:str(v) for k,v in paths.items()}, "source_order": list(paths),
           "trainer_sha256": r.sha(Path(__file__)), "release_sha256": a.lock, "r_release_sha256": R_LOCK,
           "loss_code_sha256": r.sha(HERE / "anchored_role_loss.py"), "initial_r_failure_sha256": r.sha(previous),
           "lr": 0.00001, "gates": list(GATES), "new_quotas": QUOTAS, "teacher_sha256": teacher_shas,
           "teachers": {k:str(v) for k,v in teachers.items()}, "kl_strength": STRENGTH, "temperature": 2.0,
           "training_loss": "native row-mean CE plus teacher-correct assistant-token T^2 KL; weights normalized by all supervised positions of each row",
           "binding_excluded_indices_sha256": ban_hash, "binding_excluded_rows": len(excluded),
           "binding_eligible_groups": len(binding_groups), "binding_exclusion_cases_sha256": r.sha(cases)}
    return paths, reg, teachers, binding_groups, excluded


def sample(step, src, old, supplement, eligible, chat_plan, tool_sampler, rng, extra):
    result = []
    for name, count in QUOTAS.items():
        for _ in range(count // 2):
            indices = rng.sample(rng.choice(eligible), 2) if name == "binding" else src[name].pair(rng)
            result.extend((name, i, "parent") for i in indices)
    for cap, pool in old.by_cap.items():
        indices = chat_plan.draw(step, rng) if cap == "chat" else rng.choices(pool, k=8)
        result.extend(("replay", i, cap if cap in ("chat", "tools") else None) for i in indices)
    more_chat = extra.choices(old.by_cap["chat"], k=3)
    more_chat.extend(extra.choice(chat_plan.eligible[k]) for k in ("history", "history", "correction"))
    result.extend(("replay", i, "chat") for i in more_chat)
    bonus = [v for _ in range(4) for v in tool_sampler.draw()]
    result.extend(("supplement", i, "tools") for _,i in bonus)
    if Counter(k for k,_,_ in result) != {**QUOTAS, **OLD} or len(result) != 120:
        raise ValueError("incorrect optimizer batch")
    return result, bonus


def train(a, r, paths, reg, teacher_paths, eligible):
    import torch
    import torch_gpt as tg
    import torch_train as tt
    import g_role_trainer as g
    from chat_arithmetic_replay_plan import ChatReplayPlan
    from twohop_tool_slot_plan import ToolSampler
    from anchored_role_loss import batch_loss
    from eval_tool_repair_gate import evaluate

    folder = a.out / "train"
    folder.mkdir()
    started = r.now()
    print(f"started_at={started} deployment=false", flush=True)
    step, last = 0, None
    signs = []
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda number, frame: signs.append(number))
    rec = {**reg, "started_at": started}
    try:
        torch.manual_seed(42)
        rng, extra = random.Random(42), random.Random("repaired-tools-v1/extra-chat/42")
        cfg, vocab, flat = tg.read_checkpoint(a.parent)
        model = tg.GPT(cfg).to("cuda")
        model.load_flat(flat)
        del flat
        model.train()
        teachers = {}
        for key, path in teacher_paths.items():
            teacher_cfg, teacher_vocab, teacher_flat = tg.read_checkpoint(path)
            if teacher_cfg != cfg or teacher_vocab != vocab:
                raise ValueError("teacher model/token IDs differ")
            net = tg.GPT(cfg).to("cuda")
            net.load_flat(teacher_flat)
            del teacher_flat
            teachers[key] = net.requires_grad_(False).eval()
        enc, prefix = tg.Encoder(vocab), tt.PREFIX.format(**r.read(a.persona))
        sources = {k:g.Corpus(p, enc, prefix, tt.encode_row, cfg["context"], replay=k=="replay") for k,p in paths.items()}
        old, supplement = sources["replay"], sources["supplement"]
        chat = ChatReplayPlan(a.engine, paths["replay"], 42, old.by_cap["chat"])
        tools = ToolSampler(paths["supplement"], 42)
        optimizer = torch.optim.Adam(model.parameters(), lr=reg["lr"], betas=(0.9,0.999), eps=1e-8)
        source_ids = {k:j for j,k in enumerate(paths)}
        old_caps = {i:cap for cap, rows in old.by_cap.items() for i in rows}
        rows = {k:len(v) for k,v in sources.items()}
        denominators = {**rows, "binding": 6*len(eligible)}
        counts, caps, matched_tokens, total_tokens = Counter(), Counter(), Counter(), Counter()
        digest = hashlib.sha256()
        meta = {**rec, "checkpoint_config": cfg, "source_rows": rows, "eligible_rows": denominators,
                "old_cap_source_rows": {k:len(v) for k,v in old.by_cap.items()},
                "input_lock_sha256": r.sha(a.out/"inputs.json"), "optimizer": "fresh Adam",
                "device": "cuda", "amp_bfloat16": True, "torch_version": torch.__version__}
        r.save(folder/"inputs.json", meta)
        timer = time.monotonic()
        with (folder/"ordered-draws.bin").open("xb") as trace:
            for update in range(1, 1025):
                if signs:
                    raise KeyboardInterrupt(f"signal {signs[-1]}")
                picks, bonus = sample(update,sources,old,supplement,eligible,chat,tools,rng,extra)
                by_teacher = defaultdict(list)
                for source, idx, key in picks:
                    by_teacher[key].append((sources[source],idx))
                optimizer.zero_grad(set_to_none=True)
                total = 0.
                for key, samples in by_teacher.items():
                    for mb in g.microbatches(samples, 9000, 10000000):
                        with torch.autocast("cuda", dtype=torch.bfloat16):
                            loss, kept, supervised = batch_loss(model, teachers.get(key), mb, "cuda", tg.EOS, STRENGTH.get(key,0.))
                            loss = loss / 120
                        loss.backward()
                        total += loss.detach()
                        if key:
                            matched_tokens[key] += int(kept)
                            total_tokens[key] += supervised
                last = total.item()
                if not math.isfinite(last):
                    raise FloatingPointError("nonfinite training loss")
                optimizer.step()
                step = update
                tools.tally.update(k for k,_ in bonus)
                counts.update(k for k,_,_ in picks)
                caps.update(old_caps[i] for k,i,_ in picks if k=="replay")
                raw = b"".join(struct.pack("<BI",source_ids[k],i) for k,i,_ in picks)
                trace.write(raw)
                digest.update(raw)
                if step==1 or step%32==0:
                    print(f"step={step} loss={last:.6f} elapsed={time.monotonic()-timer:.1f}s",flush=True)
                if step%128:
                    continue
                trace.flush()
                dest = folder/("candidate.json" if step==1024 else f"candidate.step{step}.json")
                tmp = dest.with_name(dest.name+".partial")
                tg.write_checkpoint(str(tmp),cfg,vocab,model.flat())
                tmp.replace(dest)
                if counts != {k:q*step for k,q in {**QUOTAS,**OLD}.items()}:
                    raise ValueError("actual training exposure differs")
                rec = {**meta, "steps_done":step,"selected_at":r.now(),"checkpoint_sha256":r.sha(dest),"final_loss":last,
                       "ordered_draws_sha256":digest.hexdigest(),"source_rows_consumed":dict(counts),
                       "effective_source_epochs":{k:n/denominators[k] for k,n in counts.items()},
                       "old_cap_consumed":dict(caps),"total_tool_rows_consumed":32*step,"total_replay_rows_consumed":78*step,
                       "teacher_correct_tokens":dict(matched_tokens),"teacher_total_tokens":dict(total_tokens),**tools.statistics()}
                side = Path(str(dest)+".meta.json")
                r.save(side,rec)
                if step not in GATES:
                    continue
                gate = evaluate(a,step,dest,rec["checkpoint_sha256"])
                failures = gate["hard_failures"]
                if not failures or not gate["repair_only_remaining"] or step==1024:
                    end = "stopped_at" if failures else "finished_at"
                    rec.update(status="gate-stopped" if failures else "finished",gate_failures=failures)
                    rec[end] = r.now()
                    r.save(side,rec)
                    r.save(folder/"run.json",rec)
                    print(f"{end}={rec[end]} step={step} failures={failures}",flush=True)
                    return
    except BaseException as exc:
        failed = {**rec,"status":"stopped" if isinstance(exc,KeyboardInterrupt) else "failed","steps_done":step,
                  "final_loss":last,"stopped_at":r.now(),"error":repr(exc)}
        r.save(folder/"run.json",failed)
        traceback.print_exc()
        print(f"stopped_at={failed['stopped_at']} step={step}",flush=True)
        raise


def main():
    sys.path.insert(0,str(R_ENGINE))
    import train_tool_repair as r
    a = read_args()
    print(f"preflight_started_at={r.now()}",flush=True)
    paths,reg,teachers,eligible,excluded = register(a,r)
    if a.action=="preflight":
        print(json.dumps(reg,ensure_ascii=False))
        return
    a.out.mkdir(parents=True,exist_ok=False)
    r.save(a.out/"inputs.json",reg)
    (a.out/"excluded-binding.bin").write_bytes(b"".join(struct.pack("<I",i) for i in excluded))
    from eval_tool_repair_gate import evaluate
    zero = evaluate(a,0,a.parent,a.init_sha)
    if set(zero["hard_failures"])!={"matrix/A/chat","matrix/run1/tools"}:
        raise ValueError("I baseline no longer reproduces its original two failures")
    with (a.out/"training.log").open("x",encoding="utf8",buffering=1) as log,redirect_stdout(log),redirect_stderr(log):
        train(a,r,paths,reg,teachers,eligible)
    done = r.read(a.out/"train/run.json")
    r.save(a.out/"result.json",{k:done.get(k) for k in ("status","deployment","steps_done","finished_at","stopped_at","gate_failures","checkpoint_sha256")})


if __name__=="__main__":
    main()
