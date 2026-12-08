"""Freeze three-answer interventions on a single directed skeleton with fixed real-name degrees."""
import argparse
from collections import defaultdict
import random
from pathlib import Path
from tempfile import TemporaryDirectory

from prepare_small_query_triad import DEFAULT as EARLIER, INTRO, WIDTHS, WORLDS, indexed, pick_names, protect, save, sources
from prepare_depth_course import raw
from seal_name_corpus import screen
from verify_role_expansion import DIAG, ROOT, read, require, sha

DEFAULT=DIAG/"small-query-equal-degree-v1"
SEED="small-query-equal-degree-v1-20261202"
STAGES=("direct5","two6")


def different_order(keys,rng,others):
    while True:
        order=rng.sample(keys,len(keys))
        if order not in others:
            return order


def make(stage,i,split,cohort,pool,rng,skip):
    # 0=s, 1=u, 2=v, 3=w. End=sink 4 in direct5. In two6, 4=t and 5=z.
    if stage=="direct5":
        edges=[(0,1),(1,2),(2,4),(0,3),(3,4)]
        b,off=2,3
    else:
        edges=[(0,1),(1,2),(2,3),(3,4),(0,5),(5,4)]
        b,off=3,5
    n=5 if stage=="direct5" else 6
    j=i%20
    reverse=(j%2+j//4)%2
    small=(j//2+j//4)%2
    width=WIDTHS[j%4]
    lengths=[int(width)]*n if width!="mixed" else (rng.sample([2,3,4],3)*2)[:n]
    names=pick_names(pool,lengths,rng,skip)
    alias=pick_names(pool,lengths,rng,skip|set(names))
    anchor=(b,1) if reverse else (1,b)
    # Semantic role permutations change only names at internal degree-(1,1) vertices.
    placements=[]
    for world in WORLDS:
        perm=list(range(n))
        if world=="negative":
            perm[1],perm[b]=perm[b],perm[1]
        if world=="unknown":
            perm[b],perm[off]=perm[off],perm[b]
            if (j//2+j%2)%2:
                perm[1],perm[off]=perm[off],perm[1]
        placements.append(perm)
    if reverse:
        edges=[(bb,aa) for aa,bb in edges]
    mask=[rng.randrange(2) for _ in edges]
    edge_ids=list(range(len(edges)))
    first=different_order(edge_ids,rng,[])
    aug=different_order(edge_ids,rng,[first])
    sham=different_order(edge_ids,rng,[first,aug])
    sid=f"eq-{split}-{stage}-{i:03d}"
    main=[]
    stable=[]
    primary_orders={"base":first,"augmented":aug,"sham":sham}
    for rep,ns in (("base",names),("augmented",alias),("sham",names)):
        for world,perm in zip(WORLDS,placements):
            body=INTRO
            for edge_id in primary_orders[rep]:
                a,bb=edges[edge_id]
                a,bb=perm[a],perm[bb]
                if mask[edge_id]:
                    a,bb=bb,a
                body+=ns[a]+"比"+ns[bb]+("小" if mask[edge_id] else "大")+"。"
            for back,cell in enumerate(("forward","reverse")):
                a,bb=anchor if not (small^back) else anchor[::-1]
                q=body+ns[a]+"比"+ns[bb]+("小" if small else "大")+"吗？"
                gold="无法确定" if world=="unknown" else "是" if (world=="positive")!=bool(back) else "否"
                row=dict(id=f"{sid}/{rep}/{world}/{cell}",scene=sid,group=f"{sid}/{rep}",representation=rep,
                         view=rep,world=world,cell=cell,counterfactual_group=f"{sid}/{rep}/{cell}",stage=stage,
                         edit={"base":"base","augmented":"rename-and-shuffle","sham":"shuffle-only"}[rep],
                         cohort=cohort,width=width,style=width,slot="label",hops=(1 if stage=="direct5" else 2),
                         blocker="collider" if reverse else "fork",question=q,answer=gold,
                         messages=[dict(role="user",content=q),dict(role="assistant",content="答案："+gold+"。")])
                (stable if rep=="sham" else main).append(row)
    meta=dict(scene=sid,stage=stage,cohort=cohort,names={"base":names,"augmented":alias},orders=primary_orders)
    return main,stable,meta


def build(out):
    require(not out.exists(),"choose a fresh destination")
    names,public,locks=sources()
    previous=read(EARLIER/"manifest.json")
    require(sha(EARLIER/"manifest.json")=="45abb256100e3bb7c648d2e5aa9397028a901ab3af16bc4ffa05de2a18a89b60",
            "wrong original small-course release")
    earlier_open=set(read(EARLIER/"opened-novel-names.json"))
    names=protect(names,earlier_open)
    public=public-earlier_open
    public={n for n in public if not any(n[i:j] in earlier_open for i in range(len(n)) for j in range(i+2,len(n)+1))}
    pool=indexed(names)
    pub=indexed(public)
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        d=Path(temp)/"packet"
        d.mkdir()
        streams={k:(d/(k+".jsonl")).open("xb") for k in ("train","fit","open","fit-sham","open-sham")}
        plans=[]
        unseen=set()
        index=[]
        try:
            for stage in STAGES:
                rng=random.Random(f"{SEED}/{stage}/train")
                selected={j+40*rng.randrange(3) for j in range(40)}
                visible=set()
                for i in range(120):
                    rows,stable,plan=make(stage,i,"train","train_source",pool,rng,set())
                    plans.append(plan)
                    visible.update(n for ns in plan["names"].values() for n in ns)
                    data=b"".join(map(raw,rows))
                    streams["train"].write(data)
                    index.append(dict(scene=plan["scene"],stage=stage,first_row_0based=len(index)*12,rows=12))
                    if i in selected:
                        streams["fit"].write(data)
                        streams["fit-sham"].write(b"".join(map(raw,stable)))
                known=indexed(visible)
                rng=random.Random(f"{SEED}/{stage}/open")
                for i in range(40):
                    novel=i>=20
                    rows,stable,plan=make(stage,i,"open","public_novel" if novel else "familiar",
                                          pub if novel else known,rng,unseen if novel else set())
                    plans.append(plan)
                    if novel:
                        unseen.update(n for ns in plan["names"].values() for n in ns)
                    streams["open"].write(b"".join(map(raw,rows)))
                    streams["open-sham"].write(b"".join(map(raw,stable)))
        finally:
            for f in streams.values():
                f.close()
        require(not screen(unseen,[ROOT/p for p in locks["additional_training_sources"]]+[EARLIER/"train.jsonl",d/"train.jsonl"]),
                "opened spelling occurred in new training data")
        save(d/"train-index.json",index)
        save(d/"scenes.json",plans)
        save(d/"opened-novel-names.json",sorted(unseen))
        files={p.name:{"sha256":sha(p)} for p in sorted(d.iterdir())}
        for k in streams:
            cases=240 if k=="train" else 80
            files[k+".jsonl"].update(scenes=cases,rows=cases*(6 if "sham" in k else 12))
        save(d/"manifest.json",dict(schema="small-query-equal-degree-v1",deployment=False,seed=SEED,
             files=files,source_names=locks,earlier_small_triads=previous["files"],
             generator_sha256=sha(Path(__file__)),name_and_render_helpers_sha256=sha(Path(__file__).with_name("prepare_small_query_triad.py"))))
        d.rename(out)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=DEFAULT)
    build(parser.parse_args().out)
