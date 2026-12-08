"""Draw four directional premise questions alongside each real visit to a two-edge scene."""
from collections import Counter,defaultdict
import hashlib
from itertools import islice
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from prepare_depth_course import raw
from prepare_small_query_triad import save
from prepare_twohop_premise_probe import questions
from verify_role_expansion import DIAG,ROOT,read,records,require,sha

SRC=DIAG/"small-query-triad-visit-rename-v1"
OUT=DIAG/"small-query-visit-premises-v1"
SOURCE_SHA="cb805994b75c7683949ef92c1c5c4095999f2dc68ebf6dc15fd67f77401ebd9b"
VISITS_SHA="be0bdabfea664a9a359fc7858902f31a60b1d9d30e4e44319acf6b5d469e7b1f"
CELLS=(("base","positive"),("augmented","negative"),("base","negative"),("augmented","positive"))
ROLES=("first-descending","first-ascending","second-descending","second-ascending")
PREFIXES={256,1000,1024,3000,6000}
SEED="predicate-premise-visits-v1/42"


def schedule():
    grouped=defaultdict(set)
    for r in records(SRC/"original-source.jsonl"):
        if r["hops"]==2:
            grouped[r["layout"]].add(r["scene"])
    phases={}
    for layout,scenes in grouped.items():
        ordered=sorted(scenes,key=lambda s:hashlib.sha256((SEED+"/"+s).encode()).digest())
        require(len(ordered)%4==0,"layout cannot balance all four presentation types")
        phases.update({s:i%4 for i,s in enumerate(ordered)})
    require(len(phases)==240,"missing two-hop base scenes")
    return phases


def build():
    require(not OUT.exists() and sha(SRC/"train.jsonl")==SOURCE_SHA and sha(SRC/"visits.jsonl")==VISITS_SHA,
            "need new out and real registered per-visit data")
    phases=schedule()
    visits=iter(records(SRC/"visits.jsonl"));train=iter(records(SRC/"train.jsonl"))
    counts=Counter();hist=Counter();bylay=defaultdict(Counter);by_scene=defaultdict(Counter);ids=set();qs=set()
    source_hash=hashlib.sha256();aux_hash=hashlib.sha256();gates={}
    with TemporaryDirectory(dir=OUT.parent) as td:
        dest=Path(td)/"data";dest.mkdir()
        with (dest/"train.jsonl").open("xb") as output,(dest/"updates.jsonl").open("xb") as updates:
            for step in range(1,6001):
                direct,visit=islice(visits,2)
                original=list(islice(train,24))
                require((direct["step"],direct["stage"],visit["step"])==(step,"direct",step) and
                        visit["stage"] in ("turn","rewire") and len(original)==24,"bad two-scene draw")
                rep,world=CELLS[(visit["visit"]-1+phases[visit["scene"]])%4]
                selected={r["cell"]:(i,r) for i,r in enumerate(original,(step-1)*24)
                          if r["scene"]==visit["visit_scene"] and r["world"]==world and r["representation"]==rep}
                require(set(selected)=={"forward","reverse"} and all(i>=visit["first_row_0based"] for i,r in selected.values()),
                        "missing paired actual conclusion")
                fwd,source=selected["forward"];rev=selected["reverse"][0]
                candidates={r["role"]:r for r in questions([r for _,r in selected.values()],"train-visit-premises",set()) if r["hops"]==1}
                require(set(candidates)==set(ROLES),"missing qualifying premise")
                # Rotate physical output order independently of semantic answer and existing 144-row drawing.
                roles=ROLES[(step-1)%4:]+ROLES[:(step-1)%4]
                first=(step-1)*4
                for i,role in enumerate(roles,first):
                    row=candidates[role]
                    row.pop("compact_training_prompt")
                    row.update(step=step,base_scene=visit["scene"],visit=visit["visit"],stage=visit["stage"],
                               representation=rep,source_forward_row_0based=fwd,source_reverse_row_0based=rev,
                               source_forward_id=source["id"],source_reverse_id=selected["reverse"][1]["id"],aux_row_0based=i)
                    require(row["id"] not in ids and row["question"] not in qs,"repeated actual auxiliary input")
                    ids.add(row["id"]);qs.add(row["question"]);counts[row["answer"]]+=1
                    output.write(raw(row))
                    source_hash.update(struct.pack("<III",fwd,rev,i))
                    aux_hash.update(struct.pack("<I",i))
                cell=rep+"/"+world
                hist[cell]+=1;bylay[source["layout"]][cell]+=1;by_scene[visit["scene"]][cell]+=1
                updates.write(raw(dict(step=step,base_scene=visit["scene"],scene=visit["visit_scene"],visit=visit["visit"],
                    stage=visit["stage"],layout=source["layout"],representation=rep,world=world,
                    source_forward_row_0based=fwd,source_reverse_row_0based=rev,source_first_0based=visit["first_row_0based"],
                    first_aux_row_0based=first,roles=roles)))
                if step in PREFIXES:
                    gates[str(step)]=dict(physical_aux_rows=step*4,ordered_source_and_aux_indices_sha256=source_hash.hexdigest(),
                                          aux_index_sha256=aux_hash.hexdigest(),labels=dict(counts),visit_cells=dict(hist))
        require(next(visits,None) is None and next(train,None) is None and len(ids)==len(qs)==24000 and
                counts=={"是":12000,"否":12000} and all(len(c)==4 and len(set(c.values()))==1 for c in bylay.values())
                and all(sorted(c.values())==[6,6,6,7] for c in by_scene.values()),"unbalanced premise schedule")
        save(dest/"manifest.json",dict(schema="small-query-visit-premises-v1",deployment=False,
             source_sha256=SOURCE_SHA,source_visits_sha256=VISITS_SHA,probe_sha256=sha(ROOT/"scripts/prepare_twohop_premise_probe.py"),
             selector_sha256=sha(Path(__file__)),seed=SEED,steps=6000,unmodified_main_rows_per_step=144,
             appended_rows=4,total_rows_per_step=148,only_second_scene=True,source_scene_count=len(by_scene),
             classes=dict(counts),cells_by_layout={k:dict(v) for k,v in bylay.items()},visits_per_cell_per_scene=[6,6,6,7],
             gates=gates,files={k:{"sha256":sha(dest/k)} for k in ("train.jsonl","updates.jsonl")}))
        dest.rename(OUT)
    print(sha(OUT/"manifest.json"),sha(OUT/"train.jsonl"),flush=True)


if __name__=="__main__":
    build()
