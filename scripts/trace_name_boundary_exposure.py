"""Distinguish source occurrence, prior optimization and already exposed K names for the boundary audit."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random

from audit_k_twohop_printed_worlds import parse
from audit_name_end_boundary import BOUND
from prepare_matched_binding_names import TRAIN
from train_binding_course import Corpus,sample_update
from verify_role_expansion import DIAG,ROOT,read,records,require,sha


def run(audit,out):
    result=read(audit)
    partner=TRAIN[1]
    term,=[n for n,files in result["historical_open_term_exposure_by_word"].items() if partner.relative_to(ROOT).as_posix() in files]
    hits={i for i,r in enumerate(records(partner)) if any(term in msg["content"] for msg in r["messages"])}
    corpora=[Corpus(p,None,None,lambda *_:([0,1],[False,True]),2,replay=i==4) for i,p in enumerate(TRAIN)]
    draws=Counter();totals=[0]*4;rng=random.Random(42)
    for _ in range(10000):
        batch,used=sample_update(rng,corpora[:4],[30,35,15,20],corpora[4],120)
        totals=[a+b for a,b in zip(totals,used)]
        draws.update(i for c,i in batch if c is corpora[1] and i in hits)
    require(totals==read(ROOT/"out/open-rewire-source-audit-20261202-v1/names.json")["A_completed_row_totals"],
            "A actual counts do not reproduce")
    tr={n for r in records(BOUND/"train.jsonl") for n in r["pair"]}
    k={}
    for v in ("v1","v2"):
        d=DIAG/("twohop-paired-structure-k-"+v)
        op={n for r in records(d/"open.jsonl") for n in parse(r["question"]).nodes if len(n)>1}
        train={n for r in records(d/"train.jsonl") for n in parse(r["question"]).nodes}
        k[v]={"K_train_sha256":sha(d/"train.jsonl"),"K_open_sha256":sha(d/"open.jsonl"),
              "unique_to_opened_multichar":len(op-train),"exact_boundary_training_names_in_K_open":len(tr&op),
              "overlap_previously_in_K_train":len(tr&op&train),"overlap_new_to_K_training":len((op-train)&tr)}
    value={"candidate":term,"A_partner_eligible_indices":sorted(hits),"A_partner_draw_count":sum(draws.values()),
           "A_partner_indices_drawn":dict(sorted(draws.items())),"A_registered_source_totals":totals,
           "A_source_sha256":{str(p.relative_to(ROOT)):sha(p) for p in TRAIN},"K_panels":k,
           "audit_sha256":sha(audit),"source_sha256":sha(Path(__file__))}
    with out.open("x",encoding="utf8",newline="\n") as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write("\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--audit",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.audit,a.out)
