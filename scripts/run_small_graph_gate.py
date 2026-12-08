"""Run the S replay against small three-world graphs, optionally continuing on the original K graph stream."""
import argparse
from collections import Counter
from contextlib import redirect_stdout,redirect_stderr
import json
from pathlib import Path
import struct
import sys

import run_anchored_graph_gate as base
import run_k_paired_gate as k
import small_graph_course as course
import train_anchored_graph as old

HERE=Path(__file__).resolve().parent


def config():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument("--triad",type=Path,default=Path("/root/autodl-tmp/small-query-triad-course-20261202-v1"))
    p.add_argument("--triad-study-lock-sha",required=True)
    p.add_argument("--graph-plan",choices=course.PLANS,default=course.PLANS[0])
    small,rest=p.parse_known_args();sys.argv[1:]=rest
    a=base.config();a.triad=small.triad.resolve();a.graph_plan=small.graph_plan;a.triad_lock=small.triad_study_lock_sha
    return a


def register(a,h):
    h.require_hash(HERE/"triad-study-lock.json",a.triad_lock);contract=k.load(HERE/"triad-study-lock.json")
    k.check_files(HERE,contract["engine_files"]);k.check_files(a.triad,contract["course_files"])
    gl,reg,kl,eligible,_=base.register(a,h)
    sets=course.load_triads(a.triad)
    k.check(all(len(v)==120 for v in sets.values()),"unexpected training populations")
    frozen=k.load(HERE/"sampler-small-144.json")
    reg["sources"]["triad"]=str(a.triad/"train.jsonl");reg["source_sha256"]["triad"]=k.digest(a.triad/"train.jsonl")
    k.check(frozen["source_sha256"]==reg["source_sha256"] and frozen["source_order"]==list(course.SOURCE_ORDER) and
            frozen["small_index_sha256"]==k.digest(a.triad/"train-index.json") and frozen["small_manifest_sha256"]==k.digest(a.triad/"manifest.json"),
            "small training sources or independent registration differ")
    proofs=frozen["plans"][a.graph_plan]["gates"]
    k.check(proofs["1024"]["old"]==reg["parent"]["ordered_draws_sha256"] and all(str(n) in proofs for n in a.gates),
            "small plan loses original S prefix or misses a hard gate")
    reg.update(schema="anchored-S-plus-small-graph-144-v1",graph_plan=a.graph_plan,triad_study_lock=a.triad_lock,source_order=list(course.SOURCE_ORDER),
               source_quotas={"S_every_step":{**old.s.QUOTAS,**old.s.OLD},"one_active_graph_source":24},
               scheduler="Direct plus alternating turn/rewire, independent shuffle bags, optional original K starting at step 1001.",
               small_groups_per_stage={n:len(v) for n,v in sets.items()})
    reg["settings"]["graph_plan"]=a.graph_plan
    return gl,reg,kl,eligible,proofs


def exposure(a,reg,side,step,kl):
    expected=k.load(HERE/"sampler-small-144.json")["plans"][a.graph_plan]["gates"][str(step)]
    k.check(side["init_sha256"]==a.parent_sha and side["source_rows_sha256"]==reg["source_sha256"] and side["input_lock_sha256"]==k.digest(a.out/"inputs.json")
            and side["steps_done"]==step and side["batch"]==144 and side["settings"]["graph_plan"]==a.graph_plan,"wrong optimizer lineage")
    layouts={"graph":old.k.load_graph(a.graph),"triad":course.load_triads(a.triad)}
    mapping={src:{item["scene"]:item for values in levels.values() for item in values} for src,levels in layouts.items()}
    gold={}
    for name in layouts:
        with Path(reg["sources"][name]).open("rb") as f:gold[name]=[json.loads(line)["answer"] for line in f]
    with Path(reg["sources"]["replay"]).open("rb") as f:capability=[json.loads(line)["capability"] for line in f]
    counts,labels,caps,visits,stages,teachers=Counter(),Counter(),Counter(),Counter(),Counter(),Counter();h=course.DrawHashes()
    source_order=list(course.SOURCE_ORDER)
    with (a.out/"train/ordered-draws.bin").open("rb") as bf,(a.out/"train/teachers.bin").open("rb") as tf,(a.out/"train/scene-draws.jsonl").open("rb") as sf:
        for n in range(1,step+1):
            packed=bf.read(720);mask=tf.read(144);record=json.loads(sf.readline())
            src=course.source_at(n,a.graph_plan);scene=record["scenes"]
            k.check(record["step"]==n and record["source"]==src and len(scene)==2 and len(packed)==720,"wrong scheduled graph origin")
            found=[mapping[src][group] for group in scene]
            kinds=[g["stage"] if src=="triad" else g["kind"] for g in found]
            k.check(kinds==(["direct","turn" if n%2 else "rewire"] if src=="triad" else list(old.k.KINDS)),"wrong active stages")
            stages.update(kinds);visits.update(scene)
            decoded=[]
            for source_id,i in struct.iter_unpack("<BI",packed):
                k.check(source_id<len(source_order),"unknown source ID");name=source_order[source_id]
                k.check(i<side["source_rows"][name],"optimizer row out of bounds")
                if name=="replay":
                    c=capability[i];caps[c]+=1;t=c if c in ("chat","tools") else None
                elif name in layouts:t=None;labels[gold[name][i]]+=1
                elif name=="supplement":t="tools"
                else:t="parent"
                teachers[t or "none"]+=1;decoded.append((name,i,t))
            q=Counter(name for name,_,_ in decoded)
            k.check(q=={**old.s.QUOTAS,**old.s.OLD,src:24},"optimizer quotas differ")
            counts.update(q);original,teacher=h.consume(decoded)
            k.check(original==packed and teacher==mask,"wrong teacher IDs")
            k.check(decoded[120:]==[(src,i,None) for g in found for rep in old.k.REPS for i in g["representations"][rep]],"partial scene")
    digests=h.values()
    k.check(all(digests[n]==expected[n] for n in digests) and side["draw_hashes"]==digests,"optimizer projections changed")
    k.check(counts==expected["source_rows_consumed"] and counts==side["source_rows_consumed"] and teachers==expected["teacher_row_counts"],
            "source/teacher rows changed")
    k.check(visits==side["scene_visits"] and labels==side["first_token_counts"] and labels==dict.fromkeys(old.k.LABELS,8*step),"graph labels/visits changed")
    k.check(caps==side["old_cap_consumed"]=={c:v*step for c,v in old.CAP_QUOTAS.items()},"wrong replay allocation")
    k.check(expected["teacher_total_tokens"]==side["teacher_total_tokens"] and all(0<=side["teacher_correct_tokens"][t]<=v for t,v in expected["teacher_total_tokens"].items()),
            "wrong teacher mask/denominator")
    return {"source_rows_consumed":dict(counts),"visits_by_stage":dict(stages),"distinct_scenes":len(visits),"draw_hashes":digests,
            "first_token_counts":dict(labels),"teacher_rows":dict(teachers),"teacher_total_tokens":side["teacher_total_tokens"],
            "teacher_correct_tokens":side["teacher_correct_tokens"],"epochs":side["effective_source_epochs"],"old_cap_consumed":dict(caps)}


def score(a,h,gl,reg,kl,n,ck,side):
    from small_graph_k_evaluation import evaluate
    failures=evaluate(a,h,gl,reg,kl,n,ck,side)
    current=a.out/f"evaluations/step-{n}";weight=side["checkpoint_sha256"];extra={}
    for split in ("fit","open"):
        folder=h.job(a,"small-"+split,[a.triad/"eval_small_query_triad.py","--model",ck,"--tools",a.a/"tools","--persona",a.persona,
                     "--pack",a.triad,"--split",split,"--tokens",32,"--batch-size",a.eval_batch,"--device",a.device],current,h.RAW)
        inputs=k.load(folder/"inputs.json");summary=k.load(folder/"summary.json")
        h.require_hash(folder/"raw.jsonl",summary["raw_sha256"])
        k.check(inputs["model"]==weight and inputs["cases"]==k.digest(a.triad/(split+".jsonl")) and inputs["full_panel"] and summary["full_panel"],
                "unrelated or diagnostic small graph output")
        with (a.triad/(split+".jsonl")).open("rb") as f:source={r["id"]:r for r in map(json.loads,f)}
        seen=set();per={};layouts={}
        with (folder/"raw.jsonl").open("rb") as f:
            for row in map(json.loads,f):
                rid=row["id"];p=source[rid];k.check(rid not in seen,"duplicate small result");seen.add(rid)
                k.check(all(row[q]==p[q] for q in ("scene","stage","representation","world","cell","question","answer")),"changed small case")
                correct=row["output_ids"]==row["gold_ids"][:-2] and row["finish_reason"] in ("eos","newline")
                k.check(row["correct"]==correct,"small strict result differs")
                per.setdefault((p["stage"],p["scene"]),[]).append(correct)
                layouts.setdefault(p["layout"],{}).setdefault(p["scene"],[]).append(row)
        k.check(len(source)==len(seen)==1440 and len(per)==120 and all(len(v)==12 for v in per.values()),"small panel incomplete")
        for stage in course.STAGES:
            totals=[all(v) for (kind,_),v in per.items() if kind==stage]
            g=summary["strict_groups"]["stage/"+stage+"/all12"]
            k.check(len(totals)==g["n"]==40 and sum(totals)==g["correct"],"small whole-scene wrong")
        by_layout={}
        for name,scenes in layouts.items():
            n={"direct-three":40,"turn-three":20,"turn-six":20,"tail-six":40}[name]
            k.check(len(scenes)==n and all(len(cells)==12 for cells in scenes.values()),"small layout membership changed")
            data=[r for cells in scenes.values() for r in cells]
            by_layout[name]={"all12":{"correct":sum(all(r["correct"] for r in cells) for cells in scenes.values()),"n":n},
                             "rows":{"correct":sum(r["correct"] for r in data),"n":len(data)},
                             "mean_conditional_CE":sum(r["three_class_ce"] for r in data)/len(data),
                             "mean_first_native_CE":sum(r["answer_token_ce"][0] for r in data)/len(data)}
        extra[split]={"strict_groups":summary["strict_groups"],"rows":summary["rows"],"layout":by_layout,"raw_sha256":summary["raw_sha256"]}
    h.save(current/"small-graph-report.json",{"step":n,"checkpoint_sha256":weight,"K_report_sha256":k.digest(current/"report.json"),
                                              "original_hard_failures":failures,"small":extra,"deployment":False})
    return failures


def main():
    a=config();sys.path.insert(0,str(a.h));import run_h_scene_gate as h
    gl,reg,kl,eligible,proof=register(a,h)
    if a.action=="preflight":
        print(json.dumps(reg,ensure_ascii=False),flush=True);return
    a.out.mkdir(parents=True,exist_ok=False)
    with h.exclusive(a.out):
        h.save(a.out/"inputs.json",reg)
        with (a.out/"training.log").open("x",encoding="utf8",buffering=1) as log,redirect_stdout(log),redirect_stderr(log):
            zero=score(a,h,gl,reg,kl,0,a.parent,{"checkpoint_sha256":a.parent_sha})
            if zero:
                stopped=h.now();h.save(a.out/"result.json",{"deployment":False,"steps_done":0,"status":"parent-gate-stopped","gate_failures":zero,
                                                            "stopped_at":stopped,"checkpoint_sha256":a.parent_sha})
                print(f"stopped_at={stopped} step=0 failures={zero}",flush=True);return
            from train_small_graph import fit
            result=fit(a,reg,eligible,lambda n,p,s:score(a,h,gl,reg,kl,n,p,s),h,proof)
        h.save(a.out/"result.json",{n:result.get(n) for n in ("deployment","status","steps_done","checkpoint_sha256","gate_failures","finished_at","stopped_at")})


if __name__=="__main__":main()
