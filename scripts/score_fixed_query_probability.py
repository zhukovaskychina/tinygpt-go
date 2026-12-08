"""Read an evidence-sensitive three-way probability score from native, fixed-query outputs."""
import argparse
from collections import defaultdict
import hashlib
import json
from math import exp
from pathlib import Path
from statistics import mean, median


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def read_rows(path):
    with path.open(encoding="utf8") as stream:
        return {row["id"]:row for row in map(json.loads,stream)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("cases","native","out"):
        p.add_argument("--"+name,type=Path,required=True)
    args=p.parse_args()
    rows=read_rows(args.native/"raw.jsonl")
    cases=read_rows(args.cases)
    inputs=json.loads((args.native/"inputs.json").read_bytes())
    summary=json.loads((args.native/"summary.json").read_bytes())
    raw_sha=sha(args.native/"raw.jsonl")
    case_sha=sha(args.cases)
    if inputs["cases"]!=case_sha or raw_sha!=summary["raw_sha256"] or set(rows)!=set(cases):
        raise ValueError("raw generation or case membership differs from registered source")
    groups=defaultdict(list)
    for key,src in cases.items():
        r=rows[key]
        if (r["question"],r["answer"])!=(src["question"],src["answer"]):
            raise ValueError("scored question or answer changed")
        groups[src["scene"],src["representation"],src["cell"]].append((r,src))
    records=[]
    for (scene,view,cell),group in groups.items():
        if len(group)!=3 or len({r["question"].rsplit("。",1)[-1] for r,_ in group})!=1:
            raise ValueError("expected three worlds for the identical printed query")
        if {r["answer"] for r,_ in group}!={"是","否","无法确定"}:
            raise ValueError("each fixed query must realize all three labels")
        src=group[0][1]
        credit={r["answer"]:exp(-r["three_class_ce"]) for r,_ in group}
        score=100*(mean(credit.values())-1/3)
        records.append({"scene":scene,"view":view,"cell":cell,"stage":src["stage"],"layout":src["layout"],
                        "cohort":src["cohort"],"p_correct_by_label":credit,"above_constant_pp":score,
                        "all_strict":all(r["correct"] for r,_ in group)})
    buckets=defaultdict(list)
    for rec in records:
        for name in ("all","layout/"+rec["layout"],"cohort/"+rec["cohort"]):
            buckets[name].append(rec)
    output={}
    for label,data in buckets.items():
        vals=[r["above_constant_pp"] for r in data]
        output[label]={"queries":len(vals),"scenes":len({r["scene"] for r in data}),
                       "mean_pp_above_constant":mean(vals),"median_pp_above_constant":median(vals),
                       "positive_queries":sum(v>0 for v in vals),"all_strict":sum(r["all_strict"] for r in data)}
    args.out.mkdir(parents=True,exist_ok=False)
    raw=args.out/"triples.jsonl"
    with raw.open("x",encoding="utf8",newline="\n") as f:
        for rec in records:
            f.write(json.dumps(rec,ensure_ascii=False)+"\n")
    result={"model_sha256":inputs["model"],"native_raw_sha256":raw_sha,"cases_sha256":case_sha,
            "script_sha256":sha(Path(__file__)),"triples_sha256":sha(raw),"scores":output}
    (args.out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(output["all"],ensure_ascii=False))


if __name__=="__main__":
    main()
