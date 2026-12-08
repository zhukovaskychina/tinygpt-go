"""Compare ordinary free output with complete-name likelihood on the same one-fact role questions."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from eval_binding_multihop import sha
from eval_one_fact_name_roles import load
from probe_binding_candidate_scores import score_options, unique_top


def group_scores(rows):
    pairs = defaultdict(dict)
    errors = Counter()
    for r in rows:
        key = r["view"], r["comparator"], r["slot"]
        cells = pairs[r["group"]]
        if key in cells:
            raise ValueError("duplicate fact-orientation question")
        cells[key] = r
        if not r["free_correct"]:
            errors["other_evidence_entity" if r["selected_other"] else "outside_both"] += 1
    counts = Counter()
    odds = []
    for cells in pairs.values():
        if len(cells) != 8:
            raise ValueError("incomplete eight-question set")
        counts["all_eight_free"] += all(r["free_correct"] for r in cells.values())
        counts["all_eight_choice"] += all(r["top_correct"] for r in cells.values())
        for view in ("ab","ba"):
            for cmp in ("大","小"):
                a, b = cells[view,cmp,"larger"],cells[view,cmp,"smaller"]
                x, y = a["answer"], b["answer"]
                if x == y or set(a["scores"]) != {x,y} or set(b["scores"]) != {x,y}:
                    raise ValueError("the two questions must exchange the two gold entities")
                odds.append((a["scores"][x] - a["scores"][y]) - (b["scores"][x] - b["scores"][y]))
                counts["both_roles_free"] += a["free_correct"] and b["free_correct"]
                counts["both_roles_choice"] += a["top_correct"] and b["top_correct"]
    return {"pairs":len(pairs),"facts":len(odds),"rows":len(rows),"counts":dict(counts),
            "positive_switch":sum(x>0 for x in odds),"zero_switch":sum(x==0 for x in odds),
            "free_error_types":dict(errors)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ("pack","tools","model","free","out"):
        ap.add_argument("--"+k,type=Path,required=True)
    ap.add_argument("--device",default="cuda")
    a = ap.parse_args()
    sys.path.insert(0,str(a.tools))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    ref = json.loads((a.free/"inputs.json").read_bytes())
    source = {"model_sha256":sha(a.model),"manifest":sha(a.pack/"manifest.json"),"persona":sha(a.pack/"persona.json"),
              "torch_gpt":sha(tg.__file__),"torch_train":sha(tt.__file__)}
    if any(ref[k] != value for k,value in source.items()) or not ref["greedy"] or ref["limit_pairs"]:
        raise ValueError("different free decoding source or incomplete cohort")
    cfg,vocab,flat = tg.read_checkpoint(a.model)
    model = tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    enc = tg.Encoder(vocab)
    prefix = tt.PREFIX.format(**json.loads((a.pack/"persona.json").read_bytes()))
    report = {"source":source,"script_sha256":sha(__file__),"scoring_sha256":sha(Path(__file__).with_name("probe_binding_candidate_scores.py")),"splits":{}}
    a.out.mkdir(parents=True,exist_ok=False)
    for split in ("dev-known","dev-novel"):
        rows = [r for r in load(a.pack,split,0) if r["slot"] in ("larger","smaller")]
        freefile = a.free/(split+".raw.jsonl")
        raw_hash = sha(freefile)
        if raw_hash != json.loads((a.free/(split+".summary.json")).read_bytes())["raw_sha256"]:
            raise ValueError("free response hash mismatch")
        with freefile.open(encoding="utf-8") as f:
            previous = {r["id"]:r for r in map(json.loads,f)}
        done = []
        with torch.inference_mode():
            for i in range(0,len(rows),32):
                batch = rows[i:i+32]
                scores = score_options(torch,tg,model,enc,prefix,batch,a.device,options_for_row=lambda r:r["pair"])
                for r in batch:
                    before = previous[r["id"]]
                    if r["answer"] != before["answer"] or r["question"] != before["question"]:
                        raise ValueError("free answer associated with a different question")
                    sc = scores[r["id"]]
                    done.append({k:r[k] for k in ("id","group","slot","view","comparator","answer")} |
                                {"scores":sc,"free_correct":before["correct"],"selected_other":before["selected_other"],
                                 "top_correct":unique_top(sc)==r["answer"]})
        raw = a.out/(split+".jsonl")
        with raw.open("x",encoding="utf-8") as f:
            for r in done:
                f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
        result = group_scores(done)
        result.update(raw_sha256=sha(raw),free_raw_sha256=raw_hash)
        report["splits"][split] = result
        print(split,result,flush=True)
    with (a.out/"summary.json").open("x",encoding="utf-8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)


if __name__=="__main__":
    main()
