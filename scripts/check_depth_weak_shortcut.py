"""Measure connectivity and undirected-distance shortcuts on every printed old depth question."""
import argparse
from collections import Counter, defaultdict, deque
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from depth_course_format import INTRO, read_plans, rows
from prepare_depth_course import sha


def distance(adj, start, end):
    seen = {start}
    queue = deque([(start, 0)])
    while queue:
        u, depth = queue.popleft()
        if u == end:
            return depth
        for v in adj.get(u, ()):
            if v not in seen:
                seen.add(v)
                queue.append((v, depth+1))
    return None


@lru_cache(maxsize=256)
def facts(prefix):
    undirected = defaultdict(set)
    for clause in prefix.removeprefix("【推理】").removeprefix(INTRO).split("。"):
        if clause[-1] not in "大小":
            raise ValueError("unrecognized printed comparison")
        a, b = clause[:-1].split("比")
        undirected[a].add(b)
        undirected[b].add(a)
    return undirected


def count(source, h):
    counts = Counter()
    for r in source:
        prefix, query = r["question"].rsplit("。", 1)
        a,b = query[:-3].split("比")
        graph = facts(prefix)
        if a not in graph or b not in graph or query[-3:] not in ("大吗？", "小吗？"):
            raise ValueError("unknown endpoint or question template")
        d = distance(graph, a, b)
        unknown = r["answer"] == "无法确定"
        counts["rows"] += 1
        counts["unknown" if unknown else "known"] += 1
        counts["binary_unknown_correct"] += unknown == (d is None)
        counts["known_exact_h"] += not unknown and d == h
        counts["unknown_disconnected"] += unknown and d is None
    return dict(counts)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pack",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    mf=a.pack/"manifest.json"
    manifest=json.loads(mf.read_bytes())
    result={"pack_sha256":sha(mf),"audit_sha256":sha(Path(__file__)),"depths":{}}
    for h in range(3,10):
        stage=manifest["depths"][str(h)]
        stats={}
        for split in ("train","fit","open"):
            path=a.pack/stage[split]["file"]
            if sha(path)!=stage[split]["sha256"]:
                raise ValueError("old input changed")
            if split=="train":
                with path.open("rb") as f:
                    stats[split]=count(map(json.loads,f),h)
            else:
                stats[split]=count((r for p in read_plans(path) for c in p["names"] for r in rows(p,c)),h)
            s=stats[split]
            if (s["known_exact_h"],s["unknown_disconnected"],s["binary_unknown_correct"])!=(s["known"],s["unknown"],s["rows"]):
                raise ValueError((h,split,s))
        print(h,stats,flush=True)
        result["depths"][h]=stats
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,ensure_ascii=False,indent=2);f.write("\n")


if __name__=="__main__":
    main()
