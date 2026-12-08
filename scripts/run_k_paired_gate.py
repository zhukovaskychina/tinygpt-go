"""Run the fixed single-checkpoint K course and evaluate every registered gate before continuing."""
import argparse
from collections import Counter
from contextlib import redirect_stdout,redirect_stderr
import hashlib
import json
from pathlib import Path
import struct
import sys
from train_k_paired_structures import SOURCES,REVIEW,REPS,check,load,load_graph,digest,review_at

BUNDLE=Path(__file__).resolve().parent
G6="f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72"
H_LOCK="2292b60f9752bad21d6c54144fccabb3a0268d62eb0d7dfd9d96d714ecccce05"
I_LOCK="c9009a2b8c62c5d966c05b19360bef53457d59e901fd5f62466cf8d060fd124c"
MIX_LOCK="ecdf78c2cb1062163ef950c6bae3a3d99395fb6e5d5740fe2e380eb937346eab"
GPU=Path("/root/autodl-tmp")


def config():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("action",choices=("preflight","train"))
    packet=load(BUNDLE/"k-lock.json") if (BUNDLE/"k-lock.json").is_file() else {}
    defaults={"h":GPU/"twohop-whole-scene-H-engine-20261202-v2","graph":Path(packet.get("remote_graph",GPU/"twohop-paired-K-course-20261202-v1")),
              "pack":GPU/"single-fact-expanded-I-course-20261202-v1","mix":GPU/"mixed-length-role-K-course-20261202-v1",
              "tool-plan":GPU/"tools-six-repair-K-20261202-v1","a":GPU/"multihop-clean-20261201",
              "c":GPU/"char-tools-continuation-20261202-pkg-v2","role":GPU/"single-fact-role-course-20261202-v2",
              "engine":GPU/"single-fact-role-engine-20261202-v1","persona":Path("/root/runs/elementary-20m-runs/persona.json")}
    for k,v in defaults.items():p.add_argument("--"+k,type=Path,default=v)
    for k in ("bridge","matched","rewire","degree"):p.add_argument("--"+k,type=Path)
    for k in ("parent","parent-run","out"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("parent-sha","lock-sha"):p.add_argument("--"+k,required=True)
    p.add_argument("--parent-kind",choices=("G","I","R","S"),required=True)
    p.add_argument("--device",choices=("cpu","cuda"),default="cuda")
    a=p.parse_args();a.bridge=a.bridge or a.a/"course/bridge-v2";a.matched=a.matched or a.a/"course/matched-binding-ac"
    a.rewire=a.rewire or a.a/"course/open-degree-rewire-v1";a.degree=a.degree or a.h/"degree"
    for k,v in vars(a).items():
        if isinstance(v,Path):setattr(a,k,v.resolve())
    for k,v in dict(seed=42,steps=6000,gates=[256,1000,3000,6000],lr=.00005,first_weight=.25,eval_batch=32,cpu_threads=2,
                    log_every=64,save_every=256,chat_plan=True,scene_scope="paired_graph",pack_sha=I_LOCK).items():setattr(a,k,v)
    return a


def check_files(folder,files):
    for name,sha in files.items():
        rel=Path(name);check(not rel.is_absolute() and ".." not in rel.parts,"invalid file in lock")
        check(digest(folder/rel)==sha,"changed file: "+str(folder/rel))


def register(a,h):
    from k_parent_and_names import check_i_parent
    h.require_hash(BUNDLE/"k-lock.json",a.lock_sha);kl=load(BUNDLE/"k-lock.json")
    check_files(BUNDLE,kl["engine_files"]);check_files(a.graph,kl["graph_files"]);check_files(a.tool_plan,kl["tool_files"])
    h.require_hash(a.h/"h-lock.json",H_LOCK);h.require_hash(h.G/"g-lock.json",h.G_LOCK)
    h.require_hash(a.pack/"files.json",I_LOCK);h.require_hash(a.mix/"files.json",MIX_LOCK)
    h.require_hash(a.graph/"files.json",kl["graph_files"]["files.json"])
    gl=load(h.G/"g-lock.json");hl=load(a.h/"h-lock.json")
    for folder,entries in ((a.h,hl["files"]),(a.degree,hl["degree_files"]),(h.G,gl["local_files"]),
                           (a.pack,load(a.pack/"files.json")["files"]),(a.mix,load(a.mix/"files.json")["files"]),
                           *((getattr(a,k),v) for k,v in gl["external"].items())):check_files(folder,entries)
    h.require_hash(a.persona,gl["persona_sha256"])
    check(all(load(root/"persona.json")==load(a.persona) for root in (a.role,a.rewire,a.matched,a.mix)),"persona differs between panels")
    geo=h.split_geometry(a,gl)
    if a.parent_kind=="G":
        check(a.parent_sha==G6,"K requires selected G6k or qualified I")
        parent=h.checked_parent(a,gl)
        check(parent["step"]==6000 and parent["status"]=="finished","G parent is not frozen final G6k")
    elif a.parent_kind=="I":parent=check_i_parent(a,h,gl)
    elif a.parent_kind=="R":
        check("k_repair_parent.py" in kl["engine_files"],"repair-parent certification is missing")
        from k_repair_parent import check_repair_parent
        parent=check_repair_parent(a,h,gl)
    else:
        check({"k_anchored_parent.py","s-parent-policy.json"}<=kl["engine_files"].keys(),"anchored-parent certification is missing")
        from k_anchored_parent import check_anchored_parent
        parent=check_anchored_parent(a,h,gl)
    graph=load_graph(a.graph)
    check(sum(map(len,graph.values()))==2048,"wrong registered graph population")
    sources={k:h.g.get_path(a,ref) for k,ref,_,_ in gl["source_spec"]}
    sources.update(graph=a.graph/"train.jsonl",expanded=a.pack/"train.jsonl",mixed=a.mix/"train.jsonl",
                   replay=a.a/"replay/public-info-proof-v2.jsonl",tool_supplement=a.c/"supplement.jsonl")
    check(set(sources)==set(SOURCES),"wrong K source registry")
    reg={"deployment":False,"schema":"paired-twohop-K-v1","parent":parent,"k_lock_sha256":a.lock_sha,"h_lock_sha256":H_LOCK,
         "i_lock_sha256":I_LOCK,"mix_lock_sha256":MIX_LOCK,"parent_kind":a.parent_kind,"six_references":gl["six_references"],
         "sources":{k:str(sources[k]) for k in SOURCES},"source_sha256":{k:digest(sources[k]) for k in SOURCES},"degree_geometry":geo,
         "settings":{k:getattr(a,k) for k in ("steps","seed","gates","lr","first_weight","log_every","save_every","chat_plan","eval_batch","cpu_threads","device")},
         "persona_sha256":digest(a.persona),"python_sha256":digest(Path(sys.executable))}
    check(reg["source_sha256"]==kl["source_sha256"],"live training sources differ from prospectively simulated rows")
    if "ancestor-floors.json" in kl["engine_files"]:
        floors=load(BUNDLE/"ancestor-floors.json")
        original=next((x for x in floors.values() if x["checkpoint_sha256"]==a.parent_sha),None)
        if original:
            reg["published_parent_floor_failures"]=[
                f"matrix/{tag}/{cap}" for tag,ref in floors.items()
                for cap in h.matrix_gate(ref["matrix"],original["matrix"])["regressions_over_five_points"]
            ]+[f"retention/{tag}/{key}" for tag,ref in floors.items()
               for key in h.scored_fractions(ref["name_groups"],original["name_groups"])[1]]
    return gl,reg,kl


def review_counts(step):
    cnt=Counter()
    for i in range(1,step+1):cnt.update(review_at(i))
    return {k:2*cnt[k] for k in REVIEW}


def fixed_name_floors(h,ancestors,names,extra):
    deltas={};fail=[]
    for tag,ref in ancestors.items():
        current={}
        for key in ref["name_groups"]:
            if key.startswith("matched/"):current[key]=names[key]
            elif key.startswith("original/"):current[key]=names["plain/"+key.split("/",1)[1]]
            else:current[key]=extra["metrics"][key]
        values,lost=h.scored_fractions(ref["name_groups"],current);deltas[tag]=values
        fail.extend(f"retention/{tag}/{key}" for key in lost)
    return deltas,fail


def exposure(a,reg,rec,step,kl):
    quotas={**review_counts(step),"graph":24*step,"expanded":14*step,"mixed":8*step,"role":4*step,"replay":48*step,"tool_supplement":6*step}
    check(rec["source_rows_consumed"]==quotas and rec["first_token_counts"]==dict.fromkeys(("是","否","无法确定"),8*step),"incorrect committed K exposure")
    check(rec["source_rows_sha256"]==reg["source_sha256"] and rec["init_sha256"]==a.parent_sha and rec["input_lock_sha256"]==digest(a.out/"inputs.json"),"unrelated candidate inputs")
    graph={s["scene"]:s for vs in load_graph(a.graph).values() for s in vs};visits=Counter();actual=Counter()
    hashed=hashlib.sha256()
    with (a.out/"train/scene-draws.jsonl").open("rb") as sf,(a.out/"train/ordered-draws.bin").open("rb") as bf:
        for i in range(1,step+1):
            s=json.loads(sf.readline());names=s["scenes"]
            check(s["step"]==i and len(names)==2 and [graph[n]["kind"] for n in names]==["path-sham","gain-loss"],"mixed source scene IDs")
            chunk=bf.read(600);check(len(chunk)==600,"truncated K draw trace");hashed.update(chunk)
            picks=[(SOURCES[k],j) for k,j in struct.iter_unpack("<BI",chunk)]
            check(picks[:24]==[("graph",j) for n in names for rep in REPS for j in graph[n]["representations"][rep]],"incomplete original/augmented graph")
            check(all(0<=j<rec["source_rows"][k] for k,j in picks),"out-of-range K draw")
            actual.update(k for k,_ in picks);visits.update(names)
    check(actual==quotas and visits==rec["scene_visits"] and hashed.hexdigest()==rec["draw_sha256"],"K optimizer trace disagrees with sidecar")
    if str(step) in kl["draw_sha256"]:check(rec["draw_sha256"]==kl["draw_sha256"][str(step)],"K prospective sampler hash differs")
    return {"source_rows_consumed":quotas,"source_epochs":{k:v/rec["source_rows"][k] for k,v in quotas.items()},
            "distinct_graph_scenes":len(visits),"graph_scene_epochs":2*step/len(graph),"first_counts":rec["first_token_counts"],
            "draw_sha256":rec["draw_sha256"],"pre_registered_trace":kl["draw_sha256"].get(str(step)),"tool_statistics":rec["tool_statistics"]}


def evaluate(a,h,gl,reg,kl,step,ck,side):
    from k_parent_and_names import score_name_panels
    weight=side["checkpoint_sha256"];h.require_hash(ck,weight);gate=a.out/f"evaluations/step-{step}"
    gate.mkdir(parents=True,exist_ok=False);identity={"step":step,"checkpoint_sha256":weight,"input_lock_sha256":digest(a.out/"inputs.json")}
    h.save(gate/"identity.json",identity)
    if step:h.save(gate/"exposure.json",exposure(a,reg,side,step,kl))
    previous=load(a.out/"evaluations/step-0/report.json") if step else None
    if previous:check(previous["checkpoint_sha256"]==a.parent_sha,"wrong step-zero reference")
    common=["--model",ck,"--device",a.device,"--batch-size",a.eval_batch]
    score=[*common,"--tools",a.a/"tools","--tokens",32]
    mat=h.job(a,"matrix",[a.a/"scripts/eval_multihop_matrix.py","eval",*common,"--cases",a.a/"matrix/cases.jsonl","--persona",a.persona],gate,["raw.jsonl","summary.json"])
    matrix=h.matrix_raw(mat,a.a/"matrix/cases.jsonl");refs={k:v["matrix"] for k,v in gl["six_references"].items()}
    refs["direct-parent"]=previous["matrix"] if step else matrix
    ancestors=load(BUNDLE/"ancestor-floors.json") if "ancestor-floors.json" in kl["engine_files"] else {}
    refs.update({k:v["matrix"] for k,v in ancestors.items()})
    cmp={k:h.matrix_gate(v,matrix) for k,v in refs.items()};fail=[f"matrix/{k}/{cap}" for k,v in cmp.items() for cap in v["regressions_over_five_points"]]
    matched=h.job(a,"matched-name",[a.matched/"eval_matched_binding_names.py","score",*score,"--pack",a.matched,"--persona",a.matched/"persona.json"],gate,h.RAW)
    check(load(matched/"inputs.json")["sha256"]["model"]==weight,"wrong matched model")
    names=h.matched_name_groups(matched/"raw.jsonl")
    plain=h.job(a,"original-role",[a.role/"eval_one_fact_name_roles.py",*score,"--pack",a.role],gate,["inputs.json",*[s+"."+p for s in h.g.SPLITS for p in ("summary.json","raw.jsonl")]])
    check(load(plain/"inputs.json")["model_sha256"]==weight,"wrong original names model")
    for split,n in zip(h.g.SPLITS,(384,120,120)):
        row=load(plain/(split+".summary.json"));h.require_hash(plain/(split+".raw.jsonl"),row["raw_sha256"])
        check(row["pairs"]==n and row["rows"]["all"]["strict_exact_plus_stop"]["n"]==24*n,"incomplete names")
        if split!="train":names.update({f"plain/{split}/{k}":row["whole_entity_pairs"][k] for k in ("copy-all8","role-all8","position-all8")})
    one=h.job(a,"bridge-one",[h.G/"eval_entity_bridge.py",*score,"--pack",a.bridge,"--stages","one","--split","dev","--persona",a.persona],gate,h.RAW)
    check(load(one/"inputs.json")["sha256"]["model"]==weight,"wrong bridge model")
    rs=load(one/"summary.json");h.require_hash(one/"raw.jsonl",rs["raw_sha256"])
    names["bridge/one/left-right"]=rs["stages"]["one"]["groups"]["roles_both_base"]
    extra=score_name_panels(a,h,gate,ck,weight,previous["expanded_names"] if step else None)
    fail+=extra["failures"]
    ancestor_deltas,ancestor_loss=fixed_name_floors(h,ancestors,names,extra);fail.extend(ancestor_loss)
    deg={}
    for k,where,s,n in (("tiny16",a.degree/"tiny-fit","fit",16),("remainder496",a.degree/"remainder","fit",496),("open100",a.bridge,"dev",100)):
        deg[k]=h.degree_panel(a,where,s,n,score,gate,k,weight)
    rw=h.job(a,"independent-h2",[a.rewire/"eval_open_rewire.py",*score,"--pack",a.rewire,"--hops","2"],gate,h.RAW)
    rr=load(rw/"summary.json");h.require_hash(rw/"raw.jsonl",rr["raw_sha256"]);check(load(rw/"inputs.json")["model"]==weight,"wrong independent model")
    for k in ("h2/all24-both-cohorts","h2/familiar/all12","h2/public_novel/all12"):
        check(rr["strict_groups"][k]["n"]==120,"incomplete rewire gate");names["independent/"+k]=rr["strict_groups"][k]
    for k,v in deg.items():names["graph/"+k]=v["groups"]["all"]["degree_changed_and_stable_all6"]
    base=previous["retained"] if step else names;delta={}
    for k,y in names.items():
        x=base[k];check(y["n"]==x["n"] and y["n"]>0,"retention membership drift")
        change=100*(y["correct"]-x["correct"]);delta[k]=change/y["n"]
        if change < -5*y["n"]:fail.append("retention/"+k)
    paired={}
    for split in ("fit","open"):
        q=h.job(a,"paired-"+split,[a.graph/"eval_twohop_paired_structures.py",*score,"--pack",a.graph,"--persona",a.persona,"--split",split],gate,h.RAW)
        pol=load(q/"inputs.json");agg=load(q/"summary.json");h.require_hash(q/"raw.jsonl",agg["raw_sha256"])
        check(weight in (pol.get("model"),pol.get("model_sha256")),"wrong paired model")
        source={r["id"]:(r["question"],r["answer"]) for r in map(json.loads,(a.graph/(split+".jsonl")).read_bytes().splitlines())}
        actual={};per={};strata={}
        for row in map(json.loads,(q/"raw.jsonl").read_bytes().splitlines()):
            gid=row["id"];check(gid not in actual,"repeated paired output");actual[gid]=(row["question"],row["answer"])
            ok=row["output_ids"]==row["gold_ids"][:-2] and row["finish_reason"] in ("eos","newline")
            check(ok==row["correct"],"inconsistent paired strict score")
            per.setdefault(row["scene"],[]).append(ok)
            if ancestors:
                mode="direction" if row["direction_control"] else "rewire"
                cell=(row["kind"],mode,"blocker/"+row["blocker"])
                check(strata.setdefault(row["scene"],cell)==cell,"direction-control membership changed across questions")
        check(source==actual and len(per)==128 and all(len(v)==12 for v in per.values()),"incomplete paired graph cases")
        paired[split]={"n":128,"all12":sum(all(v) for v in per.values()),"n_rows":len(actual),"summary_sha256":digest(q/"summary.json"),"raw_sha256":digest(q/"raw.jsonl")}
        if ancestors:
            check(agg.get("full_panel") and pol.get("full_panel"),"diagnostic slice cannot satisfy K-v2 gate")
            strata_counts={}
            for tag,n in (("path-sham",64),("gain-loss",64),("direction",64),("rewire",64),("blocker/fork",32),("blocker/collider",32)):
                ids=[s for s,v in strata.items() if tag in v];correct=sum(all(per[s]) for s in ids)
                z=agg["strict_groups"][tag+"/all12"]
                check(len(ids)==n and z["n"]==n and z["correct"]==correct,"incomplete or inconsistent fork/rewire metrics")
                strata_counts[tag]={"whole12":z,"rows":agg["rows"][tag],"by_gold":agg["by_stratum_and_answer"][tag]}
            paired[split]["strata"]=strata_counts
    h.save(gate/"report.json",{**identity,"deployment":False,"matrix":matrix,"matrix_comparisons":cmp,"retained":names,"delta":delta,
                           "degree":deg,"independent_h2":rr["strict_groups"],"paired":paired,"expanded_names":extra,"fixed_ancestor_name_deltas":ancestor_deltas,
                           "hard_failures":fail,"finished_at":h.now()})
    print(f"gate_finished_at={h.now()} step={step} failures={fail}",flush=True)
    return fail


def main():
    a=config();sys.path.insert(0,str(a.h));import run_h_scene_gate as h
    check(Path(h.__file__).resolve()==a.h/"run_h_scene_gate.py","wrong frozen H controller")
    gl,reg,kl=register(a,h)
    if a.action=="preflight":print(json.dumps(reg,ensure_ascii=False),flush=True);return
    a.out.mkdir(parents=True,exist_ok=False)
    with h.exclusive(a.out):
        h.save(a.out/"inputs.json",reg)
        with (a.out/"training.log").open("x",encoding="utf8",buffering=1) as log,redirect_stdout(log),redirect_stderr(log):
            failures=evaluate(a,h,gl,reg,kl,0,a.parent,{"checkpoint_sha256":a.parent_sha})
            if failures:
                stopped=h.now();h.save(a.out/"result.json",{"deployment":False,"status":"parent-gate-stopped","steps_done":0,
                      "gate_failures":failures,"stopped_at":stopped,"checkpoint_sha256":a.parent_sha})
                print(f"stopped_at={stopped} step=0 failures={failures}",flush=True);return
            from train_k_paired_structures import train
            result=train(a,reg,lambda n,p,r:evaluate(a,h,gl,reg,kl,n,p,r),h)
        h.save(a.out/"result.json",{k:result.get(k) for k in ("deployment","status","steps_done","checkpoint_sha256","gate_failures","finished_at","stopped_at")})


if __name__=="__main__":main()
