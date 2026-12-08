"""Training-data geometry for K's orientation controls. No dependency on a trainer, parser, or model."""


def geometry(kind, *, blocked="collider", reverse=False):
    """Return fixed undirected print slots, ordered directed worlds, and greater-than queries.

    edges[k]=(left,right) is a fixed undirected slot. worlds[w][k]=(greater,lesser).
    queries contains (cell, (greater_claim, lesser_claim)). Use printed_edges to retain offsets.
    reverse reverses all directed facts and each corresponding query, preserving labels.
    For balanced gold polarity use invert_queries (or swap every query in a scene at render time).
    """
    if kind not in ("path-sham","gain-loss") or blocked not in ("fork","collider"):
        raise ValueError("unknown direction-control family")
    world_names = ("base","cut","sham") if kind=="path-sham" else ("base","cut")
    segments = []
    if kind=="path-sham":
        # Two independent possible intermediaries for the *same* pair (2,5).
        # The independent mirror paths replace each disabled traversal elsewhere.
        segments.extend([
            ((0,2,3,5,6), ("through",blocked,blocked)),
            ((1,2,4,5,7), (blocked,blocked,"through")),
            ((8,9,10,11,12), (blocked,"through","through")),
            ((13,14,15,16,17), ("through","through",blocked)),
        ])
        queries=(("forward",(2,5)),("reverse",(5,2)))
        layers=(0,0,1,2,2,3,4,4,0,1,2,3,4,0,1,2,3,4)
    else:
        # The two active paths share only their start; all three query pairs remain weakly connected.
        segments.extend([
            ((0,2,3,4,5), ("through",blocked)),
            ((1,2,6,7,8), (blocked,"through")),
            ((9,10,11,12,13), ("through","through")),
            ((14,15,16), ("through",blocked)),
            ((17,18,19), (blocked,"through")),
        ])
        queries=(("loss",(2,4)),("gain",(2,7)),("stable",(12,10)))
        layers=(0,0,1,2,3,4,2,3,4,0,1,2,3,4,0,1,2,0,1,2)
    edges=[]; classes=[]; worlds={w:[] for w in world_names}
    for nodes, conditions in segments:
        for i, (a,b) in enumerate(zip(nodes,nodes[1:])):
            edges.append((a,b))
            # Shared display orientation by path length and offset; mirrored switches cancel.
            classes.append((len(nodes),i))
            for w,state in zip(world_names,conditions):
                half=(len(nodes)-1)//2
                change = state=="collider" and i>=half or state=="fork" and i<half
                worlds[w].append((b,a) if change!=bool(reverse) else (a,b))
    if reverse:
        queries=tuple((cell,(b,a)) for cell,(a,b) in queries)
    actual_blocked = ("fork" if blocked=="collider" else "collider") if reverse else blocked
    return {"kind":kind,"blocked":blocked,"actual_blocked":actual_blocked,"reverse":bool(reverse),"nodes":tuple(range(len(layers))),
            "layers":layers,"edges":tuple(edges),"display_classes":tuple(classes),
            "worlds":{w:tuple(es) for w,es in worlds.items()},"queries":queries}


def printed_edges(scene, world, *, order=None, swap_classes=()):
    """Return (left,right,大|小); hold order/swap_classes fixed across worlds in each representation."""
    slots=scene["edges"];order=tuple(range(len(slots))) if order is None else tuple(order)
    swapped=set(swap_classes)
    if sorted(order)!=list(range(len(slots))) or not swapped<=set(scene["display_classes"]):
        raise ValueError("invalid display permutation or orientation class")
    clauses=[]
    for j in order:
        a,b=slots[j]
        if scene["display_classes"][j] in swapped:a,b=b,a
        cmp="大" if (a,b)==scene["worlds"][world][j] else "小"
        clauses.append((a,b,cmp))
    return clauses


def invert_queries(scene):
    return tuple((cell,(b,a)) for cell,(a,b) in scene["queries"])
