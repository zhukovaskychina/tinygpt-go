"""Create opened, matched-length nested aliases from observed character frequency strata."""
import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

from depth_name_isolation import possible_reserved
from seal_name_corpus import inventory,screen
from prepare_matched_binding_names import CHAR, ROOT, digest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--names",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.out.exists(): raise FileExistsError(a.out)
    original=json.loads(a.names.read_bytes())
    fam=sorted(n for n in original["familiar"] if not possible_reserved(n))
    frequencies=CHAR/"character-frequencies.json"
    rank={c:r["source_quartile"] for c,r in json.loads(frequencies.read_bytes()).items()}
    buckets=defaultdict(list)
    for n in fam:
        for i,c in enumerate(n):
            buckets[i==0,rank[c]].append(c)
    rng=random.Random(2026120332)
    used=set(original["public_novel"])|set(original["familiar"])
    def new(w,short=0):
        for _ in range(2000):
            m={}
            for i,c in enumerate(w):
                if c not in m:
                    m[c]=rng.choice(buckets[i==0,rank[c]])
            x="".join(m[c] for c in w)
            values={x,x[:short]} if short else {x}
            if len(set(m.values()))==len(m) and not possible_reserved(x) and not values&used:
                used.update(values)
                return x
        raise ValueError("cannot match source character frequencies")
    names=set(fam)
    pairs=[(n[:k],n) for n in fam for k in range(2,len(n)) if n[:k] in names]
    groups=defaultdict(list)
    for x,y in pairs: groups[len(x),len(y)].append((x,y))
    newpairs=[]
    for shape in ((2,3),(2,4),(3,4)):
        for _ in range(3500):
            x,y=rng.choice(groups[shape]); w=new(y,len(x))
            newpairs.append([x,y,w[:len(x)],w])
    filler=[[n,new(n)] for n in fam for _ in range(3)]
    candidates={n for row in newpairs for n in row[2:]}|{y for x,y in filler}
    paths=inventory()
    # The public name registry was generated after the prior inventory. Only text
    # surfaces are eligible; model checkpoint arrays and private directories are excluded.
    paths=sorted(set(paths)|{a.names.resolve(),ROOT/"out/open-rewire-source-audit-20261202-v1/names.json"})
    if any("sealed" in comp.lower() for path in paths for comp in path.relative_to(ROOT).parts[:-1]):
        raise ValueError("private input in opened inventory")
    inventory_hashes={str(path.relative_to(ROOT).as_posix()):digest(path) for path in paths}
    hits=screen(candidates,paths)
    kept=[r for r in newpairs if not set(r[2:])&hits]
    filler=[r for r in filler if r[1] not in hits]
    out={"schema":"new-open-nested-names-v1","seed":2026120332,"source_names_sha256":digest(a.names),
         "frequency_sha256":digest(frequencies),"selector_sha256":digest(Path(__file__)),
         "matching":"same length, repeated-character positions and observed per-character source frequency quartile as matched familiar name",
         "candidate_complete_names":len(candidates),"known_text_hits_removed":len(hits),
         "files_screened":len(paths),"bytes_screened":sum(q.stat().st_size for q in paths),
         "screened_files_sha256":inventory_hashes,"nested_families":kept,"fillers":filler,
         "private_files_read":0,"reserved_isolation":"all possible 3-character reserved stem forms rejected"}
    a.out.write_bytes((json.dumps(out,ensure_ascii=False,separators=(",",":"))+"\n").encode())
    print(len(kept),len(filler),len(paths),out["bytes_screened"],digest(a.out),flush=True)


if __name__=="__main__":
    main()
