"""Score E/F by actual 2k optimizer exposure on the original fixed training-file panel."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from replay_bridge_fit_exposure import BRIDGE, STAGES, load, require, sha, write

VIEWS = ("base", "counter", "sham")
PROBES = ("probe_forward", "probe_reverse")
GROUPS = {
    "base+counter": ("base", "counter"),
    "base+sham": ("base", "sham"),
    "base+counter+sham": VIEWS,
}


def read_jsonl(path):
    with path.open(encoding="utf8") as f:
        return list(map(json.loads, f))


def strict(r):
    stop = r["finish_reason"] in ("eos", "newline")
    ok = r["output_ids"] == r["gold_ids"][:-2] and r["raw"] == f"答案：{r['answer']}。" and stop
    require(ok == r["correct"], "strict scorer disagrees with raw token IDs")
    return ok


def fraction(bits):
    correct = sum(bits)
    n = len(bits)
    return {"correct": correct, "n": n, "rate": correct/n if n else None}


def paired(flags):
    cells=Counter(tuple(x) for x in flags)
    return {"E":fraction([e for e,f in flags]),"F":fraction([f for e,f in flags]),
            "both":cells[True,True],"E_only":cells[True,False],"F_only":cells[False,True],"neither":cells[False,False]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("exposure","e","f","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    actual=load(a.exposure/"real-2k-crosscheck.json")
    fit=read_jsonl(a.exposure/"fit-row-exposure.jsonl")
    cov=load(a.exposure/"coverage.json")
    require(cov["fit_row_exposure_sha256"]==sha(a.exposure/"fit-row-exposure.jsonl") and
            cov["degree_scenes_sha256"]==sha(a.exposure/"degree-scenes.json"),"exposure fields drift")
    expected={r["id"]:r for r in fit}
    original={}
    for stage in STAGES:
        for r in read_jsonl(BRIDGE/f"fit-{stage}.jsonl"):original[r["id"]]=(r["answer"],r["question"])
    require(expected.keys()==original.keys(),"wrong fit subset")
    scored={};inputs={};policies={};native_flags={}
    for arm,path in (("E",a.e),("F",a.f)):
        scoredata=load(path/"summary.json")
        policy=load(path/"inputs.json")
        raw_hash=sha(path/"raw.jsonl")
        lock=policy["sha256"]
        require(policy["split"]=="fit" and policy["limit_scenes"]==0 and lock["model"]==actual[arm]["checkpoint_sha256"] and
                scoredata["raw_sha256"]==raw_hash,"incomplete or different 2k evaluation")
        require(lock["degree_control"] == cov["degree"]["degree_fit_sha256"], "different degree case list")
        policies[arm] = {
            **{k: v for k, v in policy.items() if k != "sha256"},
            "sha256": {k: v for k, v in lock.items() if k != "model"},
        }
        native_flags[arm] = scoredata["stages"]["broken"]["scene_flags"]
        for stage in STAGES:
            require(lock[stage]==sha(BRIDGE/f"fit-{stage}.jsonl"),"different control set")
        rows=read_jsonl(path/"raw.jsonl")
        data={r["id"]:r for r in rows}
        require(len(data)==len(rows) and data.keys()==expected.keys(),"missing or duplicate 2k fit evaluations")
        for rid,r in data.items():
            require((r["answer"],r["question"])==original[rid] and r["facet"]==expected[rid]["facet"] and r["scene"]==expected[rid]["scene"],
                    "case content differs from frozen fit source")
            strict(r)
        scored[arm]=data
        inputs[arm]={"raw":str(path/"raw.jsonl"),"raw_sha256":raw_hash,"inputs_sha256":sha(path/"inputs.json"),
                     "summary_sha256":sha(path/"summary.json"),"checkpoint_sha256":lock["model"]}
    require(policies["E"] == policies["F"], "E/F evaluation settings or non-model inputs differ")
    scene_rows=[];buckets=defaultdict(list);row_groups=defaultdict(list)
    by_task=defaultdict(list)
    for r in fit:
        rid=r["id"];exposed="seen" if r["draws"] else "unseen"
        for key in ((r["source"],exposed),(r["source"]+"/"+r["facet"],exposed)):
            by_task["/".join(key)].append([scored[arm][rid]["correct"] for arm in ("E","F")])
    for s in load(a.exposure/"degree-scenes.json"):
        ids=s["row_ids"]
        require(len(ids)==6 and sum(expected[rid]["draws"]>0 for rid in ids)==s["seen"],"bad degree exposure")
        item=dict(s)
        coordinates = {(expected[i]["view"], expected[i]["facet"]): i for i in ids}
        require(set(coordinates) == {(v, f) for v in VIEWS for f in PROBES}, "incomplete six-probe scene")
        worlds = {k: [coordinates[v, f] for v in views for f in PROBES] for k, views in GROUPS.items()}
        item["strict_by_arm"]={}
        for arm in ("E","F"):
            item["strict_by_arm"][arm]={k:all(scored[arm][i]["correct"] for i in rr) for k,rr in worlds.items()}
            require(item["strict_by_arm"][arm]["base+counter+sham"] == native_flags[arm][s["scene"]]["degree_changed_and_stable_all6"],
                    "disagreement with original per-scene six-question scoring")
        item["per_question"]=[{"id":i,"draws":expected[i]["draws"],"gold":original[i][0],
               **{arm:{"correct":scored[arm][i]["correct"],"raw":scored[arm][i]["raw"],
                       "three_class_ce":scored[arm][i]["three_class_ce"],"stop":scored[arm][i]["finish_reason"]}
                  for arm in ("E","F")}} for i in ids]
        scene_rows.append(item)
        for bucket in ("all_scenes","exposure/"+s["cohort"],"n_seen/"+str(s["seen"]),
                       "endpoint/"+s["rewire_class"],"endpoint/"+s["rewire_class"]+"/"+s["cohort"]):
            for key in worlds:
                buckets[bucket+"/"+key].append([item["strict_by_arm"][arm][key] for arm in ("E","F")])
            row_groups[bucket].extend(ids)
    result={}
    for k,ids in row_groups.items():
        result[k]={}
        for arm in ("E","F"):
            records=[scored[arm][i] for i in ids]
            confusion = defaultdict(Counter)
            for r in records:
                answer = r["terminal_answer"] if r["format_ok"] and r["finish_reason"] in ("eos","newline") else "invalid"
                confusion[r["answer"]][answer] += 1
            result[k][arm]={"strict":fraction([r["correct"] for r in records]),"strict_format":fraction([r["format_ok"] for r in records]),
                  "stop":dict(Counter(r["finish_reason"] for r in records)),
                  "strict_confusion": {gold: dict(counts) for gold, counts in confusion.items()},
                  "strict_by_view": {v: fraction([r["correct"] for r in records if r["view"] == v]) for v in VIEWS},
                  "conditional_answer_ce":sum(r["three_class_ce"] for r in records)/len(records)}
    a.out.mkdir(parents=True)
    with (a.out/"degree-scenes-scored.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for item in scene_rows:f.write(json.dumps(item,ensure_ascii=False,separators=(",",":"))+"\n")
    write(a.out/"summary.json",{"inputs":inputs,"draw_sha256":actual["E"]["draw_sha256"],"scene_group_metrics":{k:paired(v) for k,v in buckets.items()},
         "degree_question_metrics":result,"fit_rows_task_by_exposure":{k:paired(v) for k,v in by_task.items()},
         "per_scene_output_sha256":sha(a.out/"degree-scenes-scored.jsonl"),"scorer_sha256":sha(Path(__file__))})
    for k in ("all","partial","none"):print(k,paired(buckets["exposure/"+k+"/base+counter+sham"]))


if __name__=="__main__":main()
