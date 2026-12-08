"""Build K-v2 with exactly half topological rewiring and half direction-only counterfactuals."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory

import prepare_twohop_paired_structures as v1
from audit_held_name_exposure import NameMatcher
from audit_k_twohop_printed_worlds import parse
from twohop_direction_worlds import geometry, invert_queries, printed_edges
from verify_role_expansion import records, require, read, sha


ROOT=v1.ROOT;OLD=v1.DIAG/"twohop-paired-structure-k-v1"
SEED="paired-directions-k-v2-20261202"


def bytes_row(r):
    return (json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n").encode()


def broad_names():
    pools,matcher,locks=v1.freeze_names()
    opened={n for r in records(OLD/"open.jsonl") for n in parse(r["question"]).nodes}
    multi={n for n in opened if len(n)>1}
    require((len(multi),len(opened-multi))==(1470,40),"old open names changed")
    forbid=NameMatcher(sorted(multi))
    pools={k:[n for n in names if not any(forbid.hits(n))] for k,names in pools.items()}
    require(all(len(v)>=40 for v in pools.values()),"need 40 distinct names for disjoint renaming")
    return pools,(matcher,forbid),{**locks,"old_K_open":sha(OLD/"open.jsonl"),"old_K_train":sha(OLD/"train.jsonl")}


def draw_aliases(geo,width,edit,rng,pools):
    pattern=[2,3,4];rng.shuffle(pattern)
    lengths=[pattern[j%3] if width=="mixed" else int(width) for j in geo["layers"]]
    base=v1.draw_names(lengths,pools,rng)
    if edit in ("rename-disjoint","rename-and-shuffle"):
        other=v1.draw_names(lengths,pools,rng,base)
    else:
        other=base.copy()
        if edit=="rename-within":
            for length in set(lengths):
                indices=[i for i,l in enumerate(lengths) if l==length];rng.shuffle(indices)
                for i,j in enumerate(indices):other[j]=base[indices[(i+1)%len(indices)]]
    if any(x!=y and x in y for ns in (base,other) for x in ns for y in ns):return None
    return base,other


def directed(sid,kind,edit,width,block,sign,extended,long,tagged,rng,pools):
    reverse=bool(extended)
    nominal=("fork" if block=="collider" else "collider") if reverse else block
    geo=geometry(kind,blocked=nominal,reverse=reverse)
    require(geo["actual_blocked"]==block,"unbalanced actual orientation family")
    ns=draw_aliases(geo,width,edit,rng,pools)
    if ns is None:return None
    base_order=list(range(len(geo["edges"])));rng.shuffle(base_order)
    aug_order=base_order.copy()
    if edit=="reverse-facts":aug_order.reverse()
    if edit=="rename-and-shuffle":
        while aug_order==base_order:rng.shuffle(aug_order)
    classes=[k for k in sorted(set(geo["display_classes"])) if rng.randrange(2)]
    roster=list(geo["nodes"]);rng.shuffle(roster)
    small=rng.randrange(2)
    queries=invert_queries(geo) if sign else geo["queries"]
    values=[]
    for rep,order,names in zip(("base","augmented"),(base_order,aug_order),ns):
        prefix=("【推理】" if tagged else "")+(v1.LONG+"、".join(names[n] for n in roster)+"。" if long else v1.INTRO)
        for w,edges in geo["worlds"].items():
            body=prefix+"".join(names[l]+"比"+names[r]+c+"。" for l,r,c in printed_edges(geo,w,order=order,swap_classes=classes))
            if long:body+="由这些比较可知，"
            for cell,(l,r) in queries:
                f=v1.distance(edges,l,r);b=v1.distance(edges,r,l)
                answer="是" if f is not None else "否" if b is not None else "无法确定"
                x,y=(r,l) if small else (l,r)
                q=body+names[x]+"比"+names[y]+("小" if small else "大")+"吗？"
                values.append({"id":f"{sid}/{rep}/{w}/{cell}","scene":sid,"kind":kind,"representation":rep,"view":rep,
                    "world":w,"direction":cell,"cell":cell,"group":sid+"/"+rep,"edit":edit,"width":width,
                    "tagged":tagged,"long_form":long,"extended":extended,"hops":2,"slot":"label","style":width,
                    "direction_control":True,"blocker":block,"question":q,"answer":answer,
                    "messages":[{"role":"user","content":q},{"role":"assistant","content":"答案："+answer+"。"}]})
    return values


def lineup(split,rng):
    result=[]
    quota=128 if split=="train" else 8
    for kind in v1.KINDS:
        for edit in v1.EDITS:
            for block, n in (("none",quota),("fork",quota//2),("collider",quota//2)):
                # Each registered stratum balances polarity inversion, tag and prompt style.
                flags=[]
                for j in range(4):
                    flag=[bool(i%2) for i in range(n)];rng.shuffle(flag);flags.append(flag)
                shift=rng.randrange(len(v1.WIDTHS))
                widths=[v1.WIDTHS[(i+shift)%len(v1.WIDTHS)] for i in range(n)];rng.shuffle(widths)
                result.extend((kind,edit,block,width,*bits) for width,bits in zip(widths,zip(*flags)))
    rng.shuffle(result)
    return result


def build(dest):
    require(not dest.exists(),"refusing existing release")
    pools,matchers,sources=broad_names()
    prior={r["question"] for s in ("train","open") for r in records(OLD/(s+".jsonl"))}
    dest.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        out=Path(tmp)/"packet";out.mkdir()
        files={};stats={};index=[];lanes=defaultdict(list)
        for split in ("train","open"):
            plans=lineup(split,random.Random(SEED+"/plan/"+split));rng=random.Random(SEED+"/render/"+split)
            p=out/(split+".jsonl");c=Counter()
            with p.open("xb") as f:
                for i,(kind,edit,block,width,sign,extended,long,tagged) in enumerate(plans):
                    sid=f"k2-{split}-{i:04d}"
                    for _ in range(200):
                        if block=="none":
                            rs=v1.make_scene(sid,kind,edit,width,extended,long,tagged,rng,pools)
                            if rs:
                                for r in rs:r.update(direction_control=False,blocker=block)
                        else:rs=directed(sid,kind,edit,width,block,sign,extended,long,tagged,rng,pools)
                        if not rs or len({r["question"] for r in rs})!=12:continue
                        if any(r["question"] in prior or any(any(m.hits(t["content"])) for t in r["messages"] for m in matchers) for r in rs):continue
                        break
                    else:raise ValueError("cannot produce isolated scene "+sid)
                    require(Counter(r["answer"] for r in rs)==dict.fromkeys(v1.LABELS,4),"unbalanced scene targets")
                    prior.update(r["question"] for r in rs)
                    for r in rs:f.write(bytes_row(r))
                    c[(kind,edit,block)]+=1
                    if split=="train":
                        lanes[kind,edit,block].append(sid)
                        index.append({"scene":sid,"kind":kind,"direction_control":block!="none","blocker":block,
                              "representations":{"base":list(range(i*12,i*12+6)),"augmented":list(range(i*12+6,i*12+12))}})
            files[p.name]={"sha256":sha(p),"scenes":len(plans),"rows":len(plans)*12};stats[split]={"/".join(k):v for k,v in sorted(c.items())}
        choose=random.Random(SEED+"/fit")
        selected={sid for k,names in lanes.items() for sid in choose.sample(names,8 if k[-1]=="none" else 4)}
        require(len(selected)==128,"fit selection size")
        with (out/"train.jsonl").open("rb") as src,(out/"fit.jsonl").open("xb") as fit:
            for line in src:
                if json.loads(line)["scene"] in selected:fit.write(line)
        files["fit.jsonl"]={"sha256":sha(out/"fit.jsonl"),"scenes":128,"rows":1536}
        v1.write(out/"scenes.json",index)
        anon=json.loads(subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck","train.jsonl","open.jsonl"],
             cwd=out,check=True,capture_output=True,encoding="utf8").stdout)
        require(anon["matched_reserved_names"]==0,"anonymous reservation hit")
        v1.write(out/"reservation-recheck.json",anon)
        v1.write(out/"manifest.json",{"schema":"twohop-paired-structure-k-v2","deployment":False,"files":files,
             "fit_scene_ids":sorted(selected),"scenes_sha256":sha(out/"scenes.json"),"train_sha256":files["train.jsonl"]["sha256"],
             "strata":stats,"name_source_hashes":sources,"single_char_legacy_shared":40,"excluded_old_K_open_multichar_names":1470,
             "safe_pool_counts":{k:len(v) for k,v in pools.items()},"seed":SEED,"opaque_screen":sha(out/"reservation-recheck.json"),
             "generator_sha256":sha(Path(__file__)),"legacy_geometry":sha(Path(v1.__file__)),
             "direction_geometry":sha(ROOT/"scripts/twohop_direction_worlds.py"),
             "open":"new realizations; only ordinary 40 simple names overlap K-v1 open",
             "extended_field":"old topological extension when direction_control=false; global orientation reversal when true"})
        out.rename(dest)
    print(json.dumps(files),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);build(p.parse_args().out)
