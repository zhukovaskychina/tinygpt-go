"""Compare direct reading of both path edges to the two-hop conclusions in the identical paragraph."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path
import sys

from eval_binding_multihop import measure_chunk, sha
from eval_small_query_triad import row_metrics


ROLES = ("first-descending", "first-ascending", "second-descending", "second-ascending",
         "conclusion-forward", "conclusion-reverse")


def summarize(results):
    groups = defaultdict(dict)
    for r in results:
        role = r["role"]
        strict = r["output_ids"] == r["gold_ids"][:-2] and r["finish_reason"] in ("newline", "eos")
        if r["correct"] != strict or role in groups[r["group"]]:
            raise ValueError("incorrect score or repeated role")
        groups[r["group"]][role] = r
    counts = Counter()
    scenes = defaultdict(list)
    for g in groups.values():
        if set(g) != set(ROLES):
            raise ValueError("incomplete evidence world")
        per_pair = [all(g[k]["correct"] for k in ROLES[i:i + 2]) for i in (0, 2, 4)]
        first, second, conclusion = per_pair
        premises = first and second
        counts.update(groups=1, first_both=first, second_both=second, premises_all4=premises,
                      conclusions_both=conclusion, all6=premises and conclusion,
                      correct_conclusions_without_all_premises=conclusion and not premises,
                      correct_premises_without_both_conclusions=premises and not conclusion)
        scenes[g["conclusion-forward"]["scene"]].append(premises and conclusion)
    if any(len(v) != 4 for v in scenes.values()):
        raise ValueError("scene is missing one of its two views or two determinate worlds")
    return {"groups": dict(counts), "complete_scenes_all24": sum(all(v) for v in scenes.values()), "scenes": len(scenes),
            "premise_metrics": row_metrics([r for r in results if r["hops"] == 1]),
            "conclusion_metrics": row_metrics([r for r in results if r["hops"] == 2])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pack", "out", "model", "tools", "persona"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--expected-model-sha", required=True)
    parser.add_argument("--threads", type=int, default=6)
    args = parser.parse_args()
    if args.threads < 1 or sha(args.model) != args.expected_model_sha:
        raise ValueError("invalid CPU allocation or model changed")
    manifest_path = args.pack / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    sys.path.insert(0, str(args.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    torch.set_num_threads(args.threads)
    cfg, vocab, weights = tg.read_checkpoint(args.model)
    model = tg.GPT(cfg).eval()
    model.load_flat(weights)
    del weights
    enc = tg.Encoder(vocab)
    prefix = tt.PREFIX.format(**json.loads(args.persona.read_bytes())) + "问："
    args.out.mkdir(parents=True, exist_ok=False)
    inputs = {"deployment": False, "started_at": datetime.now().astimezone().isoformat(),
              "checkpoint": args.expected_model_sha, "manifest": sha(manifest_path), "scorer": sha(__file__),
              "greedy": sha(Path(__file__).with_name("eval_binding_multihop.py")), "persona": sha(args.persona),
              "row_metrics": sha(Path(__file__).with_name("eval_small_query_triad.py")),
              "torch_gpt": sha(tg.__file__), "torch_train": sha(tt.__file__), "torch": str(torch.__version__),
              "device": "cpu", "threads": args.threads, "batch": 32, "tokens": 32}
    (args.out / "inputs.json").write_text(json.dumps(inputs, indent=2), encoding="utf8")
    summary = {}
    with torch.inference_mode():
        for panel, info in manifest["panels"].items():
            path = args.pack / (panel + ".jsonl")
            if sha(path) != info["sha256"]:
                raise ValueError("changed frozen cases")
            rows = list(map(json.loads, path.read_bytes().splitlines()))
            if len(rows) != info["rows"] or len({x["id"] for x in rows}) != len(rows):
                raise ValueError("wrong panel rows")
            scored = []
            raw = args.out / (panel + "-raw.jsonl")
            with raw.open("x", encoding="utf8", newline="\n") as handle:
                for start in range(0, len(rows), 32):
                    batch = rows[start:start + 32]
                    prompt = [[tg.BOS] + enc.encode(prefix + r["question"] + "\n答：") for r in batch]
                    if any(len(z) + 32 > cfg["context"] for z in prompt):
                        raise ValueError("context exceeded")
                    records = measure_chunk(torch, tg, model, enc, prompt, batch, 32, "cpu")
                    for result, case in zip(records, batch, strict=True):
                        for k in ("role", "panel", "scene", "world", "layout", "cohort", "midpoint", "original_id", "compact_training_prompt"):
                            result[k] = case[k]
                        handle.write(json.dumps(result, ensure_ascii=False) + "\n")
                    scored.extend(records)
                    if start % 320 == 0:
                        print(panel, start + len(batch), "/", len(rows), flush=True)
            values = {"all": summarize(scored), "raw_sha256": sha(raw)}
            for layout in sorted({r["layout"] for r in scored}):
                values[layout] = summarize([r for r in scored if r["layout"] == layout])
            summary[panel] = values
            (args.out / (panel + "-summary.json")).write_text(json.dumps(values, indent=2), encoding="utf8")
    summary["finished_at"] = datetime.now().astimezone().isoformat()
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print("finished_at=" + summary["finished_at"], flush=True)


if __name__ == "__main__":
    main()
