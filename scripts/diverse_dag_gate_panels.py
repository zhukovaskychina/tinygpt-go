"""Score and revalidate the three extra public panels of the diverse two-hop training gate."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import uuid

from eval_binding_multihop import measure_chunk,sha
from score_diverse_dag_cpu import summarize


TAGS=("dag-first-visit-fit","dag-original-open","dag-screened-open")
LOCKS={"course":"1fcb4d7bd60cec2c014e59ba329803ba0a3776282080187719796056cda3aab7",
       "original":"28f0cfeb0662198a3ced4383e266b49820be302725081b43788a752d0697faf0",
       "screened":"ccf3d1b41182d5f81fa9b8e4041b6a03a17f2f3c6150c3ab15d811ca7835954e",
       "neighborhood":"8640aa044feea93d3ec3f74444ca05edb573180b3ca0f2c869d559cb62e25dbc",
       "persona":"8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888"}
CODE={"torch_gpt.py":"0ddce756da3fb498ec33e0485345cea20478e6c3487bb3083aa559ed748f8b15",
      "torch_train.py":"9d97cdcd93ccc85e93c8d410e9d224ad4423752bea1dc468e7b74e4f7ec11158",
      "eval_binding_multihop.py":"fd3e6ae0c4f518a05c2f75b4d2ca1b33935df533f91708ba742d3017855ad9de",
      "score_diverse_dag_cpu.py":"7eaf19cabb9a0141ecbe36123b461c8070751bd3c8330ea3718d31e971a149f5"}


def require(condition,message):
    if not condition:raise ValueError(message)


def read(p):
    return json.loads(p.read_bytes())


def write(p,d):
    with p.open("x",encoding="utf8",newline="\n") as f:
        json.dump(d,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n")


def first_visits(fit,visits,train):
    """Use the physical 12 input bytes attached to each real scene's first scheduled visit."""
    rows=list(map(json.loads,fit.read_bytes().splitlines()))
    wanted={r["id"]:r for r in rows};first={};visited=set()
    require(len(rows)==len(wanted),"duplicate first-visit row")
    with train.open("rb") as src,visits.open("rb") as heads:
        for index,line in enumerate(heads):
            h=json.loads(line);step=index//2+1;position=index*12
            require(h["step"]==step and h["first_row_0based"]==position and h["rows"]==12,"invalid physical offset")
            physical=[next(src) for _ in range(12)]
            if index%2==0:continue
            base=h["scene"];fresh=base not in visited
            require(fresh==(h["visit"]==1),"first visit disagrees with chronological trace")
            visited.add(base)
            if fresh:
                sid=h["visit_scene"];require(sid not in first,"first visit id reused");first[sid]=step
                for raw in physical:
                    q=json.loads(raw)
                    require(q["step"]==step and q["visit"]==1 and q["scene"]==sid and q["base_scene"]==base
                            and wanted.pop(q["id"],None)==q,"fit row differs from optimized physical input")
        require(not src.read(1) and not wanted,"fit input has missing or extra rows")
    return rows,first


def registry(a):
    roots=(a.dag_course,a.dag_original,a.dag_screened)
    manifests=[]
    for k,d in zip(("course","original","screened"),roots):
        p=d/"manifest.json";require(sha(p)==LOCKS[k],"changed "+k+" manifest");manifests.append(read(p))
    require(sha(a.dag_neighborhood)==LOCKS["neighborhood"] and sha(a.persona)==LOCKS["persona"],"changed local graph categories or persona")
    present=set(read(a.dag_neighborhood)["dev_family_ids_with_neighborhood_seen"])
    require(len(present)==9,"wrong local-overlap denominator")
    for d,m,files in zip(roots,manifests,(("fit.jsonl","train.jsonl","visits.jsonl"),("families.json","dev.jsonl"),("families.json","dev.jsonl"))):
        for f in files:require(sha(d/f)==m["files"][f],"changed "+f)
    fit,first=first_visits(a.dag_course/"fit.jsonl",a.dag_course/"visits.jsonl",a.dag_course/"train.jsonl")
    require(len(first)==288 and len(fit)==3456,"incomplete registered fit")
    panels={}
    for tag,folder,split,family_folder in ((TAGS[0],roots[0],"fit",roots[1]),(TAGS[1],roots[1],"dev",roots[1]),(TAGS[2],roots[2],"dev",roots[2])):
        path=folder/(split+".jsonl")
        rows=fit if split=="fit" else list(map(json.loads,path.read_bytes().splitlines()))
        fam={r["scene"]:r for r in read(family_folder/"families.json") if r["split"]==("train" if split=="fit" else "dev")}
        scene_meta={}
        for r in rows:
            ref=fam[r["base_scene"] if split=="fit" else r["scene"]]
            marks=(ref["family"],ref["weak_unrooted_family"],first.get(r["scene"]))
            require(scene_meta.setdefault(r["scene"],marks)==marks,"inconsistent scene metadata")
        families={v[0] for v in scene_meta.values()}
        require((len(rows),len(scene_meta),len(families))==((3456,288,48) if split=="fit" else (648,54,18))
                and len({r["id"] for r in rows})==len(rows),"incorrect panel population")
        panels[tag]=(path,rows,scene_meta)
    return panels,present


def subset(rows):
    if not rows:return {"scenes":0,"rows":0,"metrics":None}
    return {"scenes":len({r["scene"] for r in rows}),"rows":len(rows),"metrics":summarize(rows)["all"]}


def analyze(source,raw,meta,tag,step,present):
    require(len(raw)==len(source),"missing scored rows")
    for q,r in zip(source,raw,strict=True):
        require(all(q[k]==r[k] for k in ("id","question","answer","scene","representation","world","cell","width","layout"))
                and (r["family"],r["weak_family"],r["first_visit_step"])==meta[r["scene"]],"scored case differs from registered row")
        require(r["correct"]==(r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline")),"incorrect strict token/stop result")
    measures=summarize(raw)
    if tag==TAGS[0]:
        observed=[r for r in raw if r["first_visit_step"]<=step]
        unobserved=[r for r in raw if r["first_visit_step"]>step]
        groups={"consumed_first_visit":subset(observed),"not_yet_consumed":subset(unobserved)}
        semantics="All scheduled first visits, split at the checkpoint step. Zero consumed at initialization."
    else:
        groups={"local_neighborhood_seen":subset([r for r in raw if r["family"] in present]),
                "local_neighborhood_new":subset([r for r in raw if r["family"] not in present])}
        semantics="Opened 18 held-out graph families. Both views use identical structures."
    return dict(metrics=measures["all"],by_family_and_layout=measures,groups=groups,semantics=semantics)


def score_panels(args,step,model,model_sha,gate):
    """Return three signed reports; reuse complete attempts only, preserving partial predecessors."""
    model=Path(model);gate=Path(gate);gate.mkdir(exist_ok=True,parents=True)
    require(sha(model)==model_sha and type(step) is int and 0<=step<=6000,"wrong training checkpoint or step")
    panels,present=registry(args)
    import torch
    sys.path.insert(0,str(args.a/"tools"))
    import torch_gpt as tg
    import torch_train as tt
    import eval_binding_multihop as native
    import score_diverse_dag_cpu as scorer
    for m in (tg,tt,native,scorer):
        p=Path(m.__file__);require(sha(p)==CODE[p.name],"changed native scoring module "+p.name)
    dev=str(args.device)
    require(dev in ("cuda","cpu") and args.eval_batch>0,"invalid evaluation settings")
    if dev=="cpu":torch.set_num_threads(args.cpu_threads)
    config=enc=net=None
    prefix=tt.PREFIX.format(**read(args.persona))
    reports={}
    for tag,(path,source,meta) in panels.items():
        base=gate/tag;base.mkdir(exist_ok=True)
        source_sha=sha(path);ids=dict(step=step,model_sha256=model_sha,source_sha256=source_sha,device=dev,
            cpu_threads=args.cpu_threads if dev=="cpu" else None,batch_size=args.eval_batch,greedy_tokens=32,
            torch=str(torch.__version__),persona_sha256=LOCKS["persona"],registration=LOCKS,native=CODE,
            gate_module_sha256=sha(Path(__file__)),rows=len(source),scene_count=len(meta),deployment=False)
        receipt=base/"completed.json"
        if receipt.exists():
            doc=read(receipt);name=doc["attempt"]
            require(re.fullmatch(r"attempt-[1-9][0-9]*",name) is not None and {k:doc[k] for k in ("step","model_sha256","source_sha256")}==
                    {k:ids[k] for k in ("step","model_sha256","source_sha256")},"wrong completed gate identity")
            node=base/name
            require(set(doc["outputs"])=={"inputs.json","summary.json","raw.jsonl"} and
                    all(sha(node/n)==v for n,v in doc["outputs"].items()) and read(node/"inputs.json")==ids,"invalid receipt or raw outputs")
            summary=read(node/"summary.json");rawrows=list(map(json.loads,(node/"raw.jsonl").read_bytes().splitlines()))
            check=analyze(source,rawrows,meta,tag,step,present)
            require(all(summary[k]==v for k,v in check.items()) and summary["raw_sha256"]==doc["outputs"]["raw.jsonl"],"retained metrics differ")
        else:
            num=max((int(n.name[8:]) for n in base.glob("attempt-*") if re.fullmatch(r"attempt-[1-9][0-9]*",n.name)),default=0)+1
            node=base/f"attempt-{num}";node.mkdir();write(node/"inputs.json",ids)
            if net is None:
                config,vocab,flat=tg.read_checkpoint(model);net=tg.GPT(config).to(dev).requires_grad_(False).eval()
                net.load_flat(flat);del flat;enc=tg.Encoder(vocab)
            rawrows=[];started=datetime.now().astimezone().isoformat(timespec="seconds")
            with (node/"raw.jsonl").open("x",encoding="utf8",newline="\n") as out,torch.inference_mode():
                for off in range(0,len(source),args.eval_batch):
                    cases=source[off:off+args.eval_batch]
                    prompts=[[tg.BOS]+enc.encode(prefix+"问："+q["question"]+"\n答：") for q in cases]
                    require(max(map(len,prompts))+32<=config["context"],"truncated native input")
                    for r,q in zip(measure_chunk(torch,tg,net,enc,prompts,cases,32,dev),cases,strict=True):
                        r.update({k:q[k] for k in ("scene","representation","world","cell","width","layout")})
                        r["family"],r["weak_family"],r["first_visit_step"]=meta[q["scene"]]
                        out.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n");rawrows.append(r)
                    out.flush()
                    if off==0 or len(rawrows)%240<args.eval_batch or len(rawrows)==len(source):
                        print(f"step={step} panel={tag} native_rows={len(rawrows)}/{len(source)}",flush=True)
            summary=analyze(source,rawrows,meta,tag,step,present)
            summary.update(started_at=started,finished_at=datetime.now().astimezone().isoformat(timespec="seconds"),
                           raw_sha256=sha(node/"raw.jsonl"),step=step,model_sha256=model_sha)
            write(node/"summary.json",summary)
            tmp=base/(str(uuid.uuid4())+".partial")
            write(tmp,dict(attempt=node.name,step=step,model_sha256=model_sha,source_sha256=source_sha,
                           outputs={n:sha(node/n) for n in ("inputs.json","raw.jsonl","summary.json")}))
            tmp.replace(receipt)
        reports[tag]={k:summary[k] for k in ("metrics","groups","raw_sha256","semantics")}
        reports[tag].update(step=step,model_sha256=model_sha,source_sha256=source_sha,receipt_sha256=sha(receipt))
    return reports
