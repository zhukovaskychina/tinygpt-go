"""Measure whether the three native label logits change with degree-preserving rewiring."""
import argparse
from collections import Counter, defaultdict
import itertools
import json
from pathlib import Path
import sys

from eval_binding_multihop import LABELS, pad_right, sha


def can_shift_classes(rows):
    # True k must strictly beat j after one shift per class:
    # shift[k] > shift[j] + max(logit[j] - logit[k]) over rows whose target is k.
    # Strict difference constraints are feasible iff every simple cycle has negative weight.
    bound = {}
    for row in rows:
        target = row["answer"]
        for other in LABELS:
            if other != target:
                gap = row["scores"][other] - row["scores"][target]
                key = other, target
                bound[key] = max(bound.get(key, float("-inf")), gap)
    if len(bound) != 6:
        raise ValueError("expected examples for all three labels")
    pairs = itertools.combinations(LABELS, 2)
    cycles = [*pairs, LABELS, (LABELS[0], LABELS[2], LABELS[1])]
    return all(sum(bound[a,b] for a,b in zip(cycle, cycle[1:]+cycle[:1])) < 0 for cycle in cycles)


def summarize(rows):
    groups = defaultdict(dict)
    for row in rows:
        key = row["view"], row["facet"]
        group = groups[row["scene"]]
        if key in group:
            raise ValueError("repeated question in scene")
        group[key] = row
    counts = Counter()
    scene_rows = []
    unknown = "无法确定"
    for scene, items in groups.items():
        if len(items) != 6:
            raise ValueError("incomplete six-question scene")
        ranks = []
        for direction in ("probe_forward","probe_reverse"):
            base, changed, stable = (items[v,direction] for v in ("base","counter","sham"))
            gold = base["answer"]
            if gold not in LABELS[:2] or stable["answer"] != gold or changed["answer"] != unknown:
                raise ValueError("expected a connected/disconnected/connected triplet")
            def gap(row):
                return row["scores"][unknown] - row["scores"][gold]
            ranks.append(sum(gap(changed) > gap(r) for r in (base, stable)))
        counts.update(f"disconnected_margin_beats_{rank}_connected" for rank in ranks)
        exact = all(r["correct"] for r in items.values())
        feasible = can_shift_classes(items.values())
        counts["both_directions_beat_both_connected"] += all(v == 2 for v in ranks)
        counts["actual_free_all_six"] += exact
        counts["per_scene_class_bias_upper_bound"] += feasible
        scene_rows.append(dict(scene=scene, ranks=ranks, actual_all_six=exact, feasible=feasible))
    return {"scenes":len(groups), "directions":2*len(groups), "counts":dict(counts), "scene_results":scene_rows}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for opt in ("pack","tools","model","persona","gate","out"):
        ap.add_argument("--"+opt, type=Path, required=True)
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    sys.path.insert(0, str(args.tools))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    read = lambda path: json.loads(path.read_bytes())
    manifest = read(args.pack/"manifest.json")
    locked = {k:sha(v) for k,v in {"model":args.model,"persona":args.persona,"manifest":args.pack/"manifest.json",
                                 "torch_gpt":tg.__file__,"torch_train":tt.__file__}.items()}
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    model = tg.GPT(cfg).to(args.device).eval()
    model.load_flat(flat)
    del flat
    enc = tg.Encoder(vocab)
    prefix = tt.PREFIX.format(**read(args.persona))
    label_ids = [enc.encode(label)[0] for label in LABELS]
    args.out.mkdir(parents=True,exist_ok=False)
    output = {"sha256":{**locked,"script":sha(__file__)},"splits":{}}
    for split in ("fit","dev"):
        stage = args.gate/split
        reference = stage/read(stage/"completed.json")["attempt"]
        source = args.pack/f"degree-control-{split}.jsonl"
        cases_sha = sha(source)
        raw_sha = sha(reference/"raw.jsonl")
        ref_lock = read(reference/"inputs.json")["sha256"]
        if (any(ref_lock[k] != v for k,v in locked.items()) or ref_lock["degree_control"] != cases_sha
                or manifest["files"][source.name]["sha256"] != cases_sha
                or raw_sha != read(reference/"summary.json")["raw_sha256"]):
            raise ValueError("reference or degree packet identity mismatch")
        with source.open(encoding="utf-8") as f:
            cases = list(map(json.loads,f))
        ids = {row["id"] for row in cases}
        with (reference/"raw.jsonl").open(encoding="utf-8") as f:
            refs = {r["id"]:r for r in map(json.loads,f) if r["id"] in ids}
        if len(cases) != len(ids) or set(refs) != ids:
            raise ValueError("reference does not contain all distinct matched questions")
        records = []
        max_error = 0.
        with torch.inference_mode():
            for start in range(0,len(cases),16):
                chunk = cases[start:start+16]
                prompts = [[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：答案：") for r in chunk]
                x = pad_right(torch,prompts,tg.EOS,args.device)
                logits = model(x)[range(len(chunk)),[len(q)-1 for q in prompts]][:,label_ids].float()
                log_prob = logits.log_softmax(-1).tolist()
                for r,sc in zip(chunk,log_prob,strict=True):
                    ref = refs[r["id"]]
                    error = abs(-sc[LABELS.index(r["answer"])] - ref["three_class_ce"])
                    max_error = max(max_error,error)
                    if (r["question"] != ref["question"] or r["answer"] != ref["answer"] or
                            LABELS[sc.index(max(sc))] != ref["three_class_pred"] or error > 1e-3):
                        raise ValueError(f"reference decision differs for {r['id']} ({error})")
                    records.append({k:r[k] for k in ("scene","id","view","facet","answer")} |
                                   {"scores":dict(zip(LABELS,sc,strict=True)), "correct":ref["correct"]})
        raw = args.out/f"{split}.jsonl"
        with raw.open("x",encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
        summary = summarize(records)
        summary.update(cases_sha256=cases_sha,reference_sha256=raw_sha,raw_sha256=sha(raw),max_ce_error=max_error)
        output["splits"][split] = summary
        print(split,summary["counts"],"max_ce_error",max_error,flush=True)
    with (args.out/"summary.json").open("x",encoding="utf-8") as f:
        json.dump(output,f,indent=2,ensure_ascii=False,allow_nan=False)


if __name__ == "__main__":
    main()
