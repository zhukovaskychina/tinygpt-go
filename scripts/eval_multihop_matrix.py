"""Freeze matched six-ability cases and score complete trajectories for the rule experiments."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import random


CAPABILITIES = ("math", "reasoning", "chat", "essay", "tools", "cot")


def freeze(data, dest, count, seed):
    rows = []
    hashes = {}
    for capability in CAPABILITIES:
        path = data / f"{capability}.generalization.jsonl"
        raw = path.read_bytes()
        hashes[path.name] = hashlib.sha256(raw).hexdigest()
        lines = raw.decode("utf-8").splitlines()
        indexes = random.Random(f"{seed}-{capability}").sample(range(len(lines)), count)
        for index in sorted(indexes):
            row = json.loads(lines[index])
            rows.append({"ability": capability, "line": index + 1, "messages": row["messages"]})
    dest.mkdir(parents=True, exist_ok=False)
    cases = dest / "cases.jsonl"
    with cases.open("xb") as out:
        for row in rows:
            out.write((json.dumps(row, ensure_ascii=False) + "\n").encode())
    manifest = {"count_each": count, "seed": seed, "files": hashes,
                "cases_sha256": hashlib.sha256(cases.read_bytes()).hexdigest()}
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def evaluate(args):
    from evaluate_elementary import PERSONA_PREFIX, encode_prompt, score_case, normalize
    from torch_gpt import GPT, Encoder, generate_batch, read_checkpoint

    cfg, vocab, flat = read_checkpoint(args.model)
    model = GPT(cfg).to(args.device).eval()
    model.load_flat(flat)
    del flat
    enc = Encoder(vocab)
    prefix = PERSONA_PREFIX.format(**json.loads(args.persona.read_text(encoding="utf-8")))
    cases = [json.loads(line) for line in args.cases.read_text(encoding="utf-8").splitlines()]
    jobs = defaultdict(list)
    for row in cases:
        history = row["messages"]
        for i, msg in enumerate(history):
            if msg["role"] != "assistant":
                continue
            prompt = encode_prompt(history[:i], enc, prefix) + enc.encode("答：")
            jobs[row["ability"]].append((row["line"], i, prompt, msg["content"]))

    args.out.mkdir(parents=True, exist_ok=False)
    summary = {}
    with (args.out / "raw.jsonl").open("x", encoding="utf-8") as raw:
        for ability in CAPABILITIES:
            by_case = defaultdict(list)
            all_exact = 0
            n_turns = 0
            work = sorted(jobs[ability], key=lambda j: len(j[2]))
            for start in range(0, len(work), args.batch_size):
                batch = work[start:start + args.batch_size]
                prompts = [j[2] for j in batch]
                limit = min(256, cfg["context"] - max(map(len, prompts)))
                if limit < 1:
                    raise ValueError(f"{ability} exceeds model context")
                seqs = generate_batch(model, enc, prompts, limit, {enc.encode("\n")[0]},
                                      args.device, args.batch_size)
                for (line, turn, prompt, target), seq in zip(batch, seqs, strict=True):
                    pred = enc.decode(seq[len(prompt):])
                    kind, ok = score_case(target, pred, ability == "essay")
                    exact = normalize(pred) == normalize(target)
                    by_case[line].append(ok)
                    n_turns += 1
                    all_exact += exact
                    raw.write(json.dumps(dict(ability=ability, line=line, turn=turn, kind=kind,
                                              target=target, predicted=pred, ok=ok, exact=exact),
                                         ensure_ascii=False) + "\n")
            summary[ability] = dict(cases=len(by_case), cases_correct=sum(map(all, by_case.values())),
                                    turns=n_turns, turns_correct=sum(sum(v) for v in by_case.values()),
                                    exact_turns=all_exact)
            raw.flush()
            print(ability, summary[ability], flush=True)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="action", required=True)
    p = sub.add_parser("freeze")
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--count", type=int, default=100)
    p.add_argument("--seed", type=int, default=20261201)
    p = sub.add_parser("eval")
    p.add_argument("--cases", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--persona", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--device", default="cuda")
    p.add_argument("--batch-size", type=int, default=32)
    a = ap.parse_args()
    if a.action == "freeze":
        freeze(a.data, a.out, a.count, a.seed)
    else:
        evaluate(a)
