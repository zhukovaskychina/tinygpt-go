"""Classify real terminal text against the printed target, including truncation and over-copying."""
import argparse
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import re

from audit_name_end_boundary import MIX,interpret
from score_clean_name_end_families import WEIGHTS
from verify_role_expansion import ROOT,records,read,require,sha


def classify(r,other):
    g=r["answer"];m=re.fullmatch(r"答案：([^。\s：]+)。",r["raw"])
    stopped=r["finish_reason"] in ("eos","newline");valid=m is not None and r["format_ok"] and stopped
    n=m[1] if valid else None
    require(r["correct"]==(r["output_ids"]==r["gold_ids"][:-2] and stopped)==(n==g),"strict answer disagrees")
    if n is None:return "format_or_stop",None
    if n==g:return "exact",n
    if n==other:return "whole_other_entity",n
    if len(n)<len(g) and g.startswith(n):
        return ("correct_prefix_missing_one" if len(n)==len(g)-1 else "correct_prefix_missing_multiple"),n
    if len(n)>len(g) and n.startswith(g):return "complete_gold_plus_extra",n
    if len(n)==len(g) and n[:-1]==g[:-1]:return "same_length_wrong_last",n
    return "other_spelling",n


def run(out):
    base=ROOT/"out/twohop-paired-structure-k-v1/prior-model-results"
    out.mkdir(parents=True,exist_ok=False)
    report={};sha_list={}
    with gzip.GzipFile(filename=out/"paired-classifications.jsonl.gz",mode="xb",mtime=0) as annotated:
        for s in ("train","dev-known","dev-novel"):
            source=MIX/(s+".jsonl");cases={r["id"]:r for r in records(source)};decisions=defaultdict(dict)
            for model in ("G6k","I2k"):
                p=base/(model+"-mixed");f=p/(s+".raw.jsonl");i=read(p/"inputs.json");sm=read(p/(s+".summary.json"))
                require(i["limit_pairs"]==0 and i["tokens"]==32 and i["model_sha256"]==WEIGHTS[model] and
                        i["source_files"][s]==sha(source) and sha(f)==sm["raw_sha256"],"wrong source or native output")
                sha_list[model+"/"+s]=sha(f)
                tallies=defaultdict(Counter);used=set()
                for r in records(f):
                    rid=r["id"];case=cases[rid];g=case["answer"];l,rr,_,slot,ans=interpret(r["question"])
                    require(rid not in used and r["question"]==case["question"] and g==r["answer"]==ans and slot==r["slot"],"wrong native row")
                    used.add(rid);other=rr if g==l else l
                    cat,n=classify(r,other)
                    task="copy" if slot.startswith("copy") else "role" if slot in ("larger","smaller") else "position"
                    length=len(g);relative="shorter" if length<len(other) else "longer";shape=case["profile"].split("/")[0]
                    keys=("all",task,f"{task}/length-{length}",f"{task}/{shape}/length-{length}",
                          f"{task}/{case['profile']}/length-{length}",f"{task}/{relative}/length-{length}",f"{task}/{slot}/length-{length}")
                    ces=r["answer_token_ce"]
                    start=r["answer_token_start"]
                    require(len(ces)==length and ces==r["gold_token_ce"][start:start+length],"name is not character aligned")
                    for key in set(keys):
                        z=tallies[key];z["rows"]+=1;z[cat]+=1
                        z["proper_prefix_ended"]+=bool(n and len(n)<length and g.startswith(n))
                        z["output_length_below_target"]+=n is not None and len(n)<length
                        z["output_length_above_target"]+=n is not None and len(n)>length
                        z["first_character_correct"]+=bool(n and n[0]==g[0])
                        z["strict_format_and_stop"]+=n is not None
                        z["continued_by_repeating_last"]+=bool(n and cat=="complete_gold_plus_extra" and n[length:]==g[-1])
                        z["continued_by_partner_character"]+=bool(n and cat=="complete_gold_plus_extra" and n[length] in other)
                        z["sum_last_ce"]+=ces[-1];z["sum_period_ce"]+=r["gold_token_ce"][start+length]
                    record=decisions[rid]
                    record.update(id=rid,split=s,task=task,slot=slot,target_length=length,pair_width=shape)
                    record[model]={"error":cat,"response":n,"finish":r["finish_reason"]}
                require(used==cases.keys(),"missing native outputs")
                for z in tallies.values():
                    z["mean_last_name_character_CE"]=z.pop("sum_last_ce")/z["rows"]
                    z["mean_immediate_period_CE"]=z.pop("sum_period_ce")/z["rows"]
                report[model+"/"+s]=tallies
            for row in decisions.values():annotated.write((json.dumps(row,ensure_ascii=False)+"\n").encode())
    result={"source_sha256":sha(Path(__file__)),"weights":{k:WEIGHTS[k] for k in ("G6k","I2k")},"native_raw_sha256":sha_list,
            "classification_sha256":sha(out/"paired-classifications.jsonl.gz"),"strata":report}
    (out/"summary.json").write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+"\n").encode())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);run(p.parse_args().out)
