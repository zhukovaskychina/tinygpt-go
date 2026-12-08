"""Tabulate clean focal-pair and character-equality subsets of the fixed 100 scenes."""
import argparse
import json
from pathlib import Path

from eval_matched_binding_names import paired_flags, read_jsonl, write
from eval_binding_multihop import fraction


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("mappings","cooccurrences","raw","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    maps=read_jsonl(a.mappings)
    groups={r["scene"] for r in maps}
    same={r["scene"] for r in maps if r["same_character_equality_pattern"]}
    report=json.loads(a.cooccurrences.read_bytes())
    if any(row["all_four_same_prompt"] for row in report.values()):
        raise ValueError("complete familiar-name combination occurred in source")
    old=set().union(*(set(r["two_focal_names_same_prompt"]) for r in report.values()))
    subsets={"all":groups,"all_four_character_equality_preserved":same,
             "focal_two_never_together_in_A_structured_courses":groups-old,
             "both_controls":same-old}
    flags=paired_flags(read_jsonl(a.raw))
    write(a.out,{name:{"scenes":len(ids),"groups":{k:fraction([v[s] for s in sorted(ids)]) for k,v in flags.items()}}
                 for name,ids in subsets.items()})


if __name__=="__main__":
    main()
