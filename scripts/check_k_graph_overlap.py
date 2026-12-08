"""Cross-check K's named graph/query overlap after removing fact order, prompt and comparison wording."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from audit_k_twohop_printed_worlds import DIAG, H, PACK, PATTERN, ROOT, LABELS, neighbors, parse, shortest
from verify_role_expansion import records, require, sha


def norm(text):
    # A graph is a directed edge set and a comparison in the canonical greater-than direction.
    parts=text.removeprefix("【推理】").split("。")
    last=parts[-1].removeprefix("由这些比较可知，")
    if not last.endswith("吗？"):
        return None
    q=PATTERN.fullmatch(last[:-2])
    if q is None:
        return None
    clauses=[m.groups() for sentence in parts[:-1] if (m:=PATTERN.fullmatch(sentence))]
    if not clauses:
        return None
    def ordered(k):
        l,r,c=k
        return (l,r) if c=="大" else (r,l)
    return tuple(sorted(ordered(k) for k in clauses)),ordered(q.groups())


def digest(k):
    return hashlib.sha256(json.dumps(k,ensure_ascii=False,separators=(",",":")).encode()).digest()


def main(out):
    require(not out.exists(),"output exists")
    native={};cases={};projections={}
    for split in ("train","open"):
        cases[split]=set();count=Counter()
        for row in records(PACK/(split+".jsonl")):
            p=parse(row["question"]);x,y,c=p.query
            if c=="小":x,y=y,x
            key=norm(row["question"])
            require(key==(tuple(sorted(p.edges)),(x,y)),"normalizers disagree")
            cases[split].add(digest(key))
            edges=[*p.edges,*((v,u) for u,v in p.edges)]
            undirected=shortest(edges,x,y)
            adj=neighbors(edges);mid=adj[x]&adj[y]
            require(bool(undirected)==bool(mid)==bool(p.path),"a directional fork or unmatched path exists")
            if undirected:require(len(undirected)==3 and len(mid)==1,"not exactly one undirected shared middle")
            count["known" if undirected else "unknown"]+=1
        projections[split]=dict(count)
    overlaps=len(cases["train"]&cases["open"])
    require(overlaps==0,"named query graph from training occurs on K open")
    old=[H/"tiny-fit/degree-control-fit.jsonl",H/"remainder/degree-control-fit.jsonl",
         DIAG/"entity-bridge-course-v2/degree-control-dev.jsonl",DIAG/"entity-bridge-course-v2/train-broken.jsonl",
         DIAG/"open-degree-rewire-v1/cases.jsonl"]
    counters={}
    for path in old:
        n=0;hits=Counter();textual=Counter();attempts=0
        for r in records(path):
            if r.get("answer") not in LABELS:continue
            result=norm(r["question"])
            if result is None:continue
            attempts+=1
            key=digest(result)
            for split,keys in cases.items():hits[split]+=key in keys
        require(not any(hits.values()),"named graph in old bridge packet")
        if path.name.startswith("degree-control") or path.parent.name=="open-degree-rewire-v1":
            require(attempts==sum(1 for r in records(path)),"incomplete frozen degree-query check")
        counters[path.relative_to(ROOT).as_posix()]={"rows_with_full_comparison_question":attempts,
                                                    "named_graph_query_hits":dict(hits),"sha256":sha(path)}
    result={"canonical_key":"sorted named directed evidence and normalized greater-than query; names and edge endpoints preserved",
            "K_train_open_overlap":overlaps,"distinct_K_normalized_queries":{k:len(v) for k,v in cases.items()},"previous":counters,
            "component_membership_equals_known":projections,
            "caveat":"Every known query has exactly one undirected common middle. Each unknown query crosses two weak components."}
    with out.open("x",encoding="utf8",newline="\n") as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write("\n")
    print("verified",sha(out))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);main(p.parse_args().out)
