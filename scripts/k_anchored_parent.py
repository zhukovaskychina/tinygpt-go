"""Admit a nonzero S candidate only after replaying its immutable same-case repair decisions."""
from collections import Counter
from array import array
import hashlib
import json
from pathlib import Path
import re
import struct
from types import SimpleNamespace

import eval_tool_repair_gate as r
import k_parent_and_names as k

GATES=(128,512,1024)


def check_gate_sequence(steps,reports,chosen):
    k.require(steps and tuple(steps)==GATES[:len(steps)] and chosen==steps[-1] and chosen>0,
              "S must select its completed nonzero terminal gate")
    for n in steps[:-1]:
        report=reports[n]
        k.require(report["repair_only_remaining"] and not report["candidate_eligible"] and
                  bool(report["hard_failures"]), "S continued through a prior decisive gate")
    last=reports[chosen]
    k.require(last["candidate_eligible"] is True and last["hard_failures"]==[],
              "selected S checkpoint failed its original retention gates")


def check_draw_trace(path,records,names,sizes,denominators,quotas,replay_caps,expected_caps,binding_groups,mask_sizes):
    k.require(set(names)==set(quotas) and len(names)==len(quotas) and sum(quotas.values())==120,"invalid S quota registry")
    hashed=hashlib.sha256();totals=Counter();teacher_tokens=Counter()
    with path.open("rb") as f:
        for step in range(1,max(records)+1):
            payload=f.read(600);k.require(len(payload)==600,"S optimizer trace is short")
            hashed.update(payload);by_source=Counter();caps=Counter();binding=[]
            for src,idx in struct.iter_unpack("<BI",payload):
                k.require(src<len(names),"unknown S source ID")
                source=names[src];k.require(idx<sizes[source],"invalid S training row")
                by_source[source]+=1
                teacher="parent"
                if source=="binding":
                    k.require(idx in binding_groups,"S sampled an opened/excluded binding row")
                    binding.append(idx)
                if source=="supplement":teacher="tools"
                if source=="replay":
                    cap=replay_caps[idx];caps[cap]+=1;teacher=cap if cap in ("chat","tools") else None
                if teacher is not None:teacher_tokens[teacher]+=mask_sizes[source][idx]
            k.require(by_source==quotas and caps==expected_caps,"S optimizer batch differs from registration")
            k.require(all(u!=v and binding_groups[u]==binding_groups[v] for u,v in zip(binding[::2],binding[1::2])),"split or repeated S binding pair")
            totals.update(by_source)
            if step in records:
                rec=records[step]
                k.require(rec["ordered_draws_sha256"]==hashed.hexdigest() and rec["source_rows_consumed"]==totals and
                          rec["effective_source_epochs"]=={s:c/denominators[s] for s,c in totals.items()} and
                          rec["old_cap_consumed"]=={s:q*step for s,q in expected_caps.items()} and
                          rec["teacher_total_tokens"]==teacher_tokens and set(rec["teacher_correct_tokens"])==set(teacher_tokens) and
                          all(0 <= rec["teacher_correct_tokens"][t]<=num for t,num in teacher_tokens.items()) and
                          rec["total_tool_rows_consumed"]==32*step and rec["total_replay_rows_consumed"]==78*step and
                          sum(rec["supplement_rows_consumed_by_cell"].values())==24*step,
                          "S teacher mask, trace prefix or effective source use differs")
        k.require(not f.read(1),"S trace extends after the original terminal")


def certify_scores(args,h,lock,root,reg,records,policy):
    old=Path(reg["parent_run"]).parent.parent
    configured=SimpleNamespace(out=root,parent=Path(reg["parent_weight"]),parent_run=Path(reg["parent_run"]),
              init_sha=r.I_MODEL,a=args.a,h_engine=args.h,role_expansion=args.pack,mixed=args.mix,
              expansion_sha=k.I_PACK,persona=args.persona,eval_batch=32)
    ra,_,_,_=r.context(configured)
    refs={tag:ref["matrix"] for tag,ref in lock["six_references"].items()}
    refs["G6k"]=h.read(old/"evaluations/step-0/report.json")["matrix"]
    reports={}
    for n in (0,*records):
        path=root/f"evaluations/step-{n}";report=h.read(path/"report.json");weight=records[n][1]["checkpoint_sha256"] if n else r.I_MODEL
        model=records[n][0] if n else configured.parent
        h.require_hash(model,weight);ra.eval_batch=report["eval_batch"]
        k.require(report["schema"]==policy["gate_schema"] and report["step"]==n and report["checkpoint_sha256"]==weight and
                  report["init_sha256"]==r.I_MODEL and report["gate_code_sha256"]==policy["gate_code_sha256"] and
                  report["helper_sha256"]==r.K_HELPER and report["i_terminal_sha256"]==r.I_RUN and report["i_report_sha256"]==r.I_REPORT and
                  report["g_report_sha256"]==r.G_REPORT and report["deployment"] is False and h.timestamp(report["finished_at"]),
                  "S repair gate identity differs")
        scores=r.collect(ra,h,path,model,weight)
        previous=reports[0]["retention"] if n else scores["retention"]
        verdict=r.decision(h,refs,previous,scores,reports[0]["hard_failures"] if n else r.KNOWN)
        k.require(all(report[key]==val for key,val in {**scores,**verdict}.items()) and
                  report["candidate_eligible"]==bool(n and not verdict["hard_failures"]),"S scores disagree with numeric raw generation")
        if n:h.require_hash(root/"evaluations/step-0/report.json",report["step_zero_report_sha256"])
        else:
            k.require(report["step_zero_report_sha256"] is None and set(report["hard_failures"])==r.KNOWN and
                scores["matrix"]==h.read(old/"evaluations/step-2000/report.json")["matrix"],"S baseline does not reproduce I2k")
        reports[n]=report
    return reports


def check_anchored_parent(a,h,lock):
    """Require the S policy pinned in this K extension and the actual training run's receipts."""
    packet=Path(__file__).resolve().parent;policy=h.read(packet/"s-parent-policy.json")
    h.require_hash(Path(r.__file__),policy["gate_code_sha256"]);h.require_hash(Path(k.__file__),r.K_HELPER)
    root=a.parent_run.parent.parent;reg=h.read(root/"inputs.json");training=h.read(root/"train/inputs.json")
    h.require_hash(root/"inputs.json",policy["registry_sha256"]);h.require_hash(a.parent,a.parent_sha)
    k.require(reg["schema"]=="anchored-role-repair-v1" and reg["deployment"] is False and reg["init_sha256"]==r.I_MODEL and
              reg["parent_run_sha256"]==r.I_RUN and reg["parent_report_sha256"]==r.I_REPORT and
              reg["release_sha256"]==policy["release_sha256"] and reg["trainer_sha256"]==policy["trainer_sha256"] and
              reg["evaluator_sha256"]==policy["gate_code_sha256"] and reg["ordinary_trainer_sha256"]==lock["local_files"]["g_role_trainer.py"] and
              reg["batch"]==120 and reg["steps"]==1024 and tuple(reg["gates"])==GATES and
              training["input_lock_sha256"]==policy["registry_sha256"] and all(training.get(n)==v for n,v in reg.items()),
              "S init, training contract or immutable registry differs")
    k.require(reg["loss_code_sha256"]==policy["loss_code_sha256"] and reg["teacher_sha256"]==
              {"parent":r.I_MODEL,"tools":lock["six_references"]["run1"]["weight"],"chat":lock["six_references"]["A"]["weight"]} and
              reg["kl_strength"]==dict.fromkeys(("parent","chat","tools"),1.0) and reg["temperature"]==2.0 and reg["lr"]==.00001 and
              reg["r_release_sha256"]=="8279234c550f0dedf9a872e341ec3bf622616a1654873e4efb826ec2d95bf237" and
              reg["initial_r_failure_sha256"]=="4ed357936f2bfe91b108567333742e9189613dfb2a8252b0224c96f8a679386b","unregistered S anchors")
    for key,v in reg["teacher_sha256"].items():h.require_hash(Path(reg["teachers"][key]),v)
    k.require(training["checkpoint_config"]==lock["model_config"] and training["device"]=="cuda" and training["optimizer"]=="fresh Adam" and
              training["amp_bfloat16"] is True,"ordinary S architecture or optimizer differs")
    with a.parent.open("rb") as fp:header=fp.read(8192).decode("utf8",errors="ignore")
    match=re.search(r'"config"\s*:\s*',header)
    k.require(match and json.JSONDecoder().raw_decode(header[match.end():])[0]==lock["model_config"],"serialized S topology differs")
    sources={key:getattr(a,group)/relative for key,(group,relative) in policy["source_roots"].items()}
    sizes={};mask_sizes={};binding_groups={};excluded=[];caps=[]
    cases=a.matched/"cases.jsonl";h.require_hash(cases,reg["binding_exclusion_cases_sha256"])
    with cases.open("rb") as fp:opened=[json.loads(v) for v in fp]
    banned_groups={v["group"] for v in opened};banned_questions={v["question"] for v in opened}
    for key,src in sources.items():
        h.require_hash(src,reg["source_rows_sha256"][key])
        mask_sizes[key]=array("I")
        with src.open("rb") as fp:
            for i,line in enumerate(fp):
                row=json.loads(line)
                mask_sizes[key].append(1+sum(1+len(msg["content"]) for msg in row["messages"] if msg["role"]=="assistant"))
                if key=="replay":caps.append(row["capability"])
                if key=="binding":
                    k.require(row["split"]=="train","S used a nontraining binder row")
                    binding_groups[i]=row["group"]
                    if row["question"] in banned_questions:banned_groups.add(row["group"])
        sizes[key]=len(mask_sizes[key])
    k.require(sizes==training["source_rows"] and set(training["source_order"])==set(sources),"S source membership differs")
    excluded=[i for i,g in binding_groups.items() if g in banned_groups]
    binding_groups={i:g for i,g in binding_groups.items() if g not in banned_groups}
    denom={**sizes,"binding":len(binding_groups)}
    k.require(denom==training["eligible_rows"] and len(excluded)==reg["binding_excluded_rows"] and
              hashlib.sha256(b"".join(struct.pack("<I",i) for i in excluded)).hexdigest()==reg["binding_excluded_indices_sha256"] and
              len(set(binding_groups.values()))==reg["binding_eligible_groups"] and set(Counter(binding_groups.values()).values())=={6},
              "S binding exclusion or real epoch denominator differs")
    run=h.read(a.parent_run);side=h.read(Path(str(a.parent)+".meta.json"));result=h.read(root/"result.json")
    n=run["steps_done"]
    k.require(a.parent_run==root/"train/run.json" and n in GATES and side["steps_done"]==n and run==side and side["checkpoint_sha256"]==a.parent_sha and
              side["deployment"] is False and h.timestamp(side["selected_at"]) and (h.timestamp(side.get("finished_at")) or h.timestamp(side.get("stopped_at"))) and
              all(result.get(key)==run.get(key) for key in ("status","deployment","steps_done","checkpoint_sha256","gate_failures","finished_at","stopped_at")),
              "S selected weight or terminal run/sidecar differs")
    records={}
    for step in GATES:
        if step>n:break
        p=root/"train"/("candidate.json" if step==1024 else f"candidate.step{step}.json")
        snap=h.read(Path(str(p)+".meta.json"))
        k.require(snap["steps_done"]==step and all(snap.get(key)==v for key,v in training.items()) and h.timestamp(snap["selected_at"]),"S saved snapshot does not belong to this run")
        if step==n:k.require(snap==run,"S selected file is detached from original terminal checkpoint")
        records[step]=(p,snap)
    check_draw_trace(root/"train/ordered-draws.bin",{key:v[1] for key,v in records.items()},training["source_order"],sizes,denom,policy["quotas"],caps,policy["replay_caps"],binding_groups,mask_sizes)
    reports=certify_scores(a,h,lock,root,reg,records,policy)
    k.require(reports[n]["hard_failures"]==run["gate_failures"],"S stop reason disagrees with raw score")
    check_gate_sequence(list(records),reports,n)
    k.require(run["status"] in policy["success_statuses"] and h.timestamp(run.get("finished_at")),"S has no legitimate successful terminal")
    return {"kind":"S","path":str(a.parent),"checkpoint_sha256":a.parent_sha,"step":n,"sidecar_sha256":h.digest(Path(str(a.parent)+".meta.json")),
            "run_path":str(a.parent_run),"run_sha256":h.digest(a.parent_run),"terminal_step":n,"status":run["status"],"terminal_at":run["finished_at"],
            "gate_report_sha256":h.digest(root/f"evaluations/step-{n}/report.json"),"parent_input_lock":policy["registry_sha256"],
            "source_parent":r.I_MODEL,"ordered_draws_sha256":run["ordered_draws_sha256"],"hard_failures":[]}
