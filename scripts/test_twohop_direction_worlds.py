from collections import Counter, defaultdict
import itertools
import random
import re
import unittest

from twohop_direction_worlds import geometry, invert_queries, printed_edges


def check_graph(g):
    ns=g["nodes"]
    worlds={}
    stats={}
    qnodes={n for _,p in g["queries"] for n in p}
    canonical=frozenset(tuple(sorted(e)) for e in g["edges"])
    if len(canonical)!=len(g["edges"]):raise ValueError("duplicate undirected slot")
    for w,edges in g["worlds"].items():
        if frozenset(tuple(sorted(e)) for e in edges)!=canonical:raise ValueError("undirected edges changed")
        adj={n:set() for n in ns};und={n:set() for n in ns}
        for n,o in edges:adj[n].add(o);und[n].add(o);und[o].add(n)
        def paths(x,y,seen):
            if x==y:return [(x,)]
            res=[]
            for z in adj[x]:
                if z in seen:raise ValueError("cycle")
                res.extend((x,*p) for p in paths(z,y,seen|{z}))
            return res
        for n in ns:paths(n,-1,{n})
        deg={n:(sum(n in a for a in adj.values()),len(adj[n])) for n in ns}
        stats[w]=tuple(deg[n] for n in sorted(qnodes)),dict(Counter(deg.values()))
        labels={}
        for c,(x,y) in g["queries"]:
            both=und[x]&und[y]
            if not both or x in und[y]:raise ValueError("wrong shared middle")
            f=paths(x,y,{x});r=paths(y,x,{y})
            if any(len(p)!=3 for p in f+r):raise ValueError("non-two-hop proof")
            if len(f+r)>1:raise ValueError("ambiguous proof")
            if not(f or r):
                for m in both:
                    if g["actual_blocked"]=="fork":
                        if not {x,y}<=adj[m]:raise ValueError("not a fork")
                    elif not all(m in adj[n] for n in (x,y)):raise ValueError("not a collider")
            labels[c]=("是" if f else "否" if r else "无法确定", tuple(f or r))
        worlds[w]=labels
    if any(v!=stats["base"] for v in stats.values()):raise ValueError("anchor degrees or global signature changed")
    if Counter(a for w in worlds.values() for a,_ in w.values())!=dict.fromkeys(("是","否","无法确定"),2):
        raise ValueError("unbalanced group")
    if g["kind"]=="path-sham":
        for c in ("forward","reverse"):
            if worlds["base"][c][0]!=worlds["sham"][c][0] or worlds["base"][c][1]==worlds["sham"][c][1]:
                raise ValueError("sham must preserve truth via a different middle")
            if worlds["cut"][c][0]!="无法确定":raise ValueError("not cut")
    else:
        if (worlds["base"]["loss"][0]=="无法确定" or worlds["cut"]["loss"][0]!="无法确定"
            or worlds["base"]["gain"][0]!="无法确定" or worlds["cut"]["gain"][0]=="无法确定"
            or worlds["base"]["stable"]!=worlds["cut"]["stable"]):raise ValueError("gain/loss/stability failure")
    return worlds


class DirectionTests(unittest.TestCase):
    def test_reachability_degrees_only_direction_edited(self):
        for kind,block,reverse,flip in itertools.product(("path-sham","gain-loss"),("fork","collider"),(False,True),(False,True)):
            with self.subTest(kind=kind,block=block,reverse=reverse,flip=flip):
                g=geometry(kind,blocked=block,reverse=reverse)
                if flip:g["queries"]=invert_queries(g)
                check_graph(g)

    def test_raw_positions_and_global_comparator_counts_for_every_layout_class_mask(self):
        for kind in ("path-sham","gain-loss"):
            g=geometry(kind)
            names=["名"+chr(0x4e00+i)*(1+i%3) for i in g["nodes"]]
            order=list(range(len(g["edges"])));random.Random(43).shuffle(order)
            classes=sorted(set(g["display_classes"]))
            for mask in itertools.product((False,True),repeat=len(classes)):
                swaps=[c for c,v in zip(classes,mask) if v]
                before=None
                for world in g["worlds"]:
                    facts=printed_edges(g,world,order=order,swap_classes=swaps)
                    text="".join(names[a]+"比"+names[b]+cmp+"。" for a,b,cmp in facts)
                    spans=tuple(tuple(m.span() for m in re.finditer(n,text)) for n in names)
                    signature=spans,Counter(c for a,b,c in facts)
                    self.assertEqual(signature,before or signature)
                    before=signature
                    self.assertEqual({(a,b) if c=="大" else (b,a) for a,b,c in facts},set(g["worlds"][world]))

    def test_detect_ineffective_cut_or_invalid_layout(self):
        g=geometry("gain-loss");g["worlds"]["cut"]=g["worlds"]["base"]
        with self.assertRaises(ValueError):check_graph(g)
        with self.assertRaises(ValueError):printed_edges(g,"base",order=[0])
        with self.assertRaises(ValueError):printed_edges(g,"base",swap_classes=["invalid"])


if __name__=="__main__":
    unittest.main()
