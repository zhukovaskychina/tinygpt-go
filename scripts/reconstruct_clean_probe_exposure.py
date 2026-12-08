#!/usr/bin/env python3
"""Reproduce the locked clean 10k-step row sampler on CPU, without model inference."""
import argparse
import ast
import hashlib
import json
import platform
import random
import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from audit_multihop_answer import parse_question

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/reasoning-multihop-2hop-big/v2-clean"
TRAINER = ROOT / "out/reasoning-expansion/speedtest/torch_train_grouped.py"
TORCH_GPT = ROOT / "tools/torch_gpt.py"
LAUNCH = ROOT / "scripts/train_clean_multihop_probe.py"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
PERSONA = ROOT / "data/persona/rabbit.json"


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def locked_sha(lock, filename):
    hits=[v for k,v in lock["inputs"].items() if Path(k).name==filename]
    if len(hits)!=1:
        raise ValueError(f"expected exactly one locked {filename}")
    return hits[0]


def extract(tree,name,scope,local):
    nodes=[n for n in tree if getattr(n,"name",None)==name]
    if len(nodes)!=1:
        raise ValueError(f"missing or ambiguous source node {name}")
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(scope),"exec"),local)
    return local[name]


def actor_names(q):
    facts,qa,qb=parse_question(q)
    return {qa,qb} | {n for edge in facts for n in edge}


def write_ids(out,name,items):
    path=out/(name+".txt")
    items=sorted(items)
    with path.open("xb") as f:
        for item in items:
            f.write(item.encode()+b"\n")
    return {"file":path.name,"count":len(items),"sha256":sha(path)}


def reconstruct(dest,lockfile,step_limit=None):
    lock=json.loads(lockfile.read_bytes())
    inputs={}
    for p in (TRAINER,TORCH_GPT,LAUNCH,DATA/"train.jsonl",DATA/"eval-seen.jsonl"):
        actual=sha(p)
        if actual!=locked_sha(lock,p.name):
            raise ValueError(f"input diverged from training run: {p}")
        inputs[p.name]=actual
    argv=lock["argv"]
    arg=lambda key: argv[argv.index(key)+1]
    steps=int(arg("--steps")) if step_limit is None else step_limit
    if steps<1 or steps>int(arg("--steps")):
        raise ValueError("invalid step range")
    seed=int(arg("--seed"))
    bucket_count=int(arg("--group-length-buckets"))
    max_seq=int(arg("--max-seq"))
    attn=float(arg("--attention-budget"))
    args=SimpleNamespace(group_batch=int(arg("--group-batch")),rows_per_group=int(arg("--rows-per-group")))
    tree=ast.parse(TRAINER.read_bytes())
    local={"BOS":0,"EOS":1}
    prefix_spec=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign)
                     and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="PREFIX")
    prefix=prefix_spec.format(**json.loads(PERSONA.read_bytes()))
    enc=extract(ast.parse(TORCH_GPT.read_bytes()).body,"Encoder",TORCH_GPT,{})(
        VOCAB.read_text(encoding="utf-8-sig"))
    encode=extract(tree.body,"encode_row",TRAINER,local)
    main_src=next(n.body for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="main")
    fit_rng=random.Random(20261201)
    fit_indices=set(fit_rng.sample(range(250000),2000))
    fit_sha=hashlib.sha256()
    by_group={}
    lengths=[]
    truncated=0
    with (DATA/"train.jsonl").open("rb") as fh:
        for i,raw in enumerate(fh):
            row=json.loads(raw)
            if i//2 in fit_indices:
                fit_sha.update(raw)
            gid=row.get("counterfactual_group") or row.get("group") or f"row-{i}"
            by_group.setdefault(gid,[]).append(i)
            n=len(encode(row,enc,prefix)[0])
            truncated+=max_seq>0 and n>max_seq
            lengths.append(min(max_seq,n) if max_seq>0 else n)
    if fit_sha.hexdigest()!=locked_sha(lock,"fit.jsonl"):
        raise ValueError("fit draw differs from locked SHA; incompatible RNG")
    ids=list(by_group)
    groups=list(by_group.values())
    if len(groups)!=250000 or any(g!=[2*i,2*i+1] for i,g in enumerate(groups)):
        raise ValueError("clean data pair ordering has changed")
    glens=[max(lengths[i] for i in g) for g in groups]
    order=sorted(range(len(groups)),key=glens.__getitem__)
    size=(len(order)+bucket_count-1)//bucket_count
    buckets=[[groups[i] for i in order[k:k+size]] for k in range(0,len(order),size)]
    spans=[[min(glens[i] for i in order[k:k+size]),max(glens[i] for i in order[k:k+size])]
           for k in range(0,len(order),size)]
    # Use the hash-verified trainer's own nested sampler including its random.sample draws.
    local.update(args=args,rng=random.Random(seed),group_buckets=buckets,groups=groups,buckets=None)
    sample=extract(main_src,"sample_batch",TRAINER,local)
    row_draws=[0]*len(lengths)
    trace=hashlib.sha256()
    rows_trimmed=0
    log_checks=[]
    for step in range(1,steps+1):
        batch=sample()
        span=max(lengths[i] for i in batch)
        while len(batch)>1 and len(batch)*span*span>attn:
            batch.pop()
            rows_trimmed+=1
        trace.update(struct.pack(f"<{2+len(batch)}I",step,len(batch),*batch))
        for i in batch:
            row_draws[i]+=1
        if step%int(arg("--log-every"))==0:
            log_checks.append([step,len(batch),len({i//2 for i in batch})])
    distinct={i for i,g in enumerate(groups) if any(row_draws[j] for j in g)}
    partial=[i for i in distinct if not all(row_draws[j] for j in groups[i])]
    if partial:
        raise ValueError("partial pairs require explicit definition")
    presented_names=set()
    with (DATA/"train.jsonl").open("rb") as fh:
        for i,raw in enumerate(fh):
            if row_draws[i]:
                presented_names.update(actor_names(json.loads(raw)["question"]))
    seen_pool=set()
    scene_coverage={}
    row_fully=row_empty=0
    with (DATA/"eval-seen.jsonl").open(encoding="utf-8") as fh:
        for raw in fh:
            row=json.loads(raw)
            names=actor_names(row["question"])
            scene_coverage.setdefault(row["group"],set()).update(names)
            seen_pool.update(names)
            row_fully+=names<=presented_names
            row_empty+=not bool(names & presented_names)
    dest.mkdir(parents=True,exist_ok=False)
    lists={"fit-presented":write_ids(dest,"fit-presented",{ids[i] for i in fit_indices&distinct}),
           "fit-never-presented":write_ids(dest,"fit-never-presented",{ids[i] for i in fit_indices-distinct}),
           "eval-seen-all-presented-names":write_ids(dest,"eval-seen-all-presented-names",
                    {g for g,n in scene_coverage.items() if n<=presented_names}),
           "eval-seen-mixed-name-exposure":write_ids(dest,"eval-seen-mixed-name-exposure",
                    {g for g,n in scene_coverage.items() if n&presented_names and n-presented_names}),
           "eval-seen-no-presented-names":write_ids(dest,"eval-seen-no-presented-names",
                    {g for g,n in scene_coverage.items() if not n&presented_names})}
    full_list=write_ids(dest,"all-presented-groups",{ids[i] for i in distinct})
    fit_path=dest/"fit.jsonl"
    with (DATA/"train.jsonl").open("rb") as f, fit_path.open("xb") as out:
        for i,raw in enumerate(f):
            if i//2 in fit_indices:
                out.write(raw)
    report={"schema":"clean-probe-optimizer-exposure-v1","model_scope":"random init, clean data only",
            "python":platform.python_version(),"steps_reconstructed":steps,
            "locked_target_steps":int(arg("--steps")),"seed":seed,"group_batch":args.group_batch,
            "rows_per_group":args.rows_per_group,"group_buckets":bucket_count,"attention_budget":attn,
            "input_lock_sha256":sha(lockfile),"inputs":inputs,"computed_fit_sha256":fit_sha.hexdigest(),
            "area":"sampling and batch application indices; actual optimization completion must match run log",
            "local_persona_sha256":sha(PERSONA),"persona_prefix":prefix,"vocab_sha256":sha(VOCAB),
            "min_sequence":min(lengths),"max_sequence":max(lengths),"mean_sequence":sum(lengths)/len(lengths),
            "truncated_rows":truncated,"bucket_spans":spans,"applied_row_draws":sum(row_draws),
            "rows_trimmed_by_attention":rows_trimmed,"unique_applied_rows":sum(n>0 for n in row_draws),
            "unique_applied_groups":len(distinct),"partial_applied_groups":len(partial),
            "group_draw_multiplicity":dict(sorted(Counter(row_draws[g[0]] for g in groups).items())),
            "ordered_batch_trace_sha256_le32":trace.hexdigest(),"train_log_crosscheck_step_rows_groups":log_checks,
            "applied_literal_entity_names":len(presented_names),"eval_seen_distinct_names":len(seen_pool),
            "eval_seen_distinct_names_actually_presented":len(seen_pool&presented_names),
            "eval_seen_complete_name_rows":row_fully,"eval_seen_zero_name_rows":row_empty,
            "all_presented_groups":full_list,"cohorts":lists}
    (dest/"registry.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input-lock",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--steps",type=int,help="optional prefix of the run")
    a=p.parse_args()
    r=reconstruct(a.out,a.input_lock,a.steps)
    print(json.dumps({"rows":r["applied_row_draws"],"groups":r["unique_applied_groups"],
                      "cohorts":{k:v["count"] for k,v in r["cohorts"].items()}},indent=2))


if __name__=="__main__":
    main()
