"""Quantify native answer changes under matched evidence edits on the open bridge panels."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def scan(path, stage):
    groups = defaultdict(dict)
    for line in path.open(encoding="utf8"):
        row = json.loads(line)
        if row["facet"] in ("probe_forward", "probe_reverse"):
            key = row["view"], row["facet"]
            if key in groups[row["scene"]]:
                raise ValueError("duplicate native row")
            groups[row["scene"]][key] = row
    counters = defaultdict(Counter)
    output = []
    for scene, cells in sorted(groups.items()):
        if len(cells) != 8:
            raise ValueError("incomplete native scene")
        for facet in ("probe_forward", "probe_reverse"):
            base = cells["base", facet]
            for view in ("counter", "rewrite", "rename"):
                after = cells[view, facet]
                if view != "rename" and base["question"].rsplit("。",1)[-1] != after["question"].rsplit("。",1)[-1]:
                    raise ValueError("question changed under evidence intervention")
                changing = base["answer"] != after["answer"]
                if (view == "counter") != changing:
                    raise ValueError("unexpected counterfactual gold")
                same = base["raw"] == after["raw"]
                correct = bool(base["correct"] and after["correct"])
                measures = {"pairs":1, "same_output":int(same), "both_correct":int(correct),
                            "both_well_formed":int(base["format_ok"] and after["format_ok"]),
                            "both_stopped":int(all(r["finish_reason"] in ("newline","eos") for r in (base,after)))}
                counters[view].update(measures)
                output.append({"stage":stage,"scene":scene,"facet":facet,"view":view,
                               "base_id":base["id"],"edited_id":after["id"],"before_question":base["question"],
                               "after_question":after["question"],"before_gold":base["answer"],"after_gold":after["answer"],
                               "before_raw":base["raw"],"after_raw":after["raw"],**measures})
    if len(groups) != 100:
        raise ValueError("expected the registered 100 scenes")
    return {"scenes":len(groups),"source_sha256":digest(path),"by_view":dict(counters)},output


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("one","two","out"):
        cli.add_argument("--"+key,type=Path,required=True)
    args=cli.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    result={"script_sha256":digest(Path(__file__)),"stages":{}}
    output=args.out/"pairs.jsonl"
    with output.open("x",encoding="utf8",newline="\n") as f:
        for stage in ("one","two"):
            metrics,pairs=scan(getattr(args,stage),stage)
            result["stages"][stage]=metrics
            for pair in pairs:
                f.write(json.dumps(pair,ensure_ascii=False)+"\n")
    result["raw_sha256"]=digest(output)
    (args.out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    main()
