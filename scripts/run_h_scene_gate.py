"""H controller for whole-scene training with prospective, same-weight public gates."""
import argparse
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

BUNDLE=Path(__file__).resolve().parent
G=BUNDLE/"g-role-v2"
if not G.is_dir():  # Source checkout; the release contains g-role-v2 beside this file.
    G=BUNDLE.parent/"out/single-fact-role-gate-20261202-v2"
sys.path.insert(0,str(G))
import run_g_role_gate as g
from g_panel_utils import job,matrix_raw
from run_char_identity_continuation import digest,read,require_hash,save,now,exclusive,matrix_gate

G_LOCK="e8fbae5608948b68199b7b55831994006bbbe58fc05e4bbab63eddf04daf60ed"
H_V1_LOCK="b2a408fe1f0727553bc01fbe57e949062580485de5a41b39d86695fc4ebd150c"
H_V1_TRAINER="a4889a43a25a3d170c8c47803b52c284b32a0830fbcb5943ffb84cf614abfc25"
VIEWS=("original","familiar","public_novel")
ROLES=("copy","ordinal","left","right","larger","smaller")
RAW=("inputs.json","raw.jsonl","summary.json")


def timestamp(value):
    return bool(value and datetime.fromisoformat(value).utcoffset() is not None)


def previous_h(a,lock,selected,run):
    root=a.parent_run.parent.parent;n=selected["steps_done"];last=run["steps_done"]
    registry=root/"inputs.json";original=read(registry);inputs_hash=digest(registry)
    origin_lock=original["h_lock_sha256"]
    trusted={H_V1_LOCK:H_V1_TRAINER,a.lock_sha:digest(BUNDLE/"train_h_scene.py")}
    if (origin_lock not in trusted or original["g_lock_sha256"]!=G_LOCK or original["deployment"] is not False or
            selected["input_lock_sha256"]!=inputs_hash or selected["train_module_sha256"]!=trusted[origin_lock] or
            selected["ordinary_lm_module_sha256"]!=lock["local_files"]["g_role_trainer.py"] or
            selected["init_sha256"]!=original["parent"]["checkpoint_sha256"] or selected["schema"]!="h-whole-scene-train-v1" or
            selected["optimizer"]!="fresh Adam" or selected["scene_index_sha256"]!=digest(a.degree/"scenes.json") or
            any(selected[k]!=run[k] for k in ("schema","init_sha256","input_lock_sha256","scene_index_sha256","train_module_sha256",
                "ordinary_lm_module_sha256","source_rows_sha256","scene_scope","scene_rows","first_weight","chat_plan","gates"))):
        raise ValueError("selected H snapshot differs from its original experiment")
    prev=SimpleNamespace(out=root,degree=a.degree,**original["settings"])
    if n not in prev.gates or n not in selected["gates"]:raise ValueError("parent H snapshot lacks a scheduled public gate")
    exposure(prev,lock,n,selected)
    if n!=last:exposure(prev,lock,last,run)
    final=root/"train"/("candidate.json" if last==run["steps"] else f"candidate.step{last}.json")
    require_hash(final,run["checkpoint_sha256"])
    if read(Path(str(final)+".meta.json"))!=run:raise ValueError("H terminal weights and sidecar disagree with the original run")
    gate=root/f"evaluations/step-{n}";expected={"step":n,"checkpoint_sha256":a.parent_sha,"h_inputs_sha256":inputs_hash}
    report=read(gate/"report.json");hard=read(gate/"hard-decision.json")
    if (read(gate/"identity.json")!=expected or any(x.get(k)!=v for x in (report,hard) for k,v in expected.items()) or
            not timestamp(report.get("finished_at")) or report["deployment"] is not False or hard["failures"]!=report["hard_failures"] or
            report["hard_failures"]!=(run.get("gate_failures",[]) if n==last else [])):
        raise ValueError("H parent gate is incomplete or bound to another selection")
    receipt=read(gate/"matrix/completed.json")
    if not re.fullmatch(r"attempt-[1-9][0-9]*",receipt["attempt"]):raise ValueError("invalid parent matrix attempt")
    folder=gate/"matrix"/receipt["attempt"]
    for name in ("raw.jsonl","summary.json"):require_hash(folder/name,receipt["outputs"][name])
    if matrix_raw(folder,a.a/"matrix/cases.jsonl")!=report["matrix"]:raise ValueError("H parent matrix disagrees with original turns")
    return {"parent_input_lock":inputs_hash,"origin_h_lock_sha256":origin_lock,"gate_report_sha256":digest(gate/"report.json"),
            "gate_identity_sha256":digest(gate/"identity.json"),"gate_matrix_raw_sha256":digest(folder/"raw.jsonl"),
            "original_init_sha256":selected["init_sha256"],"parent_scene_scope":selected["scene_scope"],
            "next_scene_scope":a.scene_scope,"next_optimizer":"fresh Adam","hard_failures":report["hard_failures"]}


def checked_parent(a,lock):
    require_hash(a.parent,a.parent_sha)
    side=Path(str(a.parent)+".meta.json")
    selected,run=read(side),read(a.parent_run)
    status=run["status"];n=selected["steps_done"]
    finished=status=="finished" and timestamp(run.get("finished_at")) and run["steps_done"]==run["steps"]
    stopped=status=="gate-stopped" and timestamp(run.get("stopped_at")) and bool(run.get("gate_failures"))
    if (not (finished or stopped) or a.parent_run.name!="run.json" or not 0<n<=run["steps_done"] or
            selected.get("deployment") is not False or run.get("deployment") is not False or not timestamp(selected.get("selected_at")) or
            selected["checkpoint_sha256"]!=a.parent_sha or not re.fullmatch("[a-f0-9]{64}",run["checkpoint_sha256"]) or
            (n==run["steps_done"] and run["checkpoint_sha256"]!=a.parent_sha) or
            any(selected[k]!=run[k] for k in ("started_at","steps","checkpoint_config")) or selected["checkpoint_config"]!=lock["model_config"]):
        raise ValueError("selected parent, original terminal record or stop timestamp is invalid")
    with a.parent.open("rb") as f:header=f.read(8192).decode("utf8",errors="ignore")
    config=re.search(r'"config"\s*:\s*',header)
    if not config or json.JSONDecoder().raw_decode(header[config.end():])[0]!=lock["model_config"]:
        raise ValueError("ordinary 20M topology differs from serialized parent")
    c=lock["six_references"]["C2k"]["weight"]
    detail={}
    if a.parent_kind=="C2k":
        if a.parent_sha!=c:raise ValueError("named C2k parent hash differs")
        detail["original_C"]=g.parent_identity(a,lock)
    elif a.parent_kind in ("E","F"):
        expected={k:lock["external"][p.split("/",1)[0]][p.split("/",1)[1]] for k,p,_,_ in lock["source_spec"] if k!="role"}
        expected.update(replay=lock["external"]["a"]["replay/public-info-proof-v2.jsonl"],tool_supplement=lock["external"]["c"]["supplement.jsonl"])
        aux=(0.,0.) if a.parent_kind=="E" else (.5,.25)
        if (selected["init_sha256"]!=c or selected["source_rows_sha256"]!=expected or
                (selected["qk_weight"],selected["value_identity_weight"])!=aux or
                any(selected[k]!=run[k] for k in ("init_sha256","input_lock_sha256","source_rows_sha256","qk_weight","value_identity_weight"))):
            raise ValueError("wrong named E/F lineage or curriculum")
        require_hash(a.parent_run.parent.parent/"inputs.json",selected["input_lock_sha256"])
        detail["parent_input_lock"]=selected["input_lock_sha256"]
    elif a.parent_kind=="H":
        detail=previous_h(a,lock,selected,run)
    else:
        original_path=a.parent_run.parent.parent/"inputs.json";original=read(original_path)
        if (original["input_lock_sha256"]!=G_LOCK or original["source_spec"]!=lock["source_spec"] or
                run.get("inputs")!=selected.get("inputs")):raise ValueError("G original input lock or terminal record mismatch")
        g.exposure(selected,lock,n,original["parent"]["checkpoint_sha256"])
        g.exposure(run,lock,run["steps_done"],original["parent"]["checkpoint_sha256"])
        detail["parent_input_lock"]=digest(original_path)
    return {**detail,"kind":a.parent_kind,"checkpoint_sha256":a.parent_sha,"path":str(a.parent),
            "sidecar_sha256":digest(side),"run_path":str(a.parent_run),"run_sha256":digest(a.parent_run),
            "step":n,"terminal_step":run["steps_done"],"status":status,"terminal_at":run.get("stopped_at") or run.get("finished_at")}


def split_geometry(a,lock):
    m=read(a.degree/"manifest.json");layout=read(a.degree/"scenes.json")
    require_hash(a.degree/"scenes.json",m["scenes_sha256"])
    if m["train_sha256"]!=lock["external"]["bridge"]["train-broken.jsonl"]:raise ValueError("degree source differs")
    idx={s["scene"]:s for s in layout}
    tiny={k for k,v in idx.items() if v["tiny_fit"]};fixed={k for k,v in idx.items() if v["fixed_fit"]}
    if len(idx)!=len(layout) or (len(idx),len(tiny),len(fixed),len(tiny&fixed))!=(512,16,100,16):
        raise ValueError("expected 16 focus, 84 other old-fit and 412 outside-old-fit scenes")
    refs={}
    for shard,scenes in (("tiny-fit",tiny),("remainder",set(idx)-tiny)):
        folder=a.degree/shard;source=folder/"degree-control-fit.jsonl";meta=read(folder/"manifest.json")
        require_hash(source,meta["files"][source.name]["sha256"])
        rows=[json.loads(s) for s in source.read_bytes().splitlines()]
        want={(k,v,f) for k in scenes for v in ("base","counter","sham") for f in ("probe_forward","probe_reverse")}
        if (meta["controls_per_stage"]!=len(scenes) or len(rows)!=len(want) or
                {(r["scene"],r["view"],r["facet"]) for r in rows}!=want):
            raise ValueError("opened degree partition is partial, mixed or duplicated")
        for r in rows:
            key=r["id"]
            if key in refs:raise ValueError("H source row reused between partitions")
            refs[key]=(r["question"],r["answer"],r["messages"])
    wanted=dict(refs)
    with (a.bridge/"train-broken.jsonl").open("rb") as f:
        for raw in f:
            r=json.loads(raw)
            if r["id"] in wanted:
                if wanted.pop(r["id"])!=(r["question"],r["answer"],r["messages"]):raise ValueError("degree row no longer equals original train row")
    if wanted:raise ValueError("degree panels include rows absent from original train source")
    return {"tiny_fit":16,"remainder":496,"previous_fit_in_remainder":84,"outside_previous_fit_in_remainder":412}


def preflight(a):
    require_hash(BUNDLE/"h-lock.json",a.lock_sha);h=read(BUNDLE/"h-lock.json")
    if h["g_lock_sha256"]!=G_LOCK:raise ValueError("unrecognized G release")
    require_hash(G/"g-lock.json",G_LOCK);lock=read(G/"g-lock.json")
    for folder,hashes in ((BUNDLE,h["files"]),(a.degree,h["degree_files"]),(G,lock["local_files"])):
        for n,v in hashes.items():require_hash(folder/n,v)
    required={"manifest.json","scenes.json",*[d+"/"+f for d in ("tiny-fit","remainder") for f in ("manifest.json","degree-control-fit.jsonl")]}
    if not required<=h["degree_files"].keys() or not {"train_h_scene.py","run_h_scene_gate.py","sampler-audit.json"}<=h["files"].keys():
        raise ValueError("H lock missing training or evaluation inputs")
    for group,files in lock["external"].items():
        for n,v in files.items():require_hash(getattr(a,group)/n,v)
    require_hash(a.persona,lock["persona_sha256"])
    if any(read(a.persona)!=read(root/"persona.json") for root in (a.role,a.matched,a.rewire)):raise ValueError("persona content mismatch")
    if (a.steps<1 or sorted(set(a.gates))!=a.gates or not a.gates or a.gates[0]<1 or a.gates[-1]!=a.steps or
            a.save_every<1 or not 0<a.log_every<=500 or a.eval_batch<1 or a.cpu_threads<1 or not 0<a.lr<1 or
            not 0<=a.first_weight<float("inf")):raise ValueError("invalid budgets or gate steps")
    reg={"deployment":False,"h_lock_sha256":a.lock_sha,"g_lock_sha256":G_LOCK,"parent":checked_parent(a,lock),
         "source_paths":[str(g.get_path(a,ref)) for _,ref,_,_ in lock["source_spec"]],
         "degree_geometry":split_geometry(a,lock),"info":{"remainder":"H training source" if a.scene_scope=="all" else "held out of H whole-scene sampling; previously eligible E/F and G train source"},
         "settings":{k:v for k,v in vars(a).items() if not isinstance(v,Path) and k not in ("action","lock_sha","parent_sha","parent_kind")},
         "roots":{k:str(getattr(a,k)) for k in (*lock["external"],"degree","persona")},"python_sha256":digest(Path(sys.executable))}
    return lock,reg


def matched_name_groups(raw):
    by=defaultdict(dict)
    for line in raw.read_bytes().splitlines():
        r=json.loads(line);k=(r["view"],r["slot"]);scene=by[r["group"]]
        if k in scene:raise ValueError("duplicate old-name panel row")
        ok=r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline")
        if ok!=r["correct"]:raise ValueError("old name strict score disagrees with tokens and stop")
        scene[k]=ok
    expected={(v,s) for v in VIEWS for s in ROLES}
    if len(by)!=100 or any(set(items)!=expected for items in by.values()):raise ValueError("incomplete old-name groups")
    result={}
    for v in VIEWS:
        for name,slots in (("left-right",("left","right")),("larger-smaller",("larger","smaller")),("all-six",ROLES)):
            result["matched/"+v+"/"+name]={"n":len(by),"correct":sum(all(s[v,f] for f in slots) for s in by.values())}
    return result


def scored_fractions(previous,current):
    if previous.keys()!=current.keys():raise ValueError("old-name hard metrics changed")
    result={};fail=[]
    for k,x in previous.items():
        y=current[k];n=x["n"]
        if n<100 or n!=y["n"] or not 0<=y["correct"]<=n or not 0<=x["correct"]<=n:raise ValueError("inconsistent old-name denominator")
        delta=y["correct"]-x["correct"];result[k]=100*delta/n
        if 100*delta < -5*n:fail.append(k)
    return result,fail


def degree_panel(a,where,split,count,scoring,path,name,model_sha):
    d=job(a,name,[G/"eval_entity_bridge_degree.py",*scoring,"--persona",a.persona,"--pack",where,"--split",split],path,RAW)
    inputs=read(d/"inputs.json");res=read(d/"summary.json");raw=d/"raw.jsonl"
    if (inputs["model"]!=model_sha or res["scenes"]!=count or res["groups"]["all"]["degree_changed_and_stable_all6"]["n"]!=count or
            digest(raw)!=res["raw_sha256"]):raise ValueError("degree gate was partial or scored another weight")
    return {"scenes":count,"groups":res["groups"],"all":res["all"],"raw_sha256":res["raw_sha256"]}


def exposure(a,lock,step,rec):
    sources={k:lock["external"][p.split("/",1)[0]][p.split("/",1)[1]] for k,p,_,_ in lock["source_spec"]}
    sources.update(replay=lock["external"]["a"]["replay/public-info-proof-v2.jsonl"],tool_supplement=lock["external"]["c"]["supplement.jsonl"])
    quotas={**rec["review_quotas"],"broken":a.scene_rows,"replay":48,"tool_supplement":6}
    counts=rec["source_rows_consumed"];sizes=rec["source_rows"]
    if (rec["source_rows_sha256"]!=sources or rec["input_lock_sha256"]!=digest(a.out/"inputs.json") or
            set(quotas)!=set(sources) or sum(quotas.values())!=120 or counts!={k:q*step for k,q in quotas.items()} or
            any(rec[k]!=getattr(a,k) for k in ("scene_scope","scene_rows","first_weight","chat_plan","steps","seed","lr")) or
            rec["first_token_counts"]!=dict.fromkeys(("是","否","无法确定"),a.scene_rows*step//3) or rec["total_replay_rows_consumed"]!=54*step):
        raise ValueError("actual H per-source or first-token exposure differs from registered run")
    allowed={s["scene"] for s in read(a.degree/"scenes.json") if a.scene_scope=="all" or s["tiny_fit"]}
    visits=rec["scene_visits"]
    if (set(visits)-allowed or sum(visits.values())!=a.scene_rows*step//6 or
            rec["ordinary_six_capability_rows"]!=dict.fromkeys(g.base.ABILITIES,step*8)):
        raise ValueError("actual scene or six-capability exposure differs")
    trace=a.out/"train/ordered-draws.bin";left=step*120*5;hashed=hashlib.sha256()
    with trace.open("rb") as f:
        while left:
            data=f.read(min(left,1<<20))
            if not data:raise ValueError("truncated ordered H draw trace")
            hashed.update(data);left-=len(data)
    if hashed.hexdigest()!=rec["draw_sha256"]:raise ValueError("snapshot differs from original ordered draws")
    return {"source_rows_consumed":counts,"source_file_epochs":{k:c/sizes[k] for k,c in counts.items()},
            "scene_count":len(allowed),"distinct_seen":len(visits),"scene_epochs":sum(visits.values())/len(allowed),
            "first_token_counts":rec["first_token_counts"],"draw_sha256":rec["draw_sha256"]}


def match_prospective_schedule(a,step,actual,proof):
    if a.seed==42 and step in (64,256,512) and proof.is_file():
        mode=f"{a.scene_scope}/{a.scene_rows}/chat-"+("7+1" if a.chat_plan else "uniform")
        expected=read(proof)["trace"][mode][str(step)]["draw_sha256"]
        if expected!=actual["draw_sha256"]:raise ValueError("ordered draws differ from the independently frozen schedule")
        actual["independent_draw_sha256"]=expected


def evaluate(a,lock,reg,step,model,record):
    if step and step not in a.gates:return []
    h=record["checkpoint_sha256"];require_hash(model,h)
    if step and (record.get("steps_done")!=step or record.get("init_sha256")!=reg["parent"]["checkpoint_sha256"]):
        raise ValueError("H gate received an unrelated snapshot")
    path=a.out/f"evaluations/step-{step}";path.mkdir(parents=True,exist_ok=True)
    identity={"step":step,"checkpoint_sha256":h,"h_inputs_sha256":digest(a.out/"inputs.json")}
    if step:
        actual=exposure(a,lock,step,record)
        match_prospective_schedule(a,step,actual,BUNDLE/"sampler-audit.json")
        save(path/"exposure.json",actual)
    stamp=path/"identity.json"
    if stamp.exists() and read(stamp)!=identity:raise ValueError("gate checkpoint or inputs changed")
    save(stamp,identity)
    common=["--model",model,"--device",a.device,"--batch-size",a.eval_batch]
    scoring=[*common,"--tools",a.a/"tools","--tokens",32]
    mdir=job(a,"matrix",[a.a/"scripts/eval_multihop_matrix.py","eval",*common,"--cases",a.a/"matrix/cases.jsonl","--persona",a.persona],path,["raw.jsonl","summary.json"])
    matrix=matrix_raw(mdir,a.a/"matrix/cases.jsonl")
    previous=read(a.out/"evaluations/step-0/report.json") if step else None
    if previous and previous["checkpoint_sha256"]!=reg["parent"]["checkpoint_sha256"]:raise ValueError("step-0 is not this parent")
    baselines={k:v["matrix"] for k,v in lock["six_references"].items()};baselines["direct-parent"]=previous["matrix"] if previous else matrix
    matrix_cmp={k:matrix_gate(v,matrix) for k,v in baselines.items()}
    matrix_loss=[f"matrix/{k}/{cap}" for k,d in matrix_cmp.items() for cap in d["regressions_over_five_points"]]
    matched=job(a,"matched-name",[a.matched/"eval_matched_binding_names.py","score",*scoring,"--pack",a.matched,"--persona",a.matched/"persona.json"],path,RAW)
    if read(matched/"inputs.json")["sha256"]["model"]!=h:raise ValueError("old-name model mismatch")
    names=matched_name_groups(matched/"raw.jsonl")
    role=job(a,"plain-role",[a.role/"eval_one_fact_name_roles.py",*scoring,"--pack",a.role],path,["inputs.json",*[s+"."+f for s in g.SPLITS for f in ("summary.json","raw.jsonl")]])
    if read(role/"inputs.json")["model_sha256"]!=h:raise ValueError("single-fact model mismatch")
    role_report={}
    for s,n in zip(g.SPLITS,(384,120,120)):
        r=read(role/(s+".summary.json"))
        if r["pairs"]!=n or r["rows"]["all"]["strict_exact_plus_stop"]["n"]!=24*n:raise ValueError("partial role panel")
        role_report[s]={k:r["whole_entity_pairs"][k] for k in ("copy-all8","position-all8","role-all8")}
        if s!="train":names.update({"plain/"+s+"/"+k:v for k,v in role_report[s].items()})
    one=job(a,"bridge-one",[G/"eval_entity_bridge.py",*scoring,"--pack",a.bridge,"--stages","one","--split","dev","--persona",a.persona],path,RAW)
    br=read(one/"summary.json")["stages"]["one"]
    if read(one/"inputs.json")["sha256"]["model"]!=h or br["scenes"]!=100:raise ValueError("old bridge-name model or denominator differs")
    names["bridge/one/left-right"]=br["groups"]["roles_both_base"]
    name_delta,name_loss=scored_fractions(previous["old_name_groups"] if previous else names,names)
    hard=matrix_loss+["name/"+k for k in name_loss]
    save(path/"hard-decision.json",{**identity,"six_capability":matrix_cmp,"name_delta_points":name_delta,"failures":hard})
    degrees={"tiny16":degree_panel(a,a.degree/"tiny-fit","fit",16,scoring,path,"tiny16",h),
             "remainder496":degree_panel(a,a.degree/"remainder","fit",496,scoring,path,"remainder496",h),
             "open_dev100":degree_panel(a,a.bridge,"dev",100,scoring,path,"open-degree600",h)}
    rewire=job(a,"independent-h2",[a.rewire/"eval_open_rewire.py",*scoring,"--pack",a.rewire,"--hops","2"],path,RAW)
    rw=read(rewire/"summary.json")
    if read(rewire/"inputs.json")["model"]!=h or rw["strict_groups"]["h2/all24-both-cohorts"]["n"]!=120:raise ValueError("incomplete independent two-hop gate")
    report={**identity,"deployment":False,"matrix":matrix,"matrix_comparisons":matrix_cmp,"old_name_groups":names,
            "old_name_delta_points":name_delta,"hard_failures":hard,"plain_role":role_report,"bridge_one":br["groups"],
            "degree":degrees,"remainder_exposure":reg["info"]["remainder"],"independent_h2":rw["strict_groups"],"finished_at":now()}
    save(path/"report.json",report);print(f"gate_finished_at={report['finished_at']} step={step} failures={hard}",flush=True)
    return hard if step else []


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("action",choices=("preflight","launch","rescore"))
    for k in ("parent","parent-run","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--parent-kind",choices=("C2k","E","F","G","H"),required=True)
    for k in ("parent-sha","lock-sha"):p.add_argument("--"+k,required=True)
    for k,default in (("degree",BUNDLE/"degree"),("a",g.A),("role",g.GPU/"single-fact-role-course-20261202-v2"),
            ("engine",g.GPU/"single-fact-role-engine-20261202-v1"),("bridge",g.A/"course/bridge-v2"),
            ("c",g.GPU/"char-tools-continuation-20261202-pkg-v2"),("matched",g.A/"course/matched-binding-ac"),
            ("rewire",g.A/"course/open-degree-rewire-v1"),("persona",Path("/root/runs/elementary-20m-runs/persona.json"))):
        p.add_argument("--"+k,type=Path,default=default)
    for k,v in (("steps",512),("seed",42),("scene-rows",36),("log-every",32),("save-every",64),("eval-batch",32),("cpu-threads",2)):
        p.add_argument("--"+k,type=int,default=v,choices=(24,36) if k=="scene-rows" else None)
    p.add_argument("--scene-scope",choices=("tiny_fit","all"),default="tiny_fit")
    p.add_argument("--gates",type=lambda v:[int(s) for s in v.split(",")],default=[64,256,512])
    p.add_argument("--lr",type=float,default=.0001);p.add_argument("--first-weight",type=float,default=0.)
    p.add_argument("--chat-plan",action=argparse.BooleanOptionalAction,default=True);p.add_argument("--device",default="cuda",choices=("cuda","cpu"))
    a=p.parse_args()
    for k,v in vars(a).items():
        if isinstance(v,Path):setattr(a,k,v.resolve())
    print(f"preflight_started_at={now()}",flush=True);lock,reg=preflight(a)
    if a.action=="preflight":print(json.dumps(reg,ensure_ascii=False));return
    if a.action=="launch":a.out.mkdir(parents=True,exist_ok=False)
    with exclusive(a.out):
        if a.action=="rescore" and read(a.out/"inputs.json")!=reg:raise ValueError("rescore contract differs")
        if a.action=="launch":save(a.out/"inputs.json",reg)
        callback=lambda n,p,m:evaluate(a,lock,reg,n,p,m)
        callback(0,a.parent,{"checkpoint_sha256":a.parent_sha})
        if a.action=="rescore":
            for n in a.gates:
                m=a.out/"train"/("candidate.json" if n==a.steps else f"candidate.step{n}.json")
                side=Path(str(m)+".meta.json")
                if side.exists():callback(n,m,read(side))
            return
        import train_h_scene
        with (a.out/"training.log").open("x",encoding="utf8",buffering=1) as log,redirect_stdout(log),redirect_stderr(log):
            train_h_scene.train(a,reg,callback)
        run=read(a.out/"train/run.json")
        result={k:run.get(k) for k in ("status","steps_done","finished_at","stopped_at","gate_failures","checkpoint_sha256")}
        save(a.out/"result.json",dict(result,deployment=False));print(json.dumps(result),flush=True)


if __name__=="__main__":main()
