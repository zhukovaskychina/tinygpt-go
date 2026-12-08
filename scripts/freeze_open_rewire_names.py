"""Freeze names from opened diagnostics and actually sampled training roles, independent of any new graph course."""
import argparse
import hashlib
import json
from pathlib import Path

from audit_held_name_exposure import NameMatcher
from prepare_matched_binding_names import sampled_binding, training_exposure, digest, iterrows, DATA, PUBLIC, TRAIN
from prepare_binding_multihop import parse_row


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    public=set()
    for r in iterrows(PUBLIC):
        edges,q,_,_=parse_row(r)
        public.update(q);public.update(n for e in edges for n in e)
    public={n for n in public if 2<=len(n)<=4 and not set(n)&set("比大小吗？。")}
    seen,stats=training_exposure(public)
    matcher=NameMatcher(sorted(public))
    for f in (DATA/"multihop-six-replay/v2-public-info-proof/replay.jsonl",DATA/"multihop-six-replay/tool-supplement-v1/supplement.jsonl"):
        found=set()
        for r in iterrows(f):
            for msg in r["messages"]:found.update(matcher.hits(msg["content"]))
        stats[str(f.relative_to(DATA.parent))]={"sha256":digest(f),"candidate_name_literal_hits":len(found)}
        seen.update(found)
    persona=DATA/"persona/rabbit.json"
    txt="角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n".format(**json.loads(persona.read_bytes()))
    seen.update(matcher.hits(txt))
    counts,_,_,_,totals=sampled_binding()
    if totals!=[216046,252514,108242,143198]:raise ValueError("A training trace differs")
    fam={n:c for n,c in counts.items() if c>=3 and 2<=len(n)<=4 and not set(n)&set("比大小吗？。")}
    nov=public-seen
    if set(fam)&nov:raise ValueError("cohorts overlap")
    a.out.mkdir(parents=True,exist_ok=False)
    registry={"status":"opened diagnostic names before D","sources":stats,"opened_name_source":digest(PUBLIC),
              "familiar_source":digest(TRAIN[0]),"persona_sha256":digest(persona),"A_completed_row_totals":totals,
              "familiar":dict(sorted(fam.items())),"public_novel":sorted(nov)}
    (a.out/"names.json").write_bytes((json.dumps(registry,ensure_ascii=False,sort_keys=True)+"\n").encode())
    print("names",len(fam),len(nov),digest(a.out/"names.json"),flush=True)


if __name__=="__main__": main()
