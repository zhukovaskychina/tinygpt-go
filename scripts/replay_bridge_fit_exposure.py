"""Reconstruct the frozen E/F 14-source optimizer row ordering and exact fit exposure."""
import argparse
import hashlib
import json
import random
import struct
import sys
from collections import Counter,defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
BRIDGE=DATA/"reasoning-diagnostics/entity-bridge-course-v2"
CHAR=DATA/"reasoning-diagnostics/char-identity-course-v1"
FOUND=DATA/"reasoning-diagnostics/entity-binding-curriculum-v1"
ENGINE=ROOT/"out/bridge-trainer-20261202-v1"
EVIDENCE=ROOT/"out/reasoning-expansion/clean-goal-20261201/bridge-training-audit-20261202"
STAGES=("one","two","distractor","broken")
SOURCES={**{k:BRIDGE/f"train-{k}.jsonl" for k in STAGES},
         **{k:CHAR/f"train-{k}.jsonl" for k in ("echo","copy","identity","index")},
         "binding":FOUND/"train-binding.jsonl","partner":DATA/"reasoning-diagnostics/name-partner-binding-v1/train.jsonl",
         "hops1":FOUND/"train-hops1.jsonl","hops2":FOUND/"train-hops2.jsonl",
         "replay":DATA/"multihop-six-replay/v2-public-info-proof/replay.jsonl",
         "tool_supplement":DATA/"multihop-six-replay/tool-supplement-v1/supplement.jsonl"}


def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def load(path):return json.loads(path.read_bytes())


def write(path,obj):
    if path.exists():raise FileExistsError(path)
    path.write_bytes(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False).encode()+b"\n")


def require(ok,msg):
    if not ok:raise ValueError(msg)


def state(k,n):return "none" if k==0 else "all" if k==n else "partial"


def coverage(rows):
    n=len(rows);hit=sum(r["draws"]>0 for r in rows)
    return {"seen_rows":hit,"rows":n,"rate":hit/n,"draws":sum(r["draws"] for r in rows)}


def locked_engine():
    packet=load(ENGINE/"packet.json")
    for n,h in packet["files"].items():require(sha(ENGINE/n)==h,"packaged engine drift: "+n)
    sys.path.insert(0,str(ENGINE))
    import train_bridge_quotas as trainer
    require(Path(trainer.__file__).resolve()==(ENGINE/"train_bridge_quotas.py").resolve(),"wrong sampler import")
    require(Path(trainer.old.__file__).resolve()==(ENGINE/"train_char_identity_tools.py").resolve(),"wrong group-index import")
    return trainer


def verify(real,reconstructed,step):
    expected=reconstructed["trace"][str(step)]
    met=load(real)
    require(met["steps_done"]==step and met["seed"]==reconstructed["seed"] and met["quotas"]==reconstructed["quotas"]
            and met["source_rows_sha256"]==reconstructed["source_sha256"] and met["draw_sha256"]==expected["draw_sha256"],
            "actual optimizer trace or source mismatch: "+str(real))
    require(met["new_rows_consumed"]==expected["source_totals"][:12] and sum(met["six_capability_rows_consumed"].values())==expected["source_totals"][12]
            and met["supplement_rows_consumed"]==expected["source_totals"][13] and
            met["supplement_rows_consumed_by_cell"]==expected["supplement_rows_consumed_by_cell"],"real source or cell totals differ")
    return {"meta_path":str(real),"meta_sha256":sha(real),"checkpoint_sha256":met["checkpoint_sha256"],
            "steps":step,"draw_sha256":met["draw_sha256"],"input_lock_sha256":met["input_lock_sha256"]}


def run(out):
    if out.exists():raise FileExistsError(out)
    trainer=locked_engine()
    actual={}
    packets={}
    for arm in ("E","F"):
        path=EVIDENCE/arm/"start/inputs.json"
        meta=load(EVIDENCE/arm/"start/train/inputs.json");registry=load(path)
        require(meta["input_lock_sha256"]==sha(path),"start metadata lock")
        engine=next((p for p in sorted((ROOT/"out").glob("bridge-trainer-20261202-v*")) if
                     (p/"packet.json").is_file() and sha(p/"packet.json")==registry["packet_sha256"]),None)
        require(engine is not None,"actual engine packet absent")
        for n,h in load(engine/"packet.json")["files"].items():
            require(sha(engine/n)==h,"actual engine member mismatch")
        for n in ("train_bridge_quotas.py","train_char_identity_tools.py"):
            require(sha(engine/n)==sha(ENGINE/n),"actual sampling implementation differs across arms")
        packets[arm]=registry["packet_sha256"]
        require(meta["source_rows_sha256"]==registry["training_hashes"],"start data lock")
        actual[arm]=meta
    keys=("seed","batch","quotas","source_order","source_rows_sha256","new_rows","replay_rows","supplement_rows","init_sha256")
    require(all(actual["E"][k]==actual["F"][k] for k in keys),"E and F use different sampling contracts")
    cfg=actual["E"]
    require(list(SOURCES)==[*cfg["source_order"],"replay","tool_supplement"],"canonical source order changed")
    source_hashes={k:sha(p) for k,p in SOURCES.items()}
    require(source_hashes==cfg["source_rows_sha256"],"local 14-source hashes differ")
    # Token payloads never enter pair selection; read all actual rows/category/group IDs.
    # F's auxiliary Corpus inherits this row/group constructor and original pair method.
    stub=lambda *_:([0,1],[False,True])
    corpora=[trainer.old.Corpus(p,None,None,stub,2,replay=(k=="replay")) for k,p in SOURCES.items()]
    sizes=list(map(len,corpora))
    require(sizes==[*cfg["new_rows"],cfg["replay_rows"],cfg["supplement_rows"]],"row index sizes changed")
    sampler=trainer.old.SupplementSampler(SOURCES["tool_supplement"],cfg["seed"])
    ids={s:i for i,s in enumerate(corpora)}
    rng=random.Random(cfg["seed"])
    per_stage=[defaultdict(list) for _ in STAGES]
    trace=hashlib.sha256();sources=Counter();snapshots={}
    ordered=bytearray()
    for step in range(1,2001):
        rows,bonus=trainer.sample(rng,corpora[:12],cfg["quotas"],corpora[12],corpora[13],sampler)
        for corpus,row_index in rows:
            i=ids[corpus];bytecode=struct.pack("<BI",i,row_index)
            trace.update(bytecode);ordered.extend(bytecode);sources[i]+=1
            if i<4:per_stage[i][row_index].append(step)
        sampler.tally.update(k for k,row in bonus)
        if step in (1000,2000):
            values=[sources[i] for i in range(14)]
            require(values==[q*step for q in [*cfg["quotas"],48,6]],"reconstructed quotas disagree")
            snapshots[str(step)]={"draw_sha256":trace.hexdigest(),"source_totals":values,
                                  "supplement_rows_consumed_by_cell":sampler.statistics()["supplement_rows_consumed_by_cell"]}
    out.mkdir(parents=True)
    record={"steps":2000,"seed":cfg["seed"],"batch":cfg["batch"],"source_order":list(SOURCES),"source_sha256":source_hashes,
            "source_rows":sizes,"quotas":cfg["quotas"],"trace":snapshots,"source_index_format":"uint8 source, uint32 little-endian zero-based row",
            "engine_packet_sha256_by_arm":packets,"sampler_sha256":sha(ENGINE/"train_bridge_quotas.py"),
            "group_index_and_supplement_sha256":sha(ENGINE/"train_char_identity_tools.py"),
            "inputs_sha256":{a:sha(EVIDENCE/a/"start/inputs.json") for a in ("E","F")},"local_replay_sha256":sha(Path(__file__))}
    (out/"ordered-source-row.bin").write_bytes(ordered)
    require(sha(out/"ordered-source-row.bin")==snapshots["2000"]["draw_sha256"],"materialized trace mismatch")
    write(out/"trace.json",record)
    summary={}
    allrows=[]
    degrees=[]
    for j,k in enumerate(STAGES):
        selected=BRIDGE/f"fit-{k}.jsonl"
        mf=load(BRIDGE/"manifest.json")
        require(sha(selected)==mf["files"][selected.name]["sha256"],"fit selection hash changed")
        with selected.open("rb") as f:fit={json.loads(raw)["id"]:raw for raw in f}
        fields,groups=defaultdict(list),defaultdict(list)
        stage_rows=[]
        with SOURCES[k].open("rb") as f:
            for i,raw in enumerate(f):
                r=json.loads(raw);rid=r["id"]
                if rid not in fit:continue
                require(raw==fit[rid],"fit row is not a byte-identical training row")
                steps=per_stage[j].get(i,[])
                result={"id":rid,"source":k,"source_index":j,"zero_based_row":i,"scene":r["scene"],"view":r["view"],"facet":r["facet"],
                        "sampler_group":r["counterfactual_group"],"draws":len(steps),"steps":steps,"rewire_class":r["rewire_class"]}
                fields[r["facet"]].append(result);groups[r["scene"]].append(result);stage_rows.append(result)
        require(len(groups)==100 and len(stage_rows)==len(fit),"fit panel unresolved")
        allrows.extend(stage_rows)
        summary[k]={"fit":coverage(stage_rows),"by_facet":{field:coverage(rr) for field,rr in sorted(fields.items())},
                    "scenes_by_coverage":dict(Counter(state(sum(r["draws"]>0 for r in rr),len(rr)) for rr in groups.values()))}
        if k=="broken":
            for scene,sg in groups.items():
                panel=[r for r in sg if r["view"] in ("base","cut","counter","sham") and r["facet"] in ("probe_forward","probe_reverse")]
                require(len(panel)==6,"degree selection missing six rows")
                hit=sum(r["draws"]>0 for r in panel)
                degrees.append({"scene":scene,"rewire_class":panel[0]["rewire_class"],"seen":hit,"cohort":state(hit,6),
                                "row_ids":[r["id"] for r in panel],"seen_ids":[r["id"] for r in panel if r["draws"]>0],
                                "unseen_ids":[r["id"] for r in panel if not r["draws"]]})
    degree_ref=BRIDGE/"degree-control-fit.jsonl"
    with degree_ref.open(encoding="utf8") as f:degree_ids={r["id"] for r in map(json.loads,f)}
    require(degree_ids=={i for g in degrees for i in g["row_ids"]},"different degree-fit selection")
    with (out/"fit-row-exposure.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for r in allrows:f.write(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n")
    write(out/"degree-scenes.json",degrees)
    degree_result={"degree_fit_sha256":sha(degree_ref),"seen_of_six_histogram":dict(sorted(Counter(r["seen"] for r in degrees).items())),
                   "coverage":dict(Counter(r["cohort"] for r in degrees)),"by_endpoint_stratum":{
                       st:dict(Counter(r["cohort"] for r in degrees if r["rewire_class"]==st)) for st in {r["rewire_class"] for r in degrees}}}
    for cohort in ("all","partial","none"):
        (out/f"degree-scenes-{cohort}.txt").write_bytes("".join(r["scene"]+"\n" for r in degrees if r["cohort"]==cohort).encode())
    write(out/"coverage.json",{"stages":summary,"degree":degree_result,"all_bridge_fit":coverage(allrows),
                              "fit_row_exposure_sha256":sha(out/"fit-row-exposure.jsonl"),"degree_scenes_sha256":sha(out/"degree-scenes.json")})
    local={}
    for arm in actual:
        for step in (1000,2000):
            path=EVIDENCE/arm/f"snapshot-meta/step-{step}.json"
            if path.is_file():local[f"{arm}/{step}"]=verify(path,record,step)
    write(out/"available-meta-crosscheck.json",local)
    print(snapshots["2000"]["draw_sha256"],{k:v["fit"] for k,v in summary.items()},degree_result,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest="action",required=True)
    r=sub.add_parser("replay");r.add_argument("--out",type=Path,required=True)
    v=sub.add_parser("verify")
    for k in ("trace","e","f","out"):v.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    if a.action=="replay":run(a.out)
    else:
        log=load(a.trace)
        verified={arm:verify(path,log,2000) for arm,path in (("E",a.e),("F",a.f))}
        require(all(v["input_lock_sha256"]==log["inputs_sha256"][arm] for arm,v in verified.items()),"arm input registry mismatch")
        write(a.out,verified);print(verified)


if __name__=="__main__":main()
