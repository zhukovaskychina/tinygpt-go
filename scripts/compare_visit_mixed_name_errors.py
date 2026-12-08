"""Classify identical mixed-length questions at two actual visit-renaming gates from archived native tokens."""
from collections import Counter,defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import tarfile

from measure_mixed_length_name_ends import MIX,classify,interpret
from prepare_small_query_triad import save
from verify_role_expansion import ROOT,records,require,sha

BASE=ROOT/"out/reasoning-expansion/clean-goal-20261201/triad-per-visit-name-comparison-v1"
OUT=ROOT/"out/per-visit-mixed-name-errors-20261202-v1"
SPLITS=("dev-known","dev-novel")
WEIGHTS={0:"8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b",
         1000:"b90ab032f45add5ba11ad3504e3d9aa7d7d42feb538208840b3a6def39f3fd45"}


def load(step):
    p=BASE/f"gate-{step}.tar.xz";info={};rows={};rawsha={};summary={}
    prefix=f"step-{step}/additional-names-mixed-length/attempt-1/"
    with tarfile.open(p,"r|xz") as tf:
        for entry in tf:
            if not entry.name.startswith(prefix) or not entry.isfile():continue
            name=entry.name[len(prefix):]
            if name=="inputs.json":
                info=json.load(tf.extractfile(entry))
            for split in SPLITS:
                if name==split+".summary.json":summary[split]=json.load(tf.extractfile(entry))
                if name==split+".raw.jsonl":
                    data=tf.extractfile(entry).read();rawsha[split]=hashlib.sha256(data).hexdigest()
                    loaded=[json.loads(line) for line in data.splitlines()]
                    rows[split]={r["id"]:r for r in loaded}
                    require(len(rows[split])==len(loaded),"duplicate native IDs")
    require(info["limit_pairs"]==0 and info["tokens"]==32 and info["model_sha256"]==WEIGHTS[step] and
            all(sha(MIX/(s+".jsonl"))==info["source_files"][s] and rawsha[s]==summary[s]["raw_sha256"] for s in SPLITS),
            "wrong native identity, question source or raw checksum")
    return rows,dict(archive_sha=sha(p),raw_sha=rawsha,model_sha=WEIGHTS[step])


def run():
    OUT.mkdir(exist_ok=False)
    before,p0=load(0);after,p1=load(1000)
    report={};examples=[]
    with gzip.GzipFile(filename=OUT/"same-question.jsonl.gz",mode="xb",mtime=0) as file:
        for split in SPLITS:
            cases={r["id"]:r for r in records(MIX/(split+".jsonl"))};a=before[split];b=after[split]
            require(cases.keys()==a.keys()==b.keys(),"incomplete join on exact native IDs")
            stats=defaultdict(lambda:dict(start=Counter(),end=Counter(),gained=Counter(),lost=Counter(),transition=Counter()))
            pairs=defaultdict(lambda:defaultdict(list))
            for rid,z in cases.items():
                x,y=a[rid],b[rid];g=z["answer"]
                l,r,_,slot,ans=interpret(z["question"]);other=r if g==l else l
                require(ans==g and all(t["question"]==z["question"] and t["answer"]==g and t["slot"]==slot and t["gold_ids"]==x["gold_ids"] for t in (x,y)),
                        "same question/answer/slot prerequisite failed")
                v0,text0=classify(x,other);v1,text1=classify(y,other)
                task="copy" if slot.startswith("copy") else "role" if slot in ("larger","smaller") else "position"
                combo,rarity=z["profile"].split("/")
                length=str(len(g));relative="shorter" if len(g)<len(other) else "longer"
                entry=dict(id=rid,split=split,task=task,profile=z["profile"],length=int(length),relative=relative,gold=g,other=other,
                           prompt=z["question"],before=text0,after=text1,start=v0,end=v1)
                file.write((json.dumps(entry,ensure_ascii=False)+"\n").encode())
                if v0=="exact" and v1!="exact" and len([e for e in examples if e["split"]==split and e["task"]==task and e["end"]==v1])<3:
                    examples.append(entry)
                for tag in ("all",task,task+"/length-"+length,task+"/"+rarity,task+"/"+relative,
                            task+"/"+rarity+"/length-"+length,task+"/"+combo+"/"+rarity,task+"/slot-"+slot):
                    zt=stats[tag];zt["start"][v0]+=1;zt["end"][v1]+=1;zt["transition"][v0+"/"+v1]+=1
                    if v0=="exact" and v1!="exact":zt["lost"][v1]+=1
                    if v1=="exact" and v0!="exact":zt["gained"][v0]+=1
                for tag in (task,"all"):
                    pairs[tag][x["group"]].append((v0=="exact",v1=="exact"))
            def groupcount(groups):
                out=Counter()
                for vals in groups.values():
                    both0=all(v[0] for v in vals);both1=all(v[1] for v in vals)
                    out["scenes"]+=1;out["start_exact"]+=both0;out["end_exact"]+=both1
                    out["lost"]+=both0 and not both1;out["gained"]+=both1 and not both0
                return dict(out)
            report[split]=dict(rows=len(cases),strata=stats,groups={k:groupcount(v) for k,v in pairs.items()})
    save(OUT/"summary.json",dict(before=p0,after=p1,classifier_sha256=sha(ROOT/"scripts/measure_mixed_length_name_ends.py"),
          script_sha256=sha(Path(__file__)),paired_rows_sha256=sha(OUT/"same-question.jsonl.gz"),reports=report,examples=examples))
    print(sha(OUT/"summary.json"),flush=True)


if __name__=="__main__":
    run()
