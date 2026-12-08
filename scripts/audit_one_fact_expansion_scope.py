"""Read-only audit of the existing single-fact builder against frozen, already-open controls."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import random

from audit_held_name_exposure import NameMatcher
import prepare_one_fact_name_roles as builder


ROOT=Path(__file__).resolve().parents[1];D=ROOT/"data/reasoning-diagnostics";O=ROOT/"out"
ROLE=D/"one-fact-name-roles-v2-plain";DEPTH=D/"depth-course-3to9-v2"


def rows(path):
    with path.open("rb") as f:yield from map(json.loads,f)


def panelsets():
    m=json.loads((ROLE/"manifest.json").read_bytes());pools={};pairs={};hashes={}
    for split in ("train","dev-known","dev-novel"):
        p=ROLE/(split+".jsonl");h=builder.sha(p);hashes["role/"+split]=h
        if h!=m["files"][p.name]["sha256"]:raise ValueError("role file changed")
        pair_list=[tuple(r["pair"]) for r in rows(p) if r["slot"]=="larger" and r["view"]=="ab" and r["comparator"]=="大"]
        if len(set(pair_list))!=len(pair_list) or len(pair_list)!=m["files"][p.name]["pairs"]:raise ValueError("bad pairs")
        pairs[split]=pair_list
        if split!="train":pools[split]={n for pp in pair_list for n in pp}
    p=D/"matched-binding-names-open-v1/mappings.jsonl";hashes["matched"]=builder.sha(p)
    pools["matched-novel"]={n for r in rows(p) for n in r["names_in_role_order"]["public_novel"]}
    p=D/"open-degree-rewire-v1/names-by-scene.json";hashes["rewire"]=builder.sha(p)
    pools["rewire-novel"]={n for r in json.loads(p.read_bytes()).values() for n in r["public_novel"]["names"]}
    manifest=json.loads((DEPTH/"manifest.json").read_bytes());hashes["depth-manifest"]=builder.sha(DEPTH/"manifest.json")
    for cohort in ("public_novel","synthetic_nested","synthetic_focus"):pools["depth/"+cohort]=set()
    for h in range(3,10):
        p=DEPTH/f"h{h}-open.jsonl.gz";digest=builder.sha(p);hashes["depth/open"+str(h)]=digest
        if digest!=manifest["depths"][str(h)]["open"]["sha256"]:raise ValueError("depth panel changed")
        with gzip.open(p,"rt",encoding="utf8") as f:
            for r in map(json.loads,f):
                for c in ("public_novel","synthetic_nested"):
                    for group in r["names"].get(c,[]):
                        pools["depth/"+c].update(group)
                        if c=="synthetic_nested":pools["depth/synthetic_focus"].update(group[i] for i in r["focus"])
    return pools,pairs,hashes


def counts(seen,pools):
    return {k:len(seen&v) for k,v in pools.items()}


def available_contexts(fam,names,matcher):
    # Every protected name is an unpunctuated CJK string. The only adjoining variable slots are L比R.
    if any(not all("\u3400"<=c<="\u9fff" for c in n) for n in names):raise ValueError("extend boundary check to non-CJK names")
    seen=set()
    fixed="\0".join(["大。"+s for s in builder.PROMPT.values()]+["小。"+s for s in builder.PROMPT.values()])
    seen.update(matcher.hits(fixed))
    for n in fam:
        text="\0".join((n+"比","比"+n+"大。","比"+n+"小。",builder.COPY+n+"。","答案："+n+"。"))
        seen.update(matcher.hits(text))
    prefix={n[:i] for n in fam for i in range(1,len(n)+1)}
    suffix={n[i:] for n in fam for i in range(len(n))}
    for n in names:
        for i,c in enumerate(n):
            if c=="比" and i and i+1<len(n) and n[:i] in suffix and n[i+1:] in prefix:seen.add(n)
    return seen


def audit():
    pools,pairs,hashes=panelsets();names=set.union(*pools.values());matcher=NameMatcher(sorted(names))
    actual=set();actual_rows=0
    for r in rows(ROLE/"train.jsonl"):
        actual_rows+=1
        for msg in r["messages"]:actual.update(matcher.hits(msg["content"]))
    reg=json.loads(builder.NAME_SET.read_bytes());freq=json.loads(builder.FREQ.read_bytes())
    vocab=builder.read_checkpoint_vocab(ROOT/"out/elementary-20m/run1-full.json")
    fam={n for n in reg["familiar"] if builder.valid_name(n,freq,vocab)}
    nov={n for n in reg["public_novel"] if builder.valid_name(n,freq,vocab)}
    seen=available_contexts(fam,names,matcher)
    dry={}
    for seed in (builder.SEED,builder.SEED+1):
        rng=random.Random(seed);s=builder.Selection(rng,freq)
        s.collect(fam,180);s.collect(nov,180)  # default 120 dev + 60 reserve per cohort, before any train draws
        chosen=s.collect(fam,512);picked=[(a,b) for _,a,b in chosen]
        lexical=set();touch=Counter()
        for key,a,b in chosen:
            hits=set()
            for r in builder.render("unused",[a,b],"train",key):
                for msg in r["messages"]:hits.update(matcher.hits(msg["content"].removeprefix(builder.HEAD)))
            lexical.update(hits)
            for k,v in pools.items():touch[k]+=bool(hits&v)
        old=pairs["train"];as_sets={frozenset(p) for p in old}
        dry[str(seed)]={"original_train_384_exact_prefix":old==picked[:len(old)],"repeated_original_train_pairs":sum(frozenset(p) in as_sets for p in picked),
                        "distinct_original_train_names_reused":len({n for p in old for n in p}&{n for p in picked for n in p}),
                        "total_distinct_control_names_in_messages":counts(lexical,pools),"new_training_scenes_touching_control_by_cohort":dict(touch),
                        "dev_known_original_scenes_with_any_name_hit":sum(bool(set(p)&lexical) for p in pairs["dev-known"])}
    return {"opened_only":True,"writes_training_rows":False,"hashes":hashes,"builder_sha256":builder.sha(Path(builder.__file__)),
            "v2_freezer_sha256":builder.sha(ROOT/"scripts/freeze_plain_one_fact_name_roles.py"),"candidate_registry_sha256":builder.sha(builder.NAME_SET),
            "char_frequency_sha256":builder.sha(builder.FREQ),"eligible_familiar":len(fam),"frozen_role_train_rows":actual_rows,
            "protected_distinct":{k:len(v) for k,v in pools.items()},"original_role_train_visible_hits":counts(actual,pools),
            "pool_full_name_literal_hits":counts({h for n in fam for h in matcher.hits(n)},pools),
            "possible_literal_hits_all_permitted_names_in_current_plain_templates_upper_bound":counts(seen,pools),
            "frozen_anonymous_seal":json.loads((ROLE/"reservation-recheck.json").read_bytes()),"dry_512_pairs_no_corpus_written":dry}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    data=audit()
    with a.out.open("x",encoding="utf8",newline="\n") as f:f.write(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in data.items() if k not in ("hashes","frozen_anonymous_seal")},ensure_ascii=False))
