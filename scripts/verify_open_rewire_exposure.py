"""Check the name matcher against independent per-message Unicode windows and record the denominator at each depth."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path

from prepare_open_rewire import sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("audit","pack","bridge","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    first=json.loads((a.audit/"audit.json").read_bytes());mf=json.loads((a.bridge/"manifest.json").read_bytes())
    names=json.loads((a.pack/"names-by-scene.json").read_bytes());public={n:g for g,v in names.items() for n in v["public_novel"]["names"]}
    bylen=defaultdict(set)
    for n in public:bylen[len(n)].add(n)
    hits=set();files={}
    prior={Path(k.replace("\\","/")).name:v for k,v in first["source_files"].items()}
    for stage in mf["stages"]:
        path=a.bridge/f"train-{stage}.jsonl";expected=mf["files"][path.name];h=hashlib.sha256();nrow=0;found=set()
        with path.open("rb") as f:
            for raw in f:
                h.update(raw);nrow+=1
                for m in json.loads(raw)["messages"]:
                    t=m["content"]
                    for length,options in bylen.items():
                        found.update(t[i:i+length] for i in range(len(t)-length+1) if t[i:i+length] in options)
        if (h.hexdigest()!=expected["sha256"] or nrow!=expected["rows"] or prior[path.name]!=
                {"sha256":h.hexdigest(),"rows":nrow,"matched_aliases":len(found)}):raise ValueError("source or matcher disagreement")
        hits.update(found);files[path.name]={"sha256":h.hexdigest(),"rows":nrow,"literal_alias_hits":len(found)}
    groups={r["group"]:r["hops"] for r in map(json.loads,(a.pack/"cases.jsonl").read_bytes().splitlines())}
    blocked={public[n] for n in hits};keep=sorted(set(groups)-blocked)
    if len(hits)!=first["matched_names"] or keep!=(a.audit/"groups.txt").read_text(encoding="utf-8").splitlines():
        raise ValueError("eligible scenes differ")
    totals=Counter(groups.values());counts=Counter(groups[g] for g in keep)
    out={"method":"independent Unicode sliding window search within each individual user/assistant message",
         "files":files,"bridge_manifest_sha256":sha(a.bridge/"manifest.json"),"rewire_manifest_sha256":sha(a.pack/"manifest.json"),
         "rewire_cases_sha256":sha(a.pack/"cases.jsonl"),"names_by_scene_sha256":sha(a.pack/"names-by-scene.json"),
         "prior_aho_audit_sha256":sha(a.audit/"audit.json"),"groups_file_sha256":sha(a.audit/"groups.txt"),
         "matched_names":len(hits),"distinct_tested_public_names":len(public),"eligible_by_depth":{
             h:{"eligible":counts[h],"total":totals[h],"rows_both_name_views":counts[h]*24} for h in sorted(totals)}}
    a.out.write_bytes((json.dumps(out,ensure_ascii=False,indent=2)+"\n").encode())
    print(out["groups_file_sha256"],out["eligible_by_depth"])


if __name__=="__main__":main()
