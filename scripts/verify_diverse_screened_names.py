"""Recover the old/new DAG name map from printed Chinese; independently scan registered JSONL bodies."""
import argparse
from collections import Counter,defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from verify_diverse_dag_text import ROOT,DATA,parse,sha,want


OLD=DATA/"diverse-dag-twohop-v1/dev.jsonl"
NEW=DATA/"diverse-dag-twohop-screened-open-v1"
FREQ=DATA/"char-identity-course-v1/character-frequencies.json"


def mapping():
    read=lambda p:json.loads(p.read_bytes())
    freq=read(FREQ)
    old=list(map(json.loads,OLD.read_bytes().splitlines()))
    new=list(map(json.loads,(NEW/"dev.jsonl").read_bytes().splitlines()))
    want(len(old)==len(new)==648,"wrong number of actual prompts")
    groups=defaultdict(lambda:defaultdict(dict));chars=defaultdict(dict)
    bins=Counter()
    for a,b in zip(old,new,strict=True):
        want(all(a[k]==b[k] for k in ("id","scene","world","cell","representation","layout","blocker","answer")),a["id"])
        x,y=parse(a),parse(b)
        scene=a["scene"];rep=a["representation"];names=groups[scene][rep]
        for t,u in zip((*x.rows,x.literal_query),(*y.rows,y.literal_query),strict=True):
            want(t[2]==u[2],a["id"])
            for w1,w2 in zip(t[:2],u[:2],strict=True):
                want(len(w1)==len(w2) and w1!=w2 and names.setdefault(w1,w2)==w2,(a["id"],w1,w2))
                for c,d in zip(w1,w2,strict=True):
                    want(chars[scene].setdefault(c,d)==d and freq[c]["source_quartile"]==freq[d]["source_quartile"],(scene,c,d))
        want(len(set(names.values()))==len(names),scene)
    want(len(groups)==54, "scene count")
    oldnames=set();newnames=set()
    for scene,views in groups.items():
        want(set(views)=={"base","augmented"} and len(set(chars[scene].values()))==len(chars[scene]),scene)
        one,two=views.values()
        want(set(one.values()).isdisjoint(two.values()),scene)
        for m in views.values():
            for a,b in m.items():
                oldnames.add(a);newnames.add(b)
                for c in b:bins[freq[c]["source_quartile"]]+=1
    want(newnames.isdisjoint(oldnames),"original opened entity reused")
    return newnames,dict(old_sha256=sha(OLD),new_sha256=sha(NEW/"dev.jsonl"),character_frequencies_sha256=sha(FREQ),
                         rows=len(new),scenes=len(groups),old_names=len(oldnames),new_names=len(newnames),
                         character_quartiles=bins,scene_character_map_sizes=dict(Counter(map(len,chars.values()))))


def scan(paths,names):
    rows={}
    with TemporaryDirectory() as td:
        pattern=Path(td)/"registered-words.txt"
        # Any JSON unicode escape can spell part of a candidate; decode those lines as well.
        pattern.write_bytes(("\n".join(sorted(names))+"\n"+"\\u"+"\n").encode())
        lengths=sorted(set(map(len,names)))
        for p in sorted(set(paths)):
            p=p.resolve()
            want(p.is_file() and p.suffix in (".jsonl",".gz",".json",".txt") and p.is_relative_to(ROOT),"unexpected source "+str(p))
            want(not any(w in x.lower() for x in p.parts for w in ("sealed","reservation","final-held")),"private source")
            hits=set();matched=0;inspected=0
            target=p
            if p.suffix==".gz":
                target=Path(td)/"opened.jsonl"
                with gzip.open(p,"rb") as src,target.open("wb") as dst:shutil.copyfileobj(src,dst)
            cmd=["rg","--no-config","-a","--no-heading","--no-filename","--no-line-number","-F","-f",str(pattern),"--",str(target)]
            with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
                for line in proc.stdout:
                    inspected+=1
                    if p.suffix in (".jsonl",".gz"):
                        row=json.loads(line)
                        texts={m["content"] for m in row.get("messages",())}
                        texts.update(row[k] for k in ("question","answer","prompt","target","input","expected","gold_prefix")
                                     if isinstance(row.get(k),str))
                    else:
                        texts=[line.decode("utf8")]
                    want(texts,"no visible text in matching candidate "+str(p))
                    found={s[i:i+w] for s in texts for w in lengths for i in range(len(s)-w+1) if s[i:i+w] in names}
                    matched+=bool(found);hits.update(found)
                rc=proc.wait()
            want(rc in (0,1),("failed scan",p,rc))
            want(not hits,("new opened names appear in registered source",p,sorted(hits)[:5]))
            with p.open("rb") as stream:
                checksum=hashlib.file_digest(stream,"sha256").hexdigest()
            rows[p.relative_to(ROOT).as_posix()]=dict(sha256=checksum,possibly_matching_lines_decoded=inspected,
                                                      matching_visible_rows=matched,distinct_names_matched=len(hits))
    return rows


def run(dest):
    names,cert=mapping()
    receipt=NEW/"screening.json"
    source_spec=json.loads(receipt.read_bytes())["sources"]
    paths={ROOT/p for p in source_spec}
    # These sources cover the actual 144+4 treatment and its former small-graph counterpart.
    required={ROOT/"data/mixed-7m/v1/train.jsonl",DATA/"small-query-triad-visit-rename-v1/train.jsonl",
              DATA/"small-query-visit-premises-v1/train.jsonl",DATA/"diverse-dag-twohop-visits-v1/train.jsonl",
              DATA/"diverse-dag-twohop-visits-v1/premises/train.jsonl",DATA/"diverse-dag-twohop-v1/train.jsonl"}
    want(required<=paths,"incomplete active-course inventory")
    scans=scan(paths,names)
    want(all(scans[p]["sha256"]==registration["sha256"] for p,registration in source_spec.items()),"registered input hash changed")
    cert.update(screening_sha256=sha(receipt),physical_sources=len(scans),visible_bodies_checked=scans,verifier_sha256=sha(Path(__file__)))
    with dest.open("x",encoding="utf8") as f:json.dump(cert,f,ensure_ascii=False,indent=2)
    print(dest,sha(dest),len(scans),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"out/diverse-dag-twohop-independent-20261202-v1/clean-alias-open.json")
    run(p.parse_args().out)
