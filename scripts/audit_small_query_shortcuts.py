"""Check how much of the opened small-graph curriculum transfers without binding two facts."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import re


LABELS=("是","否","无法确定")
FACT=re.compile(r"([^比]+)比([^比]+)([大小])")
QUESTION=re.compile(r"([^比]+)比([^比]+)([大小])吗？")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def features(text):
    intro,*sentences,last=text.split("。")
    if intro!="请根据已知信息回答":
        raise ValueError("unexpected instruction")
    a,b,query=QUESTION.fullmatch(last).groups()
    counts=Counter()
    relations=Counter()
    roles=defaultdict(Counter)
    for sentence in sentences:
        left,right,relation=FACT.fullmatch(sentence).groups()
        counts.update((left,right))
        relations[relation]+=1
        large,small=(left,right) if relation=="大" else (right,left)
        roles[large]["larger"]+=1
        roles[small]["smaller"]+=1
    if not counts[a] or not counts[b]:
        raise ValueError("a queried endpoint is absent")
    larger,smaller=(a,b) if query=="大" else (b,a)
    return {
        "query-surface":(query,len(a),len(b)),
        "global-counts":(len(sentences),len(counts),tuple(sorted(counts.values())),relations["大"]),
        "endpoint-frequency":(len(sentences),counts[larger],counts[smaller]),
        "endpoint-roles":(len(sentences),roles[larger]["larger"],roles[larger]["smaller"],
                          roles[smaller]["larger"],roles[smaller]["smaller"])}


def read(path):
    with path.open(encoding="utf8") as stream:
        return [json.loads(line) for line in stream]


def guess(counts):
    return max(LABELS,key=lambda label:counts[label])


def compare(train,opened):
    tables=defaultdict(lambda:defaultdict(Counter))
    for row in train:
        for name,key in features(row["question"]).items():
            tables[name][key][row["answer"]]+=1
    scores=defaultdict(Counter)
    groups=defaultdict(lambda:defaultdict(list))
    oracle=defaultdict(lambda:defaultdict(Counter))
    raw=[]
    for row in opened:
        stage=row["layout"]
        answers={}
        for name,key in features(row["question"]).items():
            counts=tables[name].get(key,{})
            prediction=guess(counts) if counts else LABELS[0]
            answers[name]=prediction
            for bucket in (stage,"all"):
                result=scores[bucket,name]
                result.update(n=1,correct=int(prediction==row["answer"]),unseen=int(not counts))
                groups[bucket,name][row["scene"]].append(prediction==row["answer"])
                oracle[bucket,name][key][row["answer"]]+=1
        raw.append(dict(id=row["id"],gold=row["answer"],predictions=answers))
    report={}
    for (bucket,name),stats in scores.items():
        scenes=groups[bucket,name]
        report.setdefault(bucket,{})[name]={**stats,"scenes":len(scenes),"all12":sum(all(v) for v in scenes.values()),
            "open_oracle_rows_upper_bound":sum(max(c.values()) for c in oracle[bucket,name].values())}
    return report,raw


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("pack","out"):
        p.add_argument("--"+name,required=True,type=Path)
    args=p.parse_args()
    manifest=json.loads((args.pack/"manifest.json").read_bytes())
    sources={part:digest(args.pack/part) for part in ("train.jsonl","open.jsonl")}
    if any(manifest["files"][part]["sha256"]!=v for part,v in sources.items()):
        raise ValueError("modified training or open source")
    report,rows=compare(read(args.pack/"train.jsonl"),read(args.pack/"open.jsonl"))
    args.out.mkdir(parents=True,exist_ok=False)
    raw=args.out/"predictions.jsonl"
    with raw.open("x",encoding="utf8",newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row,ensure_ascii=False)+"\n")
    result={"source_sha256":sources,"script_sha256":digest(Path(__file__)),"raw_sha256":digest(raw),
            "fit_uses_open_labels":False,"oracle_upper_bound_uses_open_labels":True,"scores":report}
    (args.out/"summary.json").write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf8")
    print(json.dumps(report,ensure_ascii=False))


if __name__=="__main__":
    main()
