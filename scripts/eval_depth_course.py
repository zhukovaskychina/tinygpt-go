"""Stream strict, paired depth-course scores without materializing millions of dialogs."""
import argparse
import gzip
import json
import sys
from collections import Counter,defaultdict
from pathlib import Path

from depth_course_format import ARMS,WORLDS,read_plans,rows
from eval_binding_multihop import measure_chunk,sha
from prepare_open_rewire import CELLS


def fraction(counter):
    n=counter["n"]
    return {"correct":counter["ok"],"n":n,"rate":counter["ok"]/n if n else None}


def addflag(counter,passed):
    counter["n"]+=1
    counter["ok"]+=bool(passed)


class Scores:
    def __init__(self):
        self.metrics=defaultdict(Counter);self.group=defaultdict(Counter)
        self.by_pair=defaultdict(Counter);self.seen=Counter();self.joint=defaultdict(Counter)

    def update(self,plan,cohort,done):
        indexed={(r["arm"],r["world"],r["cell"]):r["correct"] for r in done}
        if len(done)!=48 or len(indexed)!=48:raise ValueError("incomplete 48-row scene")
        self.seen[cohort]+=1
        for r in done:
            buckets=["all","arm/"+r["arm"],"world/"+r["world"],"answer/"+r["answer"],
                     "profile/"+plan["profile"],"mixed/"+str(plan["mixed"]),"tagged/"+str(plan["tag"])]
            if r["world"] in ("base","cut") and r["cell"] in CELLS[:4]:
                buckets.append("degree_matched_changed_core")
            for bucket in buckets:
                c=self.metrics[cohort+"/"+bucket];c["n"]+=1;c["ok"]+=r["correct"];c["format"]+=r["format_ok"]
                c["stop/"+r["finish_reason"]]+=1;c["ce"]+=r["three_class_ce"]
                c["forced"]+=r["three_class_pred"]==r["answer"]
        def ok(arms,worlds,cells):
            return all(indexed[a,w,c] for a in arms for w in worlds for c in cells)
        # These fixed triads contain exactly one yes, one no and one unknown in both worlds.
        flags={"all48":all(indexed.values()),"base_six":ok(["base"],["base"],CELLS),
               "triad_base":ok(["base"],["base"],[CELLS[0],CELLS[1],CELLS[2]]),
               "triad_cut":ok(["base"],["cut"],[CELLS[2],CELLS[3],CELLS[0]]),
               "all_six_both_name_views":ok(ARMS,["base"],CELLS),
               "loss_and_gain_same_query_both_names":ok(ARMS,["base","cut"],CELLS[:4]),
               "stable_same_query_both_names":ok(ARMS,["base","cut","sham"],CELLS[4:]),
               "equivalent_wording_both_names":ok(ARMS,["base","rewrite"],CELLS),
               "sham_preserves_labels_both_names":ok(ARMS,["base","sham"],CELLS)}
        for key,value in flags.items():
            for dimension in ("all",plan["profile"],"mixed/"+str(plan["mixed"])):
                addflag(self.group[cohort+"/"+dimension+"/"+key],value)
        if plan["profile"]=="nested":
            for arm,ns in zip(ARMS,plan["names"][cohort],strict=True):
                x,y=sorted((ns[j] for j in plan["focus"]),key=len)
                addflag(self.by_pair["/".join((cohort,x,y))],ok([arm],WORLDS,CELLS))
        return flags

    def summary(self):
        measures={}
        for b,c in self.metrics.items():
            n=c["n"]
            measures[b]={"strict":fraction(c),"strict_format":c["format"]/n,
                "finish_reason":{k[5:]:v for k,v in c.items() if k.startswith("stop/")},
                "conditional_answer_ce":c["ce"]/n,"three_class_argmax":c["forced"]/n}
        return {"independent_scenes_by_cohort":self.seen,"by_condition":measures,
                "whole_scene":{k:fraction(v) for k,v in self.group.items()},
                "paired_cohorts":{k:fraction(v) for k,v in self.joint.items()},
                "nested_lexical_pair_all24":{k:fraction(v) for k,v in self.by_pair.items()}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("pack","model","persona","tools","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--depth",type=int,choices=range(3,10),required=True)
    p.add_argument("--split",choices=("fit","open"),required=True)
    p.add_argument("--cohorts",nargs="+",choices=("familiar","public_novel","familiar_nested_control","synthetic_nested"))
    p.add_argument("--limit-scenes",type=int,default=0,help="per cohort, opened diagnostic subset only")
    p.add_argument("--device",default="cuda");p.add_argument("--batch-size",type=int,default=16)
    p.add_argument("--tokens",type=int,default=32);p.add_argument("--cpu-threads",type=int,default=0)
    a=p.parse_args()
    if a.limit_scenes<0 or min(a.batch_size,a.tokens)<1 or a.split=="fit" and a.cohorts:
        p.error("invalid size or cohort selection")
    sys.path.insert(0,str(a.tools))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    if a.cpu_threads:torch.set_num_threads(a.cpu_threads)
    mf=a.pack/"manifest.json"; manifest=json.loads(mf.read_bytes())
    info=manifest["depths"][str(a.depth)][a.split];source=a.pack/info["file"]
    if sha(source)!=info["sha256"]:raise ValueError("frozen control changed")
    cfg,vocab,flat=tg.read_checkpoint(a.model);model=tg.GPT(cfg).to(a.device).eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**json.loads(a.persona.read_bytes()))
    a.out.mkdir(parents=True,exist_ok=False)
    write=lambda name,obj:(a.out/name).write_bytes((json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())
    write("inputs.json",{"source":info,"depth":a.depth,"opened":True,"split":a.split,"cohorts":a.cohorts,"limit":a.limit_scenes,
          "greedy_tokens":a.tokens,"device":a.device,"torch":str(torch.__version__),"batch_size":a.batch_size,
          "sha256":{p.name:sha(p) for p in (mf,source,a.model,a.persona,Path(__file__),Path(__file__).with_name("depth_course_format.py"),
                    Path(__file__).with_name("prepare_open_rewire.py"),Path(__file__).with_name("eval_binding_multihop.py"),
                    Path(tg.__file__),Path(tt.__file__))}})
    scores=Scores()
    raw=a.out/"raw.jsonl.gz"
    with gzip.open(raw,"xt",encoding="utf8",compresslevel=4) as out,torch.inference_mode():
        for plan in read_plans(source):
            results={}
            for cohort in plan["names"]:
                if (a.cohorts and cohort not in a.cohorts) or (a.limit_scenes and scores.seen[cohort]>=a.limit_scenes):continue
                batch=list(rows(plan,cohort));done=[]
                for i in range(0,48,a.batch_size):
                    chunk=batch[i:i+a.batch_size]
                    prompts=[[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：") for r in chunk]
                    if any(len(ids)+max(a.tokens,12)>cfg["context"] for ids in prompts):raise ValueError("context exceeded")
                    for r in chunk:r.update(slot="label",view=r["arm"],style=r["profile"])
                    measured=measure_chunk(torch,tg,model,enc,prompts,chunk,a.tokens,a.device)
                    for r,o in zip(chunk,measured,strict=True):
                        o.update({k:r[k] for k in ("scene","arm","world","cell","cohort")})
                        out.write(json.dumps(o,ensure_ascii=False,allow_nan=False)+"\n")
                    done.extend(measured)
                results[cohort]=scores.update(plan,cohort,done)
                if scores.seen[cohort]%100==0:print(cohort,scores.seen[cohort],flush=True)
            if len(results)==2:
                first,second=results
                for name in results[first]:
                    addflag(scores.joint[first+"+"+second+"/"+name],results[first][name] and results[second][name])
    result=scores.summary()
    if not scores.seen:raise ValueError("no cases scored")
    result["raw_sha256"]=sha(raw)
    if {"familiar","public_novel"}<=set(scores.seen):
        get=lambda c:result["by_condition"][c+"/all"]["strict"]["rate"]
        gap=abs(get("familiar")-get("public_novel"))
        full=min(scores.seen[c] for c in ("familiar","public_novel"))>=info["existing_names_scenes_per_cohort"]
        result["handoff_open_row_gate"]={"absolute_gap":gap,"full_sample":full,"familiar_at_least_80pct":get("familiar")>=.80,
            "gap_within_5pt":gap<=.05,"row_gate_pass":full and get("familiar")>=.80 and gap<=.05}
        core={c:result["by_condition"][c+"/degree_matched_changed_core"]["strict"]["rate"] for c in ("familiar","public_novel")}
        result["degree_matched_changed_core_reference"]={**core,"best_degree_lookup_rate":.5,
             "absolute_gap":abs(core["familiar"]-core["public_novel"])}
    write("summary.json",result)


if __name__=="__main__":main()
