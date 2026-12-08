"""Audit the actual A2k replay and freeze an optional equal-capability, info-proof-enriched replay."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from eval_binding_multihop import LABELS, sha
from freeze_multihop_replay import CAPS, content_key

ROOT=Path(__file__).resolve().parents[1]
SIZE_INFO=ROOT/"out/legacy-size-info-frozen-v1/legacy-size-info"
COURSE=ROOT/"out/reasoning-expansion/clean-goal-20261201"
TAG=re.compile(r"^【[^】]*】")
STRICT_PROOF=re.compile(r"推导：(.+?)；答案：(是|否|无法确定)。")
DIRECT=re.compile(r"答案：(是|否|无法确定)。")


def normalized(s):
    return "".join(TAG.sub("",s).split())


def signature(r):
    q,answer=r["messages"][:2]
    tag=TAG.match(q["content"])
    a=answer["content"]
    if m:=STRICT_PROOF.fullmatch(a):
        fmt, label="canonical-proof",m[2]
    elif m:=DIRECT.fullmatch(a):
        fmt, label="canonical-direct",m[1]
    else:
        fmt, label=("other-proof-prefixed" if a.startswith("推导：") else "other"),"other"
    return (tag[0] if tag else "untagged",fmt,label)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    source=ROOT/"data/mixed-7m/v1/train.jsonl"
    replay=ROOT/"data/multihop-six-replay/v1/replay.jsonl"
    original=json.loads(replay.with_name("manifest.json").read_bytes())
    meta_path=COURSE/"foundation-2k/out/binding-foundation-v1/candidate.step2000.json.meta.json"
    meta=json.loads(meta_path.read_bytes())
    raw_dir=COURSE/"foundation-8k/raw/binding-foundation/legacy-run1-A2k"
    info=ROOT/"data/reasoning-diagnostics/info-transfer-v1/train.information.proof.jsonl"
    input_hash={}
    def lock(p,h=None):
        d=sha(p)
        if h and h!=d:
            raise ValueError(f"SHA differs: {p}")
        input_hash[p.relative_to(ROOT).as_posix()]=d
    lock(source,original["source_sha256"])
    lock(replay,meta["inputs"]["replay"]["sha256"])
    lock(meta_path)
    lock(info,json.loads(info.with_name("manifest.json").read_bytes())["file_hashes"][info.name])
    lock(SIZE_INFO/"cases.jsonl",json.loads((SIZE_INFO/"manifest.json").read_bytes())["files"]["cases.jsonl"])
    diag=[json.loads(s) for s in (SIZE_INFO/"cases.jsonl").read_bytes().splitlines()]
    if len(diag)!=1200:
        raise ValueError("incomplete historical diagnostic")
    d_by_pack=defaultdict(set)
    for r in diag:
        d_by_pack[r["pack"]].add(normalized(r["question"]))
    legacy_prompts=set.union(*d_by_pack.values())
    info_eval_groups={r["group"] for r in diag if r["pack"].startswith("public-info")}
    matrix=ROOT/"data/generalization-7m/v1"
    general=json.loads((matrix/"manifest.json").read_bytes())["files"]
    matrix_questions,matrix_dialogues=set(),set()
    for name,rec in general.items():
        p=matrix/name
        lock(p,rec["sha256"])
        for line in p.read_bytes().splitlines():
            msgs=json.loads(line)["messages"]
            matrix_questions.update(normalized(m["content"]) for m in msgs if m["role"]=="user")
            matrix_dialogues.add(content_key(msgs))
    old=[json.loads(s) for s in replay.read_bytes().splitlines()]
    old_questions={normalized(m["content"]) for r in old for m in r["messages"] if m["role"]=="user"}
    if old_questions & legacy_prompts or any(content_key(r["messages"]) in matrix_dialogues for r in old):
        raise ValueError("prior replay has an excluded diagnostic prompt or generalization dialog")
    ids={int(r["id"].split(":")[1]):r for r in old}
    if len(ids)!=24000:
        raise ValueError("expected exact old 24k")
    pool=[json.loads(s) for s in info.read_bytes().splitlines()]
    pool_by_q={normalized(r["question"]):r for r in pool}
    known=set(pool_by_q)|d_by_pack["public-info-dev"]|d_by_pack["public-info-test"]
    profile=defaultdict(Counter)
    source_counts=Counter()
    labeled_info=set()
    cot=[]
    matched_ids=0
    base_hits=defaultdict(set)
    def mark(k,r):
        profile[k]["/".join(signature(r))]+=1
    with source.open("rb") as f:
        for n,line in enumerate(f,1):
            r=json.loads(line)
            cap=r["capability"]
            src=r.get("source","")
            msgs=r["messages"]
            q=normalized(msgs[0]["content"])
            qinfo=q in pool_by_q
            if q in legacy_prompts:
                base_hits["any_source"].add(q)
                base_hits[cap].add(q)
            if r.get("task")=="information":
                labeled_info.add(q)
                mark("run1/metadata-information",r)
            if qinfo:
                source_counts[f"run1/{cap}/candidate_question_present"]+=1
                gold=pool_by_q[q]["messages"][1]["content"]
                if gold==msgs[1]["content"]:
                    source_counts[f"run1/{cap}/candidate_question_and_gold_present_after_tag_strip"]+=1
            if cap=="cot":
                cot.append((q,n in ids,signature(r),src))
            if n in ids:
                oldr=ids[n]
                if oldr["messages"]!=msgs or oldr["capability"]!=cap or oldr["task"]!=(r.get("task") or r.get("category") or "unspecified"):
                    raise ValueError(f"old row does not match run1:{n}")
                matched_ids+=1
                tag,fmt,_=signature(r)
                profile["old_prompt_tags_by_cap"][f"{cap}/{tag}"]+=1
                if r.get("task")=="information":
                    mark("old/metadata-information",r)
                    profile["old/information-category"][f"{r.get('category')}/{tag}/{fmt}"]+=1
                if qinfo:
                    source_counts[f"old/{cap}/candidate_question_present"]+=1
    if matched_ids!=len(ids):
        raise ValueError("missing old replay provenance")
    for q,old_member,sig,src in cot:
        if q in known or q in labeled_info:
            profile["run1/cot-exact-known-info-question"]["/".join(sig)]+=1
            if old_member:
                profile["old/cot-exact-known-info-question"]["/".join(sig)]+=1
                profile["old/cot-info-source"][src]+=1
    existing_caps=Counter(r["capability"] for r in old)
    if existing_caps!=dict.fromkeys(CAPS,4000):
        raise ValueError("old replay cap sizes changed")
    eligible=defaultdict(list)
    exclusion=Counter()
    seen=set()
    for r in pool:
        q=normalized(r["question"])
        msg=r["messages"]
        if (not r["id"].startswith("train-information-") or msg!=[{"role":"user","content":r["question"]},
               {"role":"assistant","content":"推导："+r["trace"]+"；答案："+r["answer"]+"。"}] or
               signature(r)!=("untagged","canonical-proof",r["answer"]) or r["answer"] not in LABELS):
            raise ValueError("unexpected native info training schema")
        reasons=set()
        if q in legacy_prompts: reasons.add("same_old_eval_question_after_tag_and_space_removal")
        if r["group"] in info_eval_groups: reasons.add("same_public_info_eval_group")
        if q in matrix_questions: reasons.add("same_generalization_user_turn")
        if content_key(msg) in matrix_dialogues: reasons.add("same_generalization_dialog")
        if q in old_questions: reasons.add("same_old_replay_question_after_tag_and_space_removal")
        if q in seen: reasons.add("duplicate_candidate_question")
        seen.add(q)
        exclusion.update(reasons)
        if not reasons:
            eligible[r["difficulty"],r["answer"]].append(r)
    selected=[]
    for poolrows in eligible.values():
        if len(poolrows)<50:
            raise ValueError("not enough distinct clean training prompts within a cell")
        selected.extend(sorted(poolrows,key=lambda r:hashlib.sha256(content_key(r["messages"])).digest())[:50])
    if len(selected)!=600:
        raise ValueError("expected 12 difficulty/label strata")
    a.out.mkdir(parents=True,exist_ok=False)
    target=a.out/"replay.jsonl"
    shutil.copyfile(replay,target)
    with target.open("ab") as f:
        for r in selected:
            extra=dict(id="info-transfer:"+r["id"],capability="reasoning",task="information",
                       category=r["category"],group=r["group"],messages=r["messages"])
            f.write((json.dumps(extra,ensure_ascii=False,separators=(",",":"))+"\n").encode())
    # Use the seal owner's aggregate-only screening entry point. No acceptance cases are accessed.
    screen=ROOT/"scripts/seal_name_corpus.py"
    proc=subprocess.run([sys.executable,str(screen),"--recheck",str(info),str(target)],capture_output=True,encoding="utf8",check=True)
    sealed=json.loads(proc.stdout)
    if sealed["matched_reserved_names"]!=0:
        raise ValueError("proposed replay contains reserved names")
    counts=Counter()
    checkq=set()
    with target.open("rb") as f:
        for line in f:
            r=json.loads(line)
            counts[r["capability"]]+=1
            checkq.update(normalized(m["content"]) for m in r["messages"] if m["role"]=="user")
    if counts!=(existing_caps+Counter(reasoning=600)) or checkq & legacy_prompts:
        raise ValueError("final replay count or overlap error")
    paired={}
    for model_no in (0,1):
        f=raw_dir/f"m{model_no}.jsonl"
        lock(f,json.loads((raw_dir/f"m{model_no}.summary.json").read_bytes())["raw_sha256"])
        rows=[json.loads(s) for s in f.read_bytes().splitlines()]
        for k in ("public-info-dev","public-info-test"):
            used=[r for r in rows if r["pack"]==k]
            paired[f"m{model_no}/{k}"]={"rows":len(used),"proof_prefix":sum(r["raw"].startswith("推导：") for r in used),
                "parsed_go_proof":sum(bool(r["proof"]) for r in used),"valid_three_way_proof":sum(r["proof"] in LABELS for r in used),
                "strict_proof_correct":sum(r["proof"]==r["answer"] for r in used),"terminal_correct":sum(r["terminal"]==r["answer"] for r in used),
                "terminal_predictions":dict(Counter(r["terminal"] or "<invalid>" for r in used)),
                "stop":dict(Counter(r["finish_reason"] for r in used)),"mean_three_class_ce":sum(r["three_class_ce"] for r in used)/len(used)}
    lock(raw_dir/"inputs.json")
    lock(Path(__file__).resolve())
    lock(screen)
    report={"schema":"optional-public-info-proof-replay-v1","inputs":input_hash,
       "eligible_source":{"rows":len(pool),"distinct_questions":len(pool_by_q),"eligible_by_difficulty_label":{
            "/".join(k):len(v) for k,v in sorted(eligible.items())},"exclusions_overlapping":dict(exclusion)},
       "prior_replay_verified_source_rows":matched_ids,"prior_formats":{k:dict(v) for k,v in profile.items()},
       "tag_stripped_candidate_source_overlap_rows":dict(source_counts),
       "run1_first_user_question_overlap_with_legacy_distinct_by_pack":{
            k:len(q&base_hits["any_source"]) for k,q in d_by_pack.items()},
       "public_diagnostic_rechecks":paired,"models":json.loads((raw_dir/"inputs.json").read_bytes())["models"],
       "proposed_file":{"sha256":sha(target),"counts_by_cap":dict(counts),"retained_prior_rows":len(old),
            "added_per_difficulty_label":50,"selection":"smallest SHA256 of immutable native dialogue in each difficulty/label cell",
            "distinct_added_groups":len({r["group"] for r in selected}),
            "full_train_update_expected_subgroup_fraction":8/120*600/4600,
            "legacy_question_overlap":len(legacy_prompts&checkq),"additional_matrix_user_turn_overlap":0,
            "original_matrix_check":"full dialog, six capabilities plus additional transitive pack"},
       "sealed_name_aggregate":sealed,"deployed":False}
    (a.out/"audit.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(json.dumps({"source":len(pool),"eligible":sum(map(len,eligible.values())),"optional_replay":dict(counts),
                      "new_sha256":sha(target),"sealed_name_hits":sealed["matched_reserved_names"]},ensure_ascii=False))


if __name__=="__main__":
    main()
