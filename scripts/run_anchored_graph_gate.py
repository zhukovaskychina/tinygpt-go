"""Use every K retention and reasoning gate while training S's unchanged replay plus complete graphs."""
import argparse
from collections import Counter
from contextlib import redirect_stderr,redirect_stdout
from pathlib import Path
import json
import struct
import sys

import run_k_paired_gate as k
import train_anchored_graph as study

HERE=Path(__file__).resolve().parent
S_SHA="8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b"
S_REG="8cbb3dae9e2d8a7d316b7c0572eb5028337bf46feacbb7d4df8551df7c82fe1c"
K_LOCK="3593eff8e6e7cf8abf4e7f0daa3ae5baea942ea4b571f92c7749dda938cbac33"


def config():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument("--study-lock-sha",required=True)
    own,rest=p.parse_known_args();sys.argv[1:]=rest
    a=k.config();a.study_lock=own.study_lock_sha
    k.check(a.lock_sha==K_LOCK and a.parent_kind=="S" and a.parent_sha==S_SHA,"anchored graph needs the admitted S1024")
    a.lr=.00001
    return a


def register(a,h):
    h.require_hash(HERE/"study-lock.json",a.study_lock)
    contract=k.load(HERE/"study-lock.json")
    k.check_files(HERE,contract["files"])
    gl,reg,kl=k.register(a,h)
    k.check(reg["parent"]["step"]==1024 and reg["parent"]["status"]=="finished" and not reg["parent"]["hard_failures"],"S1024 must pass its actual gates")
    original_source=a.parent_run.parent.parent/"inputs.json";h.require_hash(original_source,S_REG)
    original=k.load(original_source)
    sources={name:Path(original["paths"][name]) for name in original["source_order"]}
    k.check(tuple(sources)==tuple(study.QUOTAS)[:-1],"wrong S original source registry")
    sources["graph"]=a.graph/"train.jsonl"
    src_shas={name:k.digest(path) for name,path in sources.items()}
    k.check(src_shas=={**original["source_rows_sha256"],"graph":kl["source_sha256"]["graph"]},"S/K training source differs")
    k.check(a.first_weight==study.FIRST_WEIGHT and a.lr==1e-5 and original["kl_strength"]==study.s.STRENGTH,"wrong declared coefficients")
    k.check(original["teacher_sha256"]=={"parent":original["init_sha256"],"chat":gl["six_references"]["A"]["weight"],
            "tools":gl["six_references"]["run1"]["weight"]},"wrong frozen S teachers")
    for name,path in original["teachers"].items():h.require_hash(Path(path),original["teacher_sha256"][name])
    eligible,excluded=study.s.filtered_binding(sources["binding"],a.matched/"cases.jsonl")
    orig_ban=a.parent_run.parent.parent/"excluded-binding.bin";h.require_hash(orig_ban,original["binding_excluded_indices_sha256"])
    k.check(len(eligible)==7882 and len(excluded)==708 and orig_ban.read_bytes()==b"".join(struct.pack("<I",i) for i in excluded),"four-name replay boundary differs")
    audited=k.load(HERE/"sampler144.json")
    k.check(audited["source_order"]==list(study.QUOTAS) and audited["source_sha256"]==src_shas and
            audited["batch"]==144 and audited["seed"]==a.seed,"independent schedule used a different source registration")
    proof=audited["gates"]
    k.check(all(str(n) in proof for n in (*a.gates,1024)) and proof["1024"]["old"]==reg["parent"]["ordered_draws_sha256"],"missing independently verified S/K 144-row schedule")
    reg.update(schema="anchored-S-plus-K-144-v1",study_lock_sha256=a.study_lock,teacher_sha256=original["teacher_sha256"],
               teachers=original["teachers"],s_training_inputs_sha256=S_REG,base_k_sources_sha256=reg["source_sha256"],
               sources={n:str(src) for n,src in sources.items()},source_sha256=src_shas,source_order=list(study.QUOTAS),
               source_quotas=study.QUOTAS,binding_excluded_rows=len(excluded),binding_eligible_rows=6*len(eligible),
               scheduler=("S from seed 42 and K from seed 42, each with its original independent stream"),
               loss_coefficients={"native_ce_per_row":1/144,"teacher_correct_token_KL_original_row":1/120,
                   "graph_first_ce_per_row":.25/24,"temperature":2.0,"parent":"I2k","tools":"run1","chat":"A"},
               graph_teacher=None,total_batch=144,ordinary_old_replay=54,tool_supplement=24,replay_fraction=78/144,excluded_replay_capabilities=[])
    reg["settings"].update(lr=a.lr,batch=144,teacher_strength=study.s.STRENGTH,graph_first_weight=.25)
    return gl,reg,kl,eligible,proof


def exposure(a,reg,side,step,kl):
    """Verify ordered, committed solver-free model inputs from trace, physical graph rows and retained S prefixes."""
    h=study.DrawHashes();expected=k.load(HERE/"sampler144.json")["gates"][str(step)]
    k.check(side["steps_done"]==step and side["batch"]==144 and side["init_sha256"]==a.parent_sha
            and side["source_rows_sha256"]==reg["source_sha256"] and side["input_lock_sha256"]==k.digest(a.out/"inputs.json"),"wrong student/input registration")
    names=list(study.QUOTAS);rows=side["source_rows"];caps=Counter();counts=Counter();labels=Counter();visits=Counter()
    with Path(reg["sources"]["replay"]).open("rb") as f:cap_names=[json.loads(line)["capability"] for line in f]
    graph=k.load_graph(a.graph);by_scene={sc["scene"]:sc for by_kind in graph.values() for sc in by_kind}
    with (a.graph/"train.jsonl").open("rb") as f:labels_by_i=[json.loads(s)["answer"] for s in f]
    with (a.out/"train/ordered-draws.bin").open("rb") as draw,(a.out/"train/teachers.bin").open("rb") as teachers,(a.out/"train/scene-draws.jsonl").open("rb") as scenes:
        for n in range(1,step+1):
            raw=draw.read(720);mask=teachers.read(144)
            k.check(len(raw)==720 and len(mask)==144,"short optimizer or teacher trace")
            group=json.loads(scenes.readline());sc=group["scenes"]
            k.check(n==group["step"] and len(sc)==2 and [by_scene[x]["kind"] for x in sc]==list(study.k.KINDS),"graph draw membership changed")
            pairs=[]
            for src,i in struct.iter_unpack("<BI",raw):
                k.check(src<len(names) and i<rows[names[src]],"invalid optimizer row")
                key=names[src]
                if key=="replay":
                    cap=cap_names[i];caps[cap]+=1;t=cap if cap in ("chat","tools") else None
                elif key=="graph":t=None;labels[labels_by_i[i]]+=1
                elif key=="supplement":t="tools"
                else:t="parent"
                pairs.append((key,i,t))
            k.check(Counter(x[0] for x in pairs)==study.QUOTAS,"wrong per-step source quota")
            wanted=[("graph",i,None) for name in sc for rep in study.k.REPS for i in by_scene[name]["representations"][rep]]
            k.check(pairs[120:]==wanted,"incomplete graph base and augmentation")
            actual,teacher_ids=h.consume(pairs)
            k.check(actual==raw and teacher_ids==mask,"teacher IDs or row order changed")
            counts.update(x[0] for x in pairs);visits.update(sc)
    hashes=h.values()
    k.check(all(hashes[q]==expected[q] for q in hashes) and hashes==side["draw_hashes"],"actual optimizer draws disagree with prospectively frozen input")
    k.check(counts==side["source_rows_consumed"] and visits==side["scene_visits"] and labels==side["first_token_counts"]
            and labels==dict.fromkeys(study.k.LABELS,8*step),"wrong graph or source exposure")
    k.check(caps==side["old_cap_consumed"] and caps=={c:v*step for c,v in study.CAP_QUOTAS.items()},"wrong six-capability replay")
    k.check(side["teacher_total_tokens"]==expected["teacher_total_tokens"] and all(0<=side["teacher_correct_tokens"][q]<=n
            for q,n in expected["teacher_total_tokens"].items()),"wrong teacher counts")
    return {"source_rows_consumed":dict(counts),"effective_epochs":side["effective_source_epochs"],"old_cap_consumed":dict(caps),
            "graph_scene_epochs":2*step/len(by_scene),"distinct_scenes":len(visits),"graph_first_counts":dict(labels),
            "teacher_correct_tokens":side["teacher_correct_tokens"],"teacher_total_tokens":side["teacher_total_tokens"],
            "draw_hashes":hashes,"replay_fraction":78/144}


def main():
    a=config();sys.path.insert(0,str(a.h))
    import run_h_scene_gate as h
    from anchored_graph_k_evaluation import evaluate
    k.check(Path(h.__file__).resolve()==a.h/"run_h_scene_gate.py","unregistered H engine")
    gl,reg,kl,eligible,proof=register(a,h)
    if a.action=="preflight":
        print(json.dumps(reg,ensure_ascii=False),flush=True);return
    a.out.mkdir(parents=True,exist_ok=False)
    with h.exclusive(a.out):
        h.save(a.out/"inputs.json",reg)
        with (a.out/"training.log").open("x",encoding="utf8",buffering=1) as log,redirect_stdout(log),redirect_stderr(log):
            baseline=evaluate(a,h,gl,reg,kl,0,a.parent,{"checkpoint_sha256":a.parent_sha})
            if baseline:
                stopped=h.now();h.save(a.out/"result.json",{"deployment":False,"status":"parent-gate-stopped","steps_done":0,
                    "gate_failures":baseline,"stopped_at":stopped,"checkpoint_sha256":a.parent_sha})
                print(f"stopped_at={stopped} step=0 failures={baseline}",flush=True);return
            result=study.fit(a,reg,eligible,lambda n,p,side:evaluate(a,h,gl,reg,kl,n,p,side),h,proof)
        h.save(a.out/"result.json",{k:result.get(k) for k in ("deployment","status","steps_done","checkpoint_sha256","gate_failures","finished_at","stopped_at")})


if __name__=="__main__":main()
