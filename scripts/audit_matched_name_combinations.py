"""Find which familiar names previously appeared together as complete entities."""
import argparse
import json
from pathlib import Path

from audit_binding_curriculum import parse_facts
from audit_matched_binding_names import parse, read
from audit_partner_binding import decode


def surface_names(i,question):
    if i==0:
        return [question[a:b] for a,b in parse(question)[1]]
    if i==1:
        facts,anchor,_=decode(question)
        return [n for edge in facts for n in edge]+[anchor]
    evidence=question.removeprefix("【推理】请根据已知信息回答。").split("。")[:-1]
    return [n for a,b,_ in parse_facts(evidence) for n in (a,b)]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    maps={r["scene"]:r["names_in_role_order"]["familiar"] for r in read(a.pack/"mappings.jsonl")}
    owner={n:g for g,ns in maps.items() for n in ns}
    root=Path(__file__).resolve().parents[1]
    base=Path("data/reasoning-diagnostics/entity-binding-curriculum-v1")
    paths=[base/"train-binding.jsonl",Path("data/reasoning-diagnostics/name-partner-binding-v1/train.jsonl"),
           base/"train-hops1.jsonl",base/"train-hops2.jsonl"]
    summary={}
    for i,path in enumerate(paths):
        focus,combos=set(),set()
        for row in read(root/path):
            hit=set(surface_names(i,row["question"]))&owner.keys()
            if len(hit)<2:
                continue
            for g in {owner[n] for n in hit}:
                if set(maps[g][:2])<=hit:
                    focus.add(g)
                if set(maps[g])<=hit:
                    combos.add(g)
        summary[path.as_posix()]={"two_focal_names_same_prompt":sorted(focus),"all_four_same_prompt":sorted(combos)}
    a.out.write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
