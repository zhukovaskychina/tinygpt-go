"""Join the two local weights' completed raw results on exact historical question and scene identities."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import tarfile
import io

from replay_original_clean_twohop import DEFAULT,MODELS,check,read,write,sha


def load(root,arm,split):
    p=root/(arm+"-"+split)
    info=read(p/"inputs.json")
    verified=read(p/"verified.json")
    check(info["sha256"]["model"]==MODELS[arm] and sha(p/"raw.jsonl")==verified["raw_sha256"] and
          read(p/"summary.json")["raw_sha256"]==verified["raw_sha256"],"unverified raw source: "+str(p))
    records={r["id"]:r for r in map(json.loads,(p/"raw.jsonl").read_bytes().splitlines())}
    check(len(records)==verified["case_rows"]==4000,"missing rows")
    return records,verified


def counts(pairs):
    result=Counter("kept" if a and b else "lost" if a else "gained" if b else "neither" for a,b in pairs)
    return {k:result[k] for k in ("kept","lost","gained","neither")}


def compare(d1,d2):
    check(d1.keys()==d2.keys(),"different panel")
    groups=defaultdict(list)
    for rid,r in d1.items():
        s=d2[rid]
        check(all(r[k]==s[k] for k in ("group","view","question","answer","gold_ids")),"different paired row")
        groups[r["group"]].append((r,s))
    out={}
    for gold in ("all","是","否","无法确定"):
        ids=[k for k,r in d1.items() if gold=="all" or r["answer"]==gold]
        select=[g for g in groups.values() if gold=="all" or g[0][0]["answer"]==gold]
        out[gold]=dict(rows=counts((d1[i]["correct"],d2[i]["correct"]) for i in ids),
                       both_views=counts((all(x["correct"] for x,_ in group),all(y["correct"] for _,y in group)) for group in select),
                       changed_generated_rows=sum(d1[i]["output_ids"]!=d2[i]["output_ids"] or
                                                  d1[i]["finish_reason"]!=d2[i]["finish_reason"] for i in ids))
    return out


def run(root,child):
    summary={}
    by_model={}
    for s in ("seen","held"):
        a,ar=load(root,"S1024",s)
        b,br=load(root,child,s)
        by_model["S1024-"+s]=ar
        by_model[child+"-"+s]=br
        summary[s]=compare(a,b)
    write(root/"results.json",dict(ancestor="S1024",descendant=child,registered_models={k:MODELS[k] for k in ("S1024",child)},
                                  splits=by_model,same_question_change=summary))
    files=[root/k for k in ("registration.json","results.json","historical-review.json")]
    for m in ("S1024",child):
        for s in ("seen","held"):
            files.extend(root/(m+"-"+s)/k for k in ("raw.jsonl","inputs.json","summary.json","verified.json"))
        files.append(root/(m+".log"))
    files.extend([root/"historical/eval_binding_multihop.py",root/"historical-cpu-G6k-32/check.json",
                  root/"historical-cpu-G6k-32/raw.jsonl"])
    packet=root/"original-opened-clean-twohop-raw.tar.xz"
    with tarfile.open(packet,"x:xz",preset=6) as tar:
        for p in sorted(files):
            raw=p.read_bytes()
            info=tarfile.TarInfo(p.relative_to(root).as_posix())
            info.size=len(raw)
            tar.addfile(info,io.BytesIO(raw))
    with tarfile.open(packet) as tar:
        check(len(tar.getmembers())==len(files),"wrong archive inventory")
        import hashlib
        for p in files:
            check(hashlib.sha256(tar.extractfile(p.relative_to(root).as_posix()).read()).hexdigest()==sha(p),"archive readback failed")
    receipt=dict(archive=packet.name,bytes=packet.stat().st_size,sha256=sha(packet),result_sha256=sha(root/"results.json"),
                 members={p.relative_to(root).as_posix():sha(p) for p in sorted(files)})
    write(root/"release.json",receipt)
    print(json.dumps({k:r["both"] for k,r in by_model.items()}),receipt["sha256"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=DEFAULT)
    p.add_argument("--child",choices=("triad256","triad1000"),default="triad1000")
    a=p.parse_args()
    run(a.root,a.child)
