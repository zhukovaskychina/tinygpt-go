"""Freeze opened names for the 3→9 curriculum against actual local training inputs."""
import argparse
import json
import random
from collections import Counter
from pathlib import Path

from audit_held_name_exposure import NameMatcher
from audit_multihop_answer import parse_question
from prepare_matched_binding_names import ALL_SOURCES, CHAR, DATA, PUBLIC, ROOT, digest, iterrows, public_names

SOURCE=ROOT/"out/open-rewire-source-audit-20261202-v1/names.json"
BRIDGE=DATA/"reasoning-diagnostics/entity-bridge-course-v2"
CLEAN=DATA/"reasoning-multihop-2hop-big/v2-clean"
PARTNER=DATA/"reasoning-diagnostics/name-partner-binding-v1/holdout.jsonl"
REPLAY=DATA/"multihop-six-replay"
CUR=DATA/"reasoning-diagnostics/entity-binding-curriculum-v1"
FORBIDDEN=set("比大小吗？。；、，：\n")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.out.exists(): raise FileExistsError(a.out)
    source=json.loads(SOURCE.read_bytes())
    public=public_names()
    for r in iterrows(CLEAN/"eval-holdout.jsonl"):
        facts,x,y=parse_question(r["question"])
        public.update(n for e in facts for n in e)
        public.update((x,y))
    from audit_partner_binding import decode
    for r in iterrows(PARTNER):
        edges,anchor,_=decode(r["question"])
        public.update(n for e in edges for n in e)
        public.add(anchor)
    public={n for n in public if 2<=len(n)<=4 and not set(n)&FORBIDDEN}
    matcher=NameMatcher(sorted(public))
    seen=set(matcher.hits("请根据已知信息回答。根据这些比较，请回答。答案：是。否。无法确定。"))
    sources={}
    paths=list(dict.fromkeys([*ALL_SOURCES,CLEAN/"train.jsonl",*sorted(CUR.glob("train-*.jsonl")),
               *sorted(BRIDGE.glob("train-*.jsonl")),REPLAY/"v2-public-info-proof/replay.jsonl",
               REPLAY/"tool-supplement-v1/supplement.jsonl"]))
    for path in paths:
        local=set()
        h=__import__("hashlib").sha256(); total=0
        with path.open("rb") as f:
            for raw in f:
                h.update(raw); total+=1
                for msg in json.loads(raw)["messages"]: local.update(matcher.hits(msg["content"]))
        seen.update(local)
        sources[path.relative_to(ROOT).as_posix()]={"sha256":h.hexdigest(),"rows":total,"candidate_names_hit":len(local)}
        print(path.name,total,len(local),flush=True)
    persona=DATA/"persona/rabbit.json"
    seen.update(matcher.hits("角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。".format(**json.loads(persona.read_bytes()))))
    novel=sorted(public-seen)
    protected=NameMatcher(novel)
    fam={n:c for n,c in source["familiar"].items() if not set(n)&FORBIDDEN and not any(protected.hits(n))}
    rng=random.Random(2026120331)
    pairs=[(n[:i],n) for n in sorted(fam) for i in range(2,len(n)) if n[:i] in fam]
    if len(pairs)<128: raise ValueError("insufficient observed nested familiar names")
    take=set(n for pair in rng.sample(pairs,256) for n in pair)
    take.update(rng.sample(sorted(set(fam)-take),1536-len(take)))
    nested=lambda ns:sum(n[:i] in ns for n in ns for i in range(2,len(n)))
    report={"schema":"open-depth-name-inventory-v1","opened":True,"sources":sources,
        "opened_name_files":{p.relative_to(ROOT).as_posix():digest(p) for p in (SOURCE,PUBLIC,CHAR/"dev.jsonl",CLEAN/"eval-holdout.jsonl",PARTNER,persona)},
        "A_replay_counts":source["A_completed_row_totals"],"familiar":{n:fam[n] for n in sorted(take)},
        "public_novel":novel,"candidate_public_names":len(public),"excluded_exposed_public_names":len(seen&public),
        "nested_candidates":{"familiar":nested(take),"public_novel":nested(set(novel))},"selector_sha256":digest(Path(__file__))}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_bytes((json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode())
    print(len(take),len(novel),report["nested_candidates"],digest(a.out),flush=True)


if __name__=="__main__":
    main()
