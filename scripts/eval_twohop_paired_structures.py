"""Score native open-vocabulary answers on the paired K training or development graphs."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

from eval_binding_multihop import fraction, measure_chunk, sha


def save(p, value):
    with p.open("x", encoding="utf8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)


def summarize(rows):
    scenes = defaultdict(dict)
    buckets = defaultdict(list)
    gold = ("是","否","无法确定")
    for r in rows:
        key = r["representation"], r["world"], r["cell"]
        if key in scenes[r["scene"]]:
            raise ValueError("duplicate prompt cell")
        scenes[r["scene"]][key] = r
        for prefix in ("all",r["kind"],"width/"+r["width"],"edit/"+r["edit"]):
            buckets[prefix].append(r)
    groups = defaultdict(list)
    for cells in scenes.values():
        item = next(iter(cells.values()))
        kind = item["kind"]
        expected = ((w,c) for w in ("base","cut","sham") for c in ("forward","reverse")) if kind == "path-sham" else (
                    (w,c) for w in ("base","cut") for c in ("loss","gain","stable"))
        coords = tuple(expected)
        if set(cells) != {(rep,w,c) for rep in ("base","augmented") for w,c in coords}:
            raise ValueError("incomplete twelve-question graph")
        tests = {rep+"-all6": all(cells[rep,w,c]["correct"] for w,c in coords) for rep in ("base","augmented")}
        tests["all12"] = all(tests.values())
        changed, preserved = [], []
        for rep in ("base","augmented"):
            for cell in sorted({c for _,c in coords}):
                base = cells[rep,"base",cell]
                cut = cells[rep,"cut",cell]
                target = changed if base["answer"] != cut["answer"] else preserved
                target.append(base["correct"] and cut["correct"])
                if kind == "path-sham":
                    sham = cells[rep,"sham",cell]
                    if base["answer"] != sham["answer"]:
                        raise ValueError("sham world changed the target")
                    preserved.append(base["correct"] and sham["correct"])
        if not changed or not preserved:
            raise ValueError("incomplete changed/stable coverage")
        tests["all-changed-pairs"] = all(changed)
        tests["all-stable-pairs"] = all(preserved)
        for k,v in tests.items():
            for prefix in ("all",kind,"edit/"+item["edit"],"width/"+item["width"]):
                groups[prefix+"/"+k].append(v)
    def metrics(items):
        return {"strict_exact_stop": fraction([r["correct"] for r in items]),
                "strict_format_stop": fraction([r["format_ok"] and r["finish_reason"] in ("eos","newline") for r in items]),
                "mean_conditional_answer_CE": sum(r["three_class_ce"] for r in items)/len(items),
                "mean_full_vocab_first_answer_CE": sum(r["answer_token_ce"][0] for r in items)/len(items)}
    return {"scenes":len(scenes), "row_count":len(rows), "strict_groups":{k:fraction(v) for k,v in groups.items()},
            "rows":{k:metrics(v) for k,v in buckets.items()},
            "by_answer":{c:metrics([r for r in rows if r["answer"]==c]) for c in gold}}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ("pack","tools","persona","model","out"):
        ap.add_argument("--"+k, required=True, type=Path)
    ap.add_argument("--split", required=True, choices=("fit","open"))
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--tokens", type=int, default=32)
    ap.add_argument("--cpu-threads", type=int, default=0)
    a = ap.parse_args()
    manifest_path = a.pack/"manifest.json"
    src = a.pack/(a.split+".jsonl")
    spec = json.loads(manifest_path.read_bytes())["files"][src.name]
    if sha(src)!=spec["sha256"] or spec["rows"]!=1536 or spec["scenes"]!=128 or min(a.tokens,a.batch_size)<1:
        raise ValueError("incorrect or partial case packet")
    rows = list(map(json.loads,src.read_bytes().splitlines()))
    if len(rows)!=1536 or len({r["question"] for r in rows})!=1536 or len({r["id"] for r in rows})!=1536:
        raise ValueError("incomplete unique records")
    sys.path.insert(0,str(a.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    if a.cpu_threads:
        torch.set_num_threads(a.cpu_threads)
    cfg,vocab,flat = tg.read_checkpoint(a.model)
    model = tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    enc = tg.Encoder(vocab)
    persona = tt.PREFIX.format(**json.loads(a.persona.read_bytes()))
    prompts = [[tg.BOS]+enc.encode(persona+"问："+r["question"]+"\n答：") for r in rows]
    if max(map(len,prompts))+max(12,a.tokens)>cfg["context"]:
        raise ValueError("prompt exceeds model context")
    a.out.mkdir(parents=True,exist_ok=False)
    save(a.out/"inputs.json",{"model":sha(a.model),"cases":sha(src),"persona":sha(a.persona),"manifest":sha(manifest_path),
         "evaluator":sha(Path(__file__)),"greedy_and_CE":sha(Path(__file__).with_name("eval_binding_multihop.py")),
         "torch_gpt":sha(tg.__file__),"torch_train":sha(tt.__file__),"torch_version":torch.__version__,
         "greedy":True,"device":a.device,"tokens":a.tokens,"batch_size":a.batch_size,"split":a.split,"deployment":False})
    done=[]
    with torch.inference_mode(),(a.out/"raw.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for i in range(0,len(rows),a.batch_size):
            take=slice(i,i+a.batch_size)
            chunk=measure_chunk(torch,tg,model,enc,prompts[take],rows[take],a.tokens,a.device)
            for row,r in zip(rows[take],chunk,strict=True):
                r.update({k:row[k] for k in ("scene","kind","representation","world","cell","edit","width")})
                if r["correct"] != (r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline")):
                    raise ValueError("strict score disagrees with native tokens or stop event")
                f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
            done.extend(chunk);f.flush()
            if i%(a.batch_size*12)==0:
                print(f"scored={len(done)}/{len(rows)}",flush=True)
    result=summarize(done)
    if result["scenes"]!=128 or any(result["strict_groups"][k+"/all12"]["n"]!=64 for k in ("path-sham","gain-loss")):
        raise ValueError("incorrect graph cohort")
    result["raw_sha256"]=sha(a.out/"raw.jsonl")
    save(a.out/"summary.json",result)
    print(result["strict_groups"]["all/all12"],flush=True)


if __name__ == "__main__":
    main()
