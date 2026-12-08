"""Render the fixed 6,000-update graph schedule with new whole-entity aliases for every scene visit."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import random
import shutil
import struct
from tempfile import TemporaryDirectory

from audit_anchored_plus_small_graph_sampler import SmallStream,read_course
from audit_small_query_triad import parse
from depth_name_isolation import possible_reserved
from prepare_depth_course import raw
from prepare_small_query_triad import INTRO,save
from small_visit_name_guard import SMALL,DIAG,ROOT
from verify_role_expansion import read,records,require,sha

SEED="small-graph-name-visit-42-v1"
RELEASE=ROOT/"out/small-triad-visit-rename-release-20261202-v1"
ORIGINAL_LOCK="45abb256100e3bb7c648d2e5aa9397028a901ab3af16bc4ffa05de2a18a89b60"
PROOF=ROOT/"out/anchored-S-plus-small-graph-144-sampler-20261202-v1/sampler-audit.json"
PROOF_SHA="f58f1023e13bb7980802f1519fca816406a4f23d6e00a6375b7eccc3bd88154d"
STAGES=("direct","turn","rewire")


def draw_aliases(names,by_bucket,rare,used,rng):
    result={}
    this=[]
    for rep in ("base","augmented"):
        mapping={}
        for n in names[rep]:
            choices=by_bucket[len(n),rare[n]]
            for _ in range(10000):
                alt=rng.choice(choices)
                if alt not in used and all(alt not in v and v not in alt for v in this):
                    mapping[n]=alt
                    this.append(alt)
                    break
            else:
                raise ValueError("could not draw a fresh alias with the registered length and character rarity")
        result[rep]=mapping
    used.update(this)
    return result


def question(facts,q,mapping):
    return (INTRO+"".join(mapping[a]+"比"+mapping[b]+c+"。" for a,b,c in facts)+
            mapping[q[0]]+"比"+mapping[q[1]]+q[2]+"吗？")


def original_controls(dest,rows):
    selected={r["scene"] for r in records(SMALL/"fit.jsonl")}
    groups=defaultdict(list)
    for r in rows:
        if r["scene"] not in selected and r["scene"] not in groups[r["stage"]]:
            groups[r["stage"]].append(r["scene"])
    require(all(len(g)==80 for g in groups.values()),"wrong remainder of original training scenes")
    packs=[]
    for j in (1,2,3):
        folder=dest/f"original-alias-{j}"
        folder.mkdir()
        out=folder/"fit.jsonl"
        if j==1:
            shutil.copyfile(SMALL/"fit.jsonl",out)
        else:
            choose={scene for s in STAGES for scene in sorted(groups[s],key=lambda n:hashlib.sha256(
                    ("split-original-alias-v1/"+n).encode()).digest())[(j-2)*40:(j-1)*40]}
            with out.open("xb") as f:
                for r in rows:
                    if r["scene"] in choose:
                        f.write(raw(r))
        save(folder/"manifest.json",{"schema":"original-alias-"+str(j),"files":{"fit.jsonl":{"sha256":sha(out),"scenes":120,"rows":1440}}})
        packs.append(folder)
    controls=[set(r["id"] for r in records(f/"fit.jsonl")) for f in packs]
    require(sum(map(len,controls))==len(set.union(*controls))==len(rows),"original-alias controls overlap or omit scenes")
    shutil.copyfile(SMALL/"train.jsonl",dest/"original-source.jsonl")
    shutil.copyfile(SMALL/"open.jsonl",dest/"open.jsonl")
    return selected


def build(dest,policy_dir):
    require(not dest.exists() and sha(SMALL/"manifest.json")==ORIGINAL_LOCK and sha(PROOF)==PROOF_SHA,
            "need a fresh destination and the registered original schedule")
    policy=read(policy_dir/"source-policy.json")
    poolpath=policy_dir/"eligible-training-names.txt"
    require(sha(poolpath)==policy["eligible_names_sha256"] and
            sha(policy_dir/"protected-complete-names.txt")==policy["protected_names_sha256"],"spelling ledgers changed")
    vocab=poolpath.read_text(encoding="utf8").splitlines()
    allrows=list(records(SMALL/"train.jsonl"))
    oldscenes={p["scene"]:p for p in read(SMALL/"scenes.json") if p["cohort"]=="train_source"}
    oldnames={n for p in oldscenes.values() for pool in p["names"].values() for n in pool}
    require(not set(vocab)&oldnames,"original aliases entered the new pool")
    freq=read(DIAG/"char-identity-course-v1/character-frequencies.json")
    rare={n:min(freq[c]["source_quartile"] for c in n) for n in (*vocab,*sorted(oldnames))}
    buckets=defaultdict(list)
    for n in vocab:
        buckets[len(n),rare[n]].append(n)
    templates=[]
    for r in allrows:
        facts,q,*_=parse(r["question"])
        ident={n:n for edge in facts for n in edge[:2]}
        require(question(facts,q,ident)==r["question"],"source cannot be rendered bijectively")
        templates.append((facts,q))
    course=read_course(SMALL/"train.jsonl")
    stream=SmallStream(course)
    expected=read(PROOF)["plans"]["triad-only"]["gates"]
    rng=random.Random(SEED)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        out=Path(tmp)/"payload"
        out.mkdir()
        fit=original_controls(out,allrows)
        hits=Counter()
        seen=defaultdict(set)
        mapping_counts=Counter()
        occurrence=Counter()
        lengths=Counter()
        fits={}
        allq=set()
        stage_names=defaultdict(set)
        by_stage=Counter()
        cumul={}
        trace=hashlib.sha256()
        projection=hashlib.sha256()
        base_rows=physical=0
        with (out/"train.jsonl").open("xb") as rows_file,(out/"visits.jsonl").open("xb") as visits,(out/"fit.jsonl").open("xb") as fit_file:
            for step in range(1,6001):
                for stage,scene,indices in stream.draw(step):
                    hit=hits[scene]+1
                    hits[scene]=hit
                    name=f"{scene}-visit-{hit:03d}"
                    source=oldscenes[scene]
                    aliases=draw_aliases(source["names"],buckets,rare,seen[scene],rng)
                    mapping_counts.update(n for ns in aliases.values() for n in ns.values())
                    stage_names[stage].update(n for ns in aliases.values() for n in ns.values())
                    first=physical
                    by_stage[stage]+=1
                    include=scene in fit and hit==1
                    for i in indices:
                        original=allrows[i]
                        rep=original["representation"]
                        m=aliases[rep]
                        f,q=templates[i]
                        text=question(f,q,m)
                        require(not possible_reserved(text),"reserved naming grammar in new prompt")
                        digest=hashlib.sha256(text.encode()).digest()
                        require(digest not in allq,"duplicate actual training prompt")
                        allq.add(digest)
                        nms=[m[n] for clause in (*f,q) for n in clause[:2]]
                        occurrence.update(nms)
                        lengths.update((len(n),rare[n]) for n in nms)
                        r={**original,"id":f"{name}/{rep}/{original['world']}/{original['cell']}","group":f"{name}/{rep}",
                           "counterfactual_group":f"{name}/{rep}/{original['cell']}","scene":name,"base_scene":scene,
                           "base_id":original["id"],"base_row":i,"visit":hit,"step":step,"question":text,
                           "messages":[{"role":"user","content":text},original["messages"][1]]}
                        encoded=raw(r)
                        rows_file.write(encoded)
                        if include:
                            fit_file.write(encoded)
                        trace.update(struct.pack("<BI",0,i))
                        projection.update(struct.pack("<II",i,physical))
                        physical+=1
                    visit=dict(step=step,stage=stage,scene=scene,visit=hit,visit_scene=name,first_row_0based=first,
                               rows=12,base_rows=list(indices),names=aliases)
                    visits.write(raw(visit))
                    if include:
                        fits[scene]=dict(visit_scene=name,visit=hit,step=step,first_row_0based=first)
                    base_rows+=len(indices)
                if str(step) in expected:
                    require(trace.hexdigest()==expected[str(step)]["graph"],"physical baseline prefix differs at "+str(step))
                    cumul[str(step)]=dict(training_rows=physical,visit_slots=2*step,aliases_distinct=len(mapping_counts),
                         graph_projection=trace.hexdigest(),base_to_new_indices=projection.hexdigest(),
                         old_fit_first_visits=len(fits),visits_by_stage=dict(by_stage))
        require(base_rows==physical==len(allq)==144000 and len(hits)==360 and len(fits)==120 and
                max(z["step"] for z in fits.values())<=240,"incomplete realized train/fit schedule")
        save(out/"fit-visits.json",fits)
        with (out/"used-names.jsonl").open("xb") as f:
            for n in sorted(mapping_counts):
                f.write(raw(dict(name=n,length=len(n),visits=mapping_counts[n],user_entity_mentions=occurrence[n],
                                 least_frequent_character_quartile=rare[n])))
        save(out/"exposure.json",dict(steps=6000,training_rows=physical,visit_slots=12000,
            old_logical_graph_rows=len(allrows),actual_names=len(mapping_counts),name_assignments=sum(mapping_counts.values()),
            printed_user_entity_mentions=sum(occurrence.values()),unique_scene_name_assignments=sum(map(len,seen.values())),
            actual_unique_prompts=len(allq),old_names_in_new_pool=0,names_by_stage={k:len(v) for k,v in stage_names.items()},
            visit_count_histogram=dict(Counter(hits.values())),term_counts_by_length_and_min_char_quartile={
                f"{l}/{q}":v for (l,q),v in sorted(lengths.items())},candidate_buckets={f"{l}/{q}":len(s) for (l,q),s in sorted(buckets.items())},
            max_first_fit_step=max(x["step"] for x in fits.values()),prefix=cumul))
        shutil.copyfile(policy_dir/"source-policy.json",out/"source-policy.json")
        files={p.relative_to(out).as_posix():{"sha256":sha(p)} for p in sorted(out.rglob("*")) if p.is_file()}
        for name,size,scenes in (("train",144000,12000),("fit",1440,120),("open",1440,120),("original-source",4320,360)):
            files[name+".jsonl"].update(rows=size,scenes=scenes)
        save(out/"manifest.json",dict(schema="small-query-triad-visit-rename-v1",deployment=False,graph_plan="triad-only",
             sampler_seed=42,lexical_seed=SEED,reference_schedule_sha256=PROOF_SHA,original_manifest_sha256=ORIGINAL_LOCK,
             generator_sha256=sha(Path(__file__)),protected_names_sha256=policy["protected_names_sha256"],
             allowed_name_pool_sha256=sha(poolpath),alias_policy="same length and rarest-character source quartile; no word reused in one original scene",
             files=files))
        out.rename(dest)
    print(json.dumps(read(dest/"manifest.json")["files"]["train.jsonl"]),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=DIAG/"small-query-triad-visit-rename-v1")
    p.add_argument("--policy",type=Path,default=RELEASE/"name-policy-v2")
    a=p.parse_args()
    build(a.out,a.policy)
