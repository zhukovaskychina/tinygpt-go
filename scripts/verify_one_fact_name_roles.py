"""Independently check the printed questions, per-entity interventions, name splits and strict scorer."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path

from eval_one_fact_name_roles import FACETS,SPLITS,audit_pair,report


def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def audit(pack,registry,frequencies):
    m=json.loads((pack/"manifest.json").read_bytes())
    if sha(registry)!=m["name_registry_sha256"] or sha(frequencies)!=m["name_frequency_sha256"]:raise ValueError("reference registry changed")
    prior=json.loads(registry.read_bytes());freq=json.loads(frequencies.read_bytes())
    public=set(prior["public_novel"]);seen_names={};lengths=defaultdict(Counter);profile_counts={};strict_tests=0;examples={}
    for split in SPLITS:
        path=pack/(split+".jsonl");expect=m["files"][path.name]
        if sha(path)!=expect["sha256"]:raise ValueError("course source SHA changed")
        groups=defaultdict(list)
        with path.open("rb") as f:
            for r in map(json.loads,f):groups[r["group"]].append(r)
        prof=Counter()
        if len(groups)!=expect["pairs"] or sum(map(len,groups.values()))!=expect["rows"]:raise ValueError("changed group counts")
        for group,rs in groups.items():
            cells=audit_pair(rs,m.get("user_prompt_tag","【抽取】"));r=rs[0];a,b=r["pair"];p=r["profile"];prof[p]+=1
            for n in (a,b):
                if n in seen_names:raise ValueError("reused name across independent pairs")
                seen_names[n]=(group,split);lengths[split][len(n)]+=1
                if (split=="dev-novel" and n not in public) or (split!="dev-novel" and prior["familiar"].get(n,0)<3):
                    raise ValueError("name does not belong to declared cohort")
            if p=="common" and (set(a)&set(b) or any(freq[c]["source_quartile"]<3 for c in a+b)):raise ValueError("bad common profile")
            if p=="rare" and (set(a)&set(b) or any(not any(freq[c]["source_quartile"]==1 for c in n) for n in (a,b))):raise ValueError("bad rare profile")
            if p.startswith("shared-"):
                if len(a)!=len(b) or sum(l!=r for l,r in zip(a,b))!=1:raise ValueError("near names must differ by one character")
                if (p=="shared-prefix" and a[:-1]!=b[:-1]) or (p=="shared-suffix" and a[1:]!=b[1:]):raise ValueError("near-name position differs")
            for o in ("ab","ba"):
                for slot in ("larger","smaller"):
                    one,other=[cells[o,c,slot] for c in ("大","小")]
                    if sum(x!=y for x,y in zip(one["question"],other["question"],strict=True))!=1 or one["answer"]==other["answer"]:
                        raise ValueError("single comparator no longer flips semantic answer")
                    swap=cells["ba" if o=="ab" else "ab","小",slot]
                    if one["answer"]!=swap["answer"]:raise ValueError("equivalent relation changed target")
            examples.setdefault(split,rs)
        profile_counts[split]=dict(prof)
    # Enforce the stronger literal separation for all complete names, including different-length spellings.
    for n in seen_names:
        for i in range(len(n)):
            for j in range(i+2,len(n)+1):
                sub=n[i:j]
                if sub!=n and sub in seen_names:raise ValueError("overlapping complete names between pairs")
    for rs in examples.values():
        for mode in ("oracle","physical-left","wrong-on-ab-larger-big"):
            fake=[]
            for r in rs:
                left=r["pair"][0 if r["view"]=="ab" else 1]
                name=left if mode=="physical-left" else r["answer"]
                if mode=="wrong-on-ab-larger-big" and (r["view"],r["slot"],r["comparator"])==("ab","larger","大"):
                    name=next(n for n in r["pair"] if n!=r["answer"])
                fake.append(dict(r,generated_name=name,correct=name==r["answer"],format_ok=True,finish_reason="eos",
                    selected_other=name!=r["answer"],answer_token_ce=[0]*len(r["answer"]),gold_newline_ce=0,gold_eos_after_newline_ce=0))
            s=report(fake)
            if mode=="oracle" and any(v["rate"]!=1 for v in s["whole_entity_pairs"].values()):raise ValueError("oracle failed score contract")
            if mode=="physical-left" and (s["whole_entity_pairs"]["role-all8"]["correct"] or s["rows"]["larger"]["strict_exact_plus_stop"]["correct"]!=2):
                raise ValueError("a physical-position shortcut passed semantic roles")
            if mode=="wrong-on-ab-larger-big":
                ws=s["whole_entity_pairs"]
                for key,expect in (("role-all8",0),("single-char-flip-both-orders/larger",0),
                                   ("single-char-flip-both-orders/smaller",1),("single-char-flip-both-queries/ab",0),
                                   ("single-char-flip-both-queries/ba",1),("copy-all8",1)):
                    if ws[key]["correct"]!=expect:raise ValueError("wrong grouping for "+key)
            strict_tests+=1
    seal=json.loads((pack/"reservation-recheck.json").read_bytes())
    if seal["matched_reserved_names"] or list(seal["sources"].values())!=[m["files"]["train.jsonl"]["sha256"]]:raise ValueError("reservation mismatch")
    extra={}
    if m.get("user_prompt_tag") == "":
        panel=Path(__file__).resolve().parents[1]/"data/reasoning-diagnostics/matched-binding-names-open-v1/mappings.jsonl"
        names={n for line in panel.read_bytes().splitlines() for n in json.loads(line)["names_in_role_order"]["public_novel"]}
        declared=json.loads((pack/"public-panel-exclusion.json").read_bytes());messages=Counter()
        if len(names)!=400 or declared["source_sha256"]!=sha(panel) or declared["training_sha256"]!=m["files"]["train.jsonl"]["sha256"]:
            raise ValueError("public-panel input mismatch")
        lengths_public={len(n) for n in names}
        for line in (pack/"train.jsonl").read_bytes().splitlines():
            for msg in json.loads(line)["messages"]:
                text=msg["content"];messages[msg["role"]]+=1
                if any(text[i:i+k] in names for k in lengths_public for i in range(len(text)-k+1)):
                    raise ValueError("independent substring scan found a public-control name")
        if dict(messages)!=declared["messages_by_role"] or declared["matching_messages"]!=0:
            raise ValueError("public-name aggregate mismatch")
        extra["public_panel"]={"names":len(names),"messages_checked":dict(messages),"matches":0}
        for rs in examples.values():
            altered=[{**r,"question":"【抽取】"+r["question"]} for r in rs]
            try:audit_pair(altered,user_prompt_tag="")
            except ValueError:pass
            else:raise ValueError("provided a tagged prompt to plain scorer")
    return {**extra,"verified":True,"manifest_sha256":sha(pack/"manifest.json"),"independent_checker_sha256":sha(Path(__file__)),
            "judge_sha256":sha(Path(__file__).with_name("eval_one_fact_name_roles.py")),"profiles":profile_counts,
            "name_lengths":{s:dict(c) for s,c in lengths.items()},"distinct_names":len(seen_names),
            "literal_subname_collisions":0,"synthetic_scorer_controls":strict_tests,"reservation_matched":0}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);root=Path(__file__).resolve().parents[1]
    p.add_argument("--pack",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--registry",type=Path,default=root/"out/open-rewire-source-audit-20261202-v1/names.json")
    p.add_argument("--frequencies",type=Path,default=root/"data/reasoning-diagnostics/char-identity-course-v1/character-frequencies.json")
    a=p.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    result=audit(a.pack,a.registry,a.frequencies);a.out.write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+"\n").encode())
    print(json.dumps(result,ensure_ascii=False))
