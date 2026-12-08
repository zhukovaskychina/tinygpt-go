"""Check earlier local-edge teaching and recompute paired results from native bridge source files."""
from collections import Counter,defaultdict
from itertools import groupby
from pathlib import Path
import json

from audit_entity_bridge import inspect_question
from prepare_small_query_triad import save
from verify_role_expansion import DIAG,ROOT,read,records,require,sha

OUT=ROOT/"out/native-directed-premise-history-20261202-v1"
OLD=ROOT/"out/reasoning-expansion/clean-goal-20261201/bridge-training-audit-20261202"
LABEL={"yes","no","unknown","probe_forward","probe_reverse"}
FAMILIES={"middle":("middle",),"both_direct":("direct_up","direct_down"),"middle_plus_local_partner":("middle","local_partner"),
          "both_terminal_names":("twohop_up","twohop_down"),"final_three":("yes","no","unknown"),
          "final_fixed_both":("probe_forward","probe_reverse"),
          "direct_middle_terminal":("direct_up","direct_down","middle","twohop_up","twohop_down"),
          "middle_with_final_both":("middle","probe_forward","probe_reverse")}


def source(p):
    stats=Counter();labels=Counter()
    for key,it in groupby(records(p),lambda r:(r["scene"],r["view"])):
        rs={r["facet"]:r for r in it}
        parsed={k:inspect_question(r["question"]) for k,r in rs.items()}
        require(all(rs[k]["answer"]==z.gold for k,z in parsed.items()),"bad original target")
        probe=parsed["probe_forward"];edges=set(probe.facts)
        endpoints=set(probe.anchors)
        pairs={tuple(v.anchors) for f,v in parsed.items() if f in LABEL}
        stats["printed_worlds"]+=1
        if "middle" in rs:
            stats["middle_is_name"]+=rs["middle"]["answer"]!="无法确定"
        for k in LABEL:
            labels[rs[k]["answer"]]+=1
        witnesses=[(u,m,v) for u,m in edges for m2,v in edges if m==m2 and {u,v}==endpoints]
        if len(witnesses)!=1:continue
        u,m,v=witnesses[0];stats["worlds_with_unique_two_edge_witness"]+=1
        asks=[(u,m),(m,u),(m,v),(v,m)]
        cover=sum(pair in pairs for pair in asks)
        stats[f"number_of_four_directed_premises_also_asked/{cover}"]+=1
        stats["same_name_as_mid_answer"]+=rs["middle"]["answer"]==m
    return dict(sha256=sha(p),counts=dict(stats),five_final_label_facet_counts=dict(labels))


def original_results(p):
    check=read(p.parent/"summary.json")
    require(check["raw_sha256"]==sha(p),"changed raw")
    table=defaultdict(dict)
    for r in records(p):
        require(r["correct"]==(r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in {"newline","eos"}),"strict/stop mismatch")
        if r["stage"]=="two":
            table[r["scene"],r["view"]][r["facet"]]=r["correct"]
    views={};joint={}
    for view in ("base","rename","rewrite","counter"):
        cases=[v for (g,s),v in table.items() if s==view];require(len(cases)==100,"missing source scenes")
        views[view]={k:sum(all(v[f] for f in fam) for v in cases) for k,fam in FAMILIES.items()}
    for k,fam in FAMILIES.items():
        joint[k]=sum(all(table[g,s][f] for s in ("base","rewrite","rename") for f in fam)
                     for g,v in table if v=="base")
    return dict(raw_sha256=sha(p),n=100,views=views,each_of_base_rewrite_rename=joint)


def run():
    OUT.mkdir(exist_ok=False)
    stages={s:source(DIAG/"entity-bridge-course-v2"/f"train-{s}.jsonl") for s in ("one","two","distractor","broken")}
    results={arm:{s:original_results(OLD/arm/f"step-6000/evaluations/step-6000/{s}/attempt-1/raw.jsonl") for s in ("fit","dev")}
              for arm in ("E","F")}
    s=OLD.parent/"truth-readout-S1024/original-two/raw.jsonl"
    results["S1024"]={"dev":original_results(s)}
    save(OUT/"audit.json",dict(sources=stages,results=results,script=sha(Path(__file__))))
    print(sha(OUT/"audit.json"),flush=True)


if __name__=="__main__":
    run()
