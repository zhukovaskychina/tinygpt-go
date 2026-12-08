#!/usr/bin/env python3
"""Freeze complete direct-partner scenes and score greedy name retrieval."""
import argparse
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from itertools import groupby, product
from pathlib import Path

from eval_binding_multihop import fraction, measure_chunk, sha

STYLES = ("plain", "tagged")
VARIANTS = ("base", "swap", "flip")
STATES = ("unique", "missing-direction", "ambiguous", "anchor-absent")


def check_scene(scene, rows):
    keys = set()
    for r in rows:
        tag, variant = r["prompt_style"], r["kind"]
        group = r["group"]
        if not group.startswith(scene + "-q") or not group.endswith("-" + tag):
            raise ValueError(f"invalid group: {group}")
        query = group[len(scene) + 2: -(len(tag) + 1)]
        if r["id"] != f"{group}-{variant}" or r["scene"] != scene or r["counterfactual_group"] != group:
            raise ValueError(f"invalid id: {r['id']}")
        keys.add((query, tag, variant))
        if r["messages"] != [{"role":"user","content":r["question"]},
                             {"role":"assistant","content":f"答案：{r['answer']}。"}]:
            raise ValueError(f"incorrect dialogue: {r['id']}")
        if r["state"] not in STATES or (r["state"] == "unique") == (r["answer"] == "无法确定"):
            raise ValueError(f"inconsistent target: {r['id']}")
        if r["question"].startswith("【抽取】") != (tag == "tagged"):
            raise ValueError(f"incorrect prompt style: {r['id']}")
    expected = set(product(map(str, range(7)), STYLES, VARIANTS))
    if len(rows) != 42 or keys != expected or len({r["profile"] for r in rows}) != 1:
        raise ValueError(f"incomplete/duplicate scene: {scene}")
    paired = defaultdict(list)
    for r in rows:
        paired[(r["group"].rsplit("-",1)[0],r["kind"])].append(
            (r["question"].removeprefix("【抽取】"),r["answer"],r["anchor"],r["direction"],r["state"]))
    if any(a != b for a,b in paired.values()):
        raise ValueError(f"plain/tagged prompt mismatch: {scene}")


def select_scenes(path, split, count, seed, expected):
    # Validate and index complete contiguous scenes before drawing the sample.
    if sha(path) != expected["sha256"]:
        raise ValueError(f"case hash mismatch: {path}")
    offsets = {}
    with path.open("rb") as fh:
        pos = 0
        def read_rows():
            nonlocal pos
            for line in fh:
                start, pos = pos, pos + len(line)
                yield start, json.loads(line)
        for scene, entries in groupby(read_rows(), key=lambda pair: pair[1]["scene"]):
            batch = list(entries)
            rows = [r for _,r in batch]
            if scene in offsets or any(r["split"] != split for r in rows):
                raise ValueError(f"split or scene mismatch: {scene}")
            check_scene(scene, rows)
            offsets[scene] = batch[0][0]
        if len(offsets) != expected["scenes"] or 42 * len(offsets) != expected["rows"]:
            raise ValueError(f"manifest coverage mismatch: {path}")
        if count < 0 or count > len(offsets):
            raise ValueError(f"{count} scenes requested, {len(offsets)} available")
        ids = sorted(offsets)
        selected = sorted(random.Random(f"{seed}/{split}").sample(ids, count)) if count else ids
        for scene in selected:
            fh.seek(offsets[scene])
            for _ in range(42):
                yield json.loads(fh.readline())


def freeze(pack, dest, splits, count, seed):
    manifest = json.loads((pack/"manifest.json").read_bytes())
    if manifest["task"] != "direct-partner" or len(splits) != len(set(splits)):
        raise ValueError("pack type or duplicate split")
    dest.mkdir(parents=True, exist_ok=False)
    report = {"schema":"partner-eval-freeze-v1","seed":seed, "draw":"uniform without replacement by independent scene",
              "manifest_sha256":sha(pack/"manifest.json"), "splits":{}}
    for split in splits:
        path = pack / f"{split}.jsonl"
        selected = dest / path.name
        expected = manifest["files"][path.name]
        scenes = {}
        with selected.open("xb") as out:
            for r in select_scenes(path, split, count, seed, expected):
                scenes[r["scene"]] = r["profile"]
                out.write((json.dumps(r, ensure_ascii=False, separators=(",",":"))+"\n").encode())
        report["splits"][split] = {"source_sha256":expected["sha256"], "sha256":sha(selected),
                                  "scenes":len(scenes),"rows":42*len(scenes),
                                  "profiles":dict(Counter(scenes.values())),
                                  "meets_100_scene_minimum":len(scenes)>=100}
    (dest/"selection.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report


def row_metrics(rows):
    toks = [val for r in rows for val in r["answer_token_ce"]]
    return {"strict_exact_and_stop":fraction([r["correct"] for r in rows]),
            "strict_format":fraction([r["format_ok"] for r in rows]),
            "finish_reasons":dict(Counter(r["finish_reason"] for r in rows)),
            "gold_answer_first_token_ce":sum(r["answer_token_ce"][0] for r in rows)/len(rows),
            "gold_answer_all_tokens_ce":sum(toks)/len(toks)}


def summarize(rows):
    scenes, queries, by = defaultdict(list), defaultdict(dict), defaultdict(list)
    pairs = defaultdict(list)
    generated = defaultdict(Counter)
    for r in rows:
        scenes[r["scene"]].append(r)
        if r["kind"] in queries[r["group"]]:
            raise ValueError(f"duplicate result {r['id']}")
        queries[r["group"]][r["kind"]] = r
        if not r["format_ok"] or r["finish_reason"] == "length":
            outcome = "invalid_or_no_stop"
        elif r["raw"] == "答案：无法确定。":
            outcome = "abstain"
        else:
            outcome = "correct_name" if r["correct"] else "wrong_name"
        generated[r["state"]][outcome] += 1
        for k,v in (("state",r["state"]),("kind",r["kind"]),("prompt",r["prompt_style"]),
                    ("profile",r["profile"]),("direction",r["direction"]),
                    ("profile/state",f"{r['profile']}/{r['state']}"),
                    ("prompt/state",f"{r['prompt_style']}/{r['state']}")):
            by[k,v].append(r)
    for scene, members in scenes.items():
        keys = {(r["group"],r["kind"]) for r in members}
        if len(members) != 42 or len(keys) != 42:
            raise ValueError(f"incomplete raw scene {scene}")
    for members in queries.values():
        if set(members) != set(VARIANTS):
            raise ValueError("incomplete counterfactual query")
        base = members["base"]
        for variant in ("swap","flip"):
            other = members[variant]
            transition = "changed" if base["answer"] != other["answer"] else "unchanged"
            pairs[(variant,transition)].append(base["correct"] and other["correct"])
    scene_exact = {}
    for style in (*STYLES, "both"):
        scene_exact[style] = fraction([all(r["correct"] for r in group if style=="both" or r["prompt_style"]==style)
                                      for group in scenes.values()])
    return {"independent_scenes":len(scenes),"minimum_for_outcome":100,
            "meets_100_scene_minimum":len(scenes)>=100,"all":row_metrics(rows),
            "rows_by":{f"{k}={v}":row_metrics(items) for (k,v),items in sorted(by.items())},
            "strict_output_by_state":dict(generated),
            "all_three_variants":fraction([all(r["correct"] for r in m.values()) for m in queries.values()]),
            "base_and_changed_or_stable_variant":{f"{v}/{t}":fraction(f) for (v,t),f in sorted(pairs.items())},
            "all_scene_rows":scene_exact}


def evaluate(args):
    import torch
    sys.path.insert(0,str(args.tools))
    import torch_gpt as tg
    import torch_train as training
    frozen = json.loads((args.selection/"selection.json").read_bytes())
    splits = args.splits or list(frozen["splits"])
    if len(set(splits)) != len(splits) or args.tokens < 1 or args.batch_size < 1:
        raise ValueError("invalid splits or decode settings")
    hashes = {k:sha(v) for k,v in {"model":args.model,"persona":args.persona,
              "selection":args.selection/"selection.json","eval":Path(__file__),
              "generation_metrics":Path(__file__).with_name("eval_binding_multihop.py"),
              "torch_gpt":Path(tg.__file__),"torch_train":Path(training.__file__)}.items()}
    for split in splits:
        p = args.selection / f"{split}.jsonl"
        hashes[split] = sha(p)
        if hashes[split] != frozen["splits"][split]["sha256"]:
            raise ValueError(f"selected cases changed: {p}")
    cfg,vocab,flat = tg.read_checkpoint(args.model)
    model = tg.GPT(cfg).to(args.device).eval()
    model.load_flat(flat)
    del flat
    enc = tg.Encoder(vocab)
    persona = training.PREFIX.format(**json.loads(args.persona.read_text(encoding="utf-8")))
    args.out.mkdir(parents=True,exist_ok=False)
    inputs = {"schema":"partner-retrieval-generation-v1","deployment":False,"sha256":hashes,"splits":splits,
              "greedy":True,"tokens":args.tokens,"batch_size":args.batch_size,
              "device":args.device,"torch_version":str(torch.__version__),"prompt_styles":list(STYLES)}
    (args.out/"inputs.json").write_text(json.dumps(inputs,indent=2)+"\n",encoding="utf-8")
    for split in splits:
        with (args.selection/f"{split}.jsonl").open(encoding="utf-8") as fh:
            rows = [json.loads(l) for l in fh]
        groups = set()
        for gid, it in groupby(rows,key=lambda r:r["scene"]):
            if gid in groups:
                raise ValueError(f"duplicate scene: {gid}")
            groups.add(gid)
            check_scene(gid,list(it))
        if len(groups) != frozen["splits"][split]["scenes"] or len(rows) != frozen["splits"][split]["rows"]:
            raise ValueError("truncated selection")
        for r in rows:
            # Partner answers are entity strings or an abstention, so all use the open-text metric.
            r.update(slot="partner",view=r["kind"],style=r["profile"],hops=1)
        out = args.out/f"{split}.raw.jsonl"
        recorded = []
        with out.open("x",encoding="utf-8",newline="\n") as fh, torch.inference_mode():
            for start in range(0,len(rows),args.batch_size):
                chunk = rows[start:start+args.batch_size]
                prompts = [[tg.BOS]+enc.encode(persona+"问："+r["question"]+"\n答：") for r in chunk]
                if any(len(p)+max(args.tokens,len(enc.encode(r["messages"][1]["content"]))+1)>cfg["context"] for p,r in zip(prompts,chunk)):
                    raise ValueError(f"model context exceeded at batch {start}")
                outputs = measure_chunk(torch,tg,model,enc,prompts,chunk,args.tokens,args.device)
                for r,o in zip(chunk,outputs,strict=True):
                    o.update({k:r[k] for k in ("scene","split","profile","kind","prompt_style","state","anchor","direction")})
                    fh.write(json.dumps(o,ensure_ascii=False,allow_nan=False)+"\n")
                fh.flush()
                recorded.extend(outputs)
                if start%(20*args.batch_size)==0:
                    print(f"{split} scored={len(recorded)}/{len(rows)}",flush=True)
        summary = summarize(recorded)
        summary["raw_sha256"] = sha(out)
        (args.out/f"{split}.summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        print(split, summary["all"]["strict_exact_and_stop"],flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    f=sub.add_parser("freeze")
    f.add_argument("--pack",type=Path,required=True)
    f.add_argument("--out",type=Path,required=True)
    f.add_argument("--splits",nargs="+",choices=("train","dev","holdout"),default=["dev","holdout"])
    f.add_argument("--scenes",type=int,default=100,help="per split; 0 selects all")
    f.add_argument("--seed",type=int,default=20261201)
    e=sub.add_parser("eval")
    for k in ("selection","out","model","persona"):
        e.add_argument("--"+k,type=Path,required=True)
    e.add_argument("--splits",nargs="+",choices=("train","dev","holdout"))
    e.add_argument("--tools",type=Path,default=Path(__file__).resolve().parents[1]/"tools")
    e.add_argument("--device",default="cuda")
    e.add_argument("--tokens",type=int,default=32)
    e.add_argument("--batch-size",type=int,default=32)
    a=p.parse_args()
    if a.action=="freeze":
        print(json.dumps(freeze(a.pack,a.out,a.splits,a.scenes,a.seed),indent=2))
    else:
        evaluate(a)


if __name__=="__main__":
    main()
