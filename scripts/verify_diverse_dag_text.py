"""Audit the printed small-DAG questions without importing a data generator."""
import argparse
import hashlib
import itertools
import json
import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/reasoning-diagnostics"
WORLDS = ("positive", "negative", "unknown")
REPS = ("base", "augmented")
CELLS = ("forward", "reverse")
FACT = re.compile(r"([^比。？]+)比([^比。？]+)([大小])")


def want(condition, context):
    if not condition:
        raise ValueError(str(context))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass(frozen=True)
class Text:
    rows: tuple
    words: tuple
    edges: frozenset
    roots: tuple
    literal_query: tuple


def parse(row):
    msgs = row["messages"]
    body, answer = (msg["content"] for msg in msgs)
    want([m["role"] for m in msgs] == ["user", "assistant"] and body == row["question"]
         and answer == "答案：" + row["answer"] + "。", row["id"])
    statements = body.split("。")
    want(statements.pop(0) == "请根据已知信息回答" and statements[-1].endswith("吗？"), body)
    statements[-1] = statements[-1][:-2]
    matches = [FACT.fullmatch(s) for s in statements]
    want(all(matches), body)
    facts = tuple(m.groups() for m in matches)
    def directed(f):
        a, b, word = f
        return (a, b) if word == "大" else (b, a)
    edges = frozenset(map(directed, facts[:-1]))
    names = tuple(sorted({n for e in edges for n in e}))
    want(len(edges) == len(facts) - 1 and all(a != b for a,b in edges), body)
    roots = directed(facts[-1])
    want(roots[0] in names and roots[1] in names and roots[0] != roots[1], body)
    return Text(facts[:-1], names, edges, roots, facts[-1])


def distance(edges, a, b):
    todo = deque([(a, 0)])
    seen = {a}
    while todo:
        n, d = todo.popleft()
        if n == b:
            return d
        for start, end in edges:
            if start == n and end not in seen:
                seen.add(end)
                todo.append((end, d + 1))
    return None


def signature(worlds, roots=(), undirected=False):
    """Exact graph canonicalization; edge colors keep joint worlds aligned under one bijection."""
    names = tuple(sorted({n for edges in worlds for edge in edges for n in edge}))
    n = len(names)
    index = {v:i for i,v in enumerate(names)}
    matrix = [[0] * n for _ in names]
    for j, edges in enumerate(worlds):
        for a,b in edges:
            x,y = index[a],index[b]
            matrix[x][y] |= 1 << j
            if undirected:
                matrix[y][x] |= 1 << j
    color = [roots.index(v) + 1 if v in roots else 0 for v in names]
    while True:
        signatures = [(color[i], tuple(sorted((color[j], matrix[i][j], matrix[j][i]) for j in range(n)))) for i in range(n)]
        codes = {s:k for k,s in enumerate(sorted(set(signatures)))}
        refined = [codes[s] for s in signatures]
        if len(set(refined)) == len(set(color)):
            color = refined
            break
        color = refined
    parts = defaultdict(list)
    for k,c in enumerate(color):
        parts[c].append(k)
    permutations = itertools.product(*(itertools.permutations(parts[c]) for c in sorted(parts)))
    tuples = (tuple(itertools.chain.from_iterable(p)) for p in permutations)
    return (n, min(bytes(matrix[i][j] for i in p for j in p) for p in tuples))


def degrees(t):
    return {v:(sum(b == v for a,b in t.edges), sum(a == v for a,b in t.edges)) for v in t.words}


def dag(t):
    return all(distance(t.edges, b, a) is None for a,b in t.edges)


def sets(path, strict):
    grouped = defaultdict(dict)
    names, qs = set(), set()
    counts, distances, blocker_types = Counter(), Counter(), Counter()
    with path.open(encoding="utf8") as f:
        for line in f:
            row = json.loads(line)
            pos = (row["representation"], row["world"], row["cell"])
            bucket = grouped[row["scene"]]
            want(pos not in bucket, row["id"])
            t = parse(row)
            a,b = t.roots
            forward = distance(t.edges,a,b)
            reverse = distance(t.edges,b,a)
            want(not (forward is not None and reverse is not None), row["id"])
            gold = "是" if forward is not None else ("否" if reverse is not None else "无法确定")
            want(gold == row["answer"], row["id"])
            if strict:
                want(dag(t) and (forward or reverse) in (2,None), row["id"])
                expected = "无法确定" if pos[1] == "unknown" else ("是" if (pos[1]=="positive") == (pos[2]=="forward") else "否")
                want(gold == expected, row["id"])
                want(len({len(v) for v in t.words}) == 1, row["id"])
                if pos == ("base","unknown","forward"):
                    neighbors = t.edges | frozenset((b,a) for a,b in t.edges)
                    common_sources = any((v,a) in t.edges and (v,b) in t.edges for v in t.words)
                    common_sinks = any((a,v) in t.edges and (b,v) in t.edges for v in t.words)
                    possibilities = {"fork":common_sources,"collider":common_sinks,
                                     "disconnected":distance(neighbors,a,b) is None}
                    want(possibilities.get(row["blocker"]), row["id"])
                    blocker_types[row["blocker"]] += 1
            counts[gold] += 1
            distances[f"{gold}/{forward if forward is not None else reverse}"] += 1
            names.update(t.words)
            qs.add(row["question"])
            bucket[pos] = t
    unrooted, rooted, free, flipped = set(), set(), set(), set()
    unknown_separation = Counter()
    by_size = Counter()
    for sid, rows in grouped.items():
        want(set(rows) == set(itertools.product(REPS, WORLDS, CELLS)), sid)
        view_root, view_free = [], []
        for rep in REPS:
            texts = [rows[(rep,w,"forward")] for w in WORLDS]
            for w,t in zip(WORLDS,texts):
                r = rows[(rep,w,"reverse")]
                u,v,op=t.literal_query
                want(r.rows == t.rows and r.roots == t.roots[::-1] and r.literal_query == (v,u,op), sid)
                want(t.literal_query == texts[0].literal_query, sid)
            all_edges = [t.edges for t in texts]
            singles = [signature([e],undirected=True) for e in all_edges]
            unrooted.update(singles)
            if strict:
                want(len(set(singles)) == 1 and len({signature([e]) for e in all_edges}) == 1, sid)
                facts = [tuple((len(a), len(b), op) for a,b,op in t.rows) for t in texts]
                want(all(degrees(t) == degrees(texts[0]) for t in texts) and len(set(facts)) == 1, sid)
                uu=texts[-1]
                if rep == REPS[0]:
                    d=distance(uu.edges | frozenset((b,a) for a,b in uu.edges), *uu.roots)
                    unknown_separation[str(d)] += 1
                    by_size[f"{len(uu.words)}n/{len(uu.edges)}e"] += 1
            key = signature(all_edges,texts[0].roots)
            view_root.append(key)
            view_free.append(signature(all_edges))
            flipped.add(signature([all_edges[1],all_edges[0],all_edges[2]],texts[0].roots[::-1]))
        want(view_root[0] == view_root[1] and view_free[0] == view_free[1], sid)
        if strict:
            want(set(rows[("base","positive","forward")].words).isdisjoint(rows[("augmented","positive","forward")].words), sid)
        rooted.add(view_root[0])
        free.add(view_free[0])
    return dict(scene_ids=set(grouped),queries=qs,names=names,skeletons=unrooted,rooted=rooted,unrooted_triples=free,
                mirrored_triples=flipped),dict(sha256=sha(path),scenes=len(grouped),rows=sum(counts.values()),distinct_questions=len(qs),
                names=len(names),gold=dict(counts),directed_distances=dict(distances),unrooted_undirected_single=len(unrooted),
                rooted_directed_triples=len(rooted),unrooted_directed_triples=len(free),unknown_undirected_distance=dict(unknown_separation),
                node_edge_counts=dict(by_size),unknown_blocker_counts=dict(blocker_types))


def crosscheck_vf2(files, inventory):
    import networkx as nx
    representatives = defaultdict(list)
    tags = defaultdict(set)
    checks = 0
    for key,path in files.items():
        with path.open(encoding="utf8") as f:
            for line in f:
                r=json.loads(line)
                if r["cell"] != "forward":
                    continue
                g=nx.Graph()
                g.add_edges_from(parse(r).edges)
                invariant=(len(g),tuple(sorted(d for _,d in g.degree())),tuple(sorted(len(v) for v in nx.connected_components(g))))
                options=representatives[invariant]
                for ix,ref in enumerate(options):
                    checks+=1
                    if nx.is_isomorphic(g,ref):
                        break
                else:
                    ix=len(options)
                    options.append(g)
                tags[(invariant,ix)].add(key)
    table={k:sum(k in seen for seen in tags.values()) for k in files}
    want(all(v==len(inventory[k]["skeletons"]) for k,v in table.items()), "VF2 disagrees with canonicalization")
    for seen in tags.values():
        want(len(seen)==1 or seen=={"degree80","old360"}, ("VF2 overlap",seen))
    return dict(networkx=nx.__version__,actual_isomorphism_comparisons=checks,distinct_skeletons=table)


def run(src,out,check_vf2):
    files={"train":src/"train.jsonl","dev":src/"dev.jsonl","old360":DATA/"small-query-triad-v1/train.jsonl",
           "degree80":DATA/"small-query-equal-degree-v1/open.jsonl"}
    inventory,table={},{}
    for k,p in files.items():
        inventory[k],table[k]=sets(p,k in ("train","dev"))
    want(table["old360"]["scenes"]==360 and table["degree80"]["scenes"]==80, "reference group count")
    pairs={}
    for left,right in (("train","dev"),("train","degree80"),("dev","degree80"),("train","old360"),("dev","old360")):
        a,b=inventory[left],inventory[right]
        counts={k:len(a[k]&b[k]) for k in a}
        counts["same_with_roots_and_positive_negative_swapped"]=len(a["mirrored_triples"] & b["rooted"])
        for key in ("queries","skeletons","rooted","unrooted_triples","same_with_roots_and_positive_negative_swapped"):
            want(counts[key]==0, (left,right,key,counts[key]))
        pairs[left+"/"+right]=counts
    vf2=crosscheck_vf2(files,inventory) if check_vf2 else None
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(dict(panels=table,overlaps=pairs,independent_vf2=vf2,
                       verifier_sha256=sha(Path(__file__))),f,indent=2,ensure_ascii=False)
        f.write("\n")
    print(out,sha(out))


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=DATA/"diverse-dag-twohop-v1")
    p.add_argument("--out",type=Path,default=ROOT/"out/diverse-dag-twohop-independent-20261202-v1/graph-audit.json")
    p.add_argument("--networkx",action="store_true",help="also check every undirected source graph using VF2")
    a=p.parse_args()
    run(a.source,a.out,a.networkx)
