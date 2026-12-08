"""Exact graph fingerprints and reachability for the bounded offline two-hop course."""
from collections import defaultdict, deque
from itertools import permutations, product
import json
import hashlib


def reach(edges,a,b):
    neighbors=defaultdict(list)
    for u,v in edges:neighbors[u].append(v)
    queue=deque([(a,0)]);seen={a}
    while queue:
        now,k=queue.popleft()
        if now==b:return k
        for child in neighbors[now]:
            if child not in seen:
                seen.add(child);queue.append((child,k+1))
    return None


def unknown_type(edges,a,b):
    if not {a,b} <= {w for e in edges for w in e}:return 'missing-query-entity'
    fork={x for x,y in edges if y==a}&{x for x,y in edges if y==b}
    collider={y for x,y in edges if x==a}&{y for x,y in edges if x==b}
    if fork and collider:return 'fork-and-collider'
    if fork:return 'fork'
    if collider:return 'collider'
    weak=edges|{(v,u) for u,v in edges}
    d=reach(weak,a,b)
    return 'disconnected' if d is None else 'connected-other'


def canonical(worlds,vertices,roots=(),directed=True):
    """Exact minimum per deterministic color-refinement partition; includes isolated query nodes."""
    vs=sorted(vertices);n=len(vs)
    mats=[]
    for edges in worlds:
        mat=[[0]*n for _ in vs];index={v:i for i,v in enumerate(vs)}
        for u,v in edges:
            i,j=index[u],index[v];mat[i][j]=1
            if not directed:mat[j][i]=1
        mats.append(mat)
    colors=[roots.index(v)+1 if v in roots else 0 for v in vs]
    while True:
        sigs=[(colors[i],tuple(sorted((colors[j],tuple((m[i][j],m[j][i]) for m in mats)) for j in range(n)
                                       if any(m[i][j] or m[j][i] for m in mats)))) for i in range(n)]
        ids={sig:j for j,sig in enumerate(sorted(set(sigs)))}
        narrowed=[ids[sig] for sig in sigs]
        if len(set(colors))==len(ids):break
        colors=narrowed
    groups=[[i for i in range(n) if narrowed[i]==c] for c in sorted(set(narrowed))]
    minimum=None
    for parts in product(*(permutations(g) for g in groups)):
        order=sum(parts,())
        roles=tuple(roots.index(vs[i])+1 if vs[i] in roots else 0 for i in order)
        value=roles+tuple(m[i][j] for m in mats for i in order for j in order)
        if minimum is None or value<minimum:minimum=value
    return hashlib.sha256(bytes([n,len(mats),int(directed)])+bytes(minimum)).hexdigest()
