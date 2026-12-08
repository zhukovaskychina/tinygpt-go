"""Freeze the K engine, external scoring modules and exact prospective optimizer-row prefixes."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import shutil
import struct
import sys
import tarfile
from train_k_paired_structures import KINDS,REPS,REVIEW,SOURCES,check,digest,load,load_graph

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"out";DATA=ROOT/"data/reasoning-diagnostics"
H=OUT/"twohop-whole-scene-h-20261202-v2/engine"
I=OUT/"single-fact-role-expansion-verified-20261202-v1/extracted"
MIX=DATA/"one-fact-mixed-length-v1"
GRAPH=DATA/"twohop-paired-structure-k-v1"
TOOL=OUT/"twohop-tool-six-repair-20261202-v1"
ENGINES=("train_k_paired_structures.py","run_k_paired_gate.py","k_parent_and_names.py")


def write(p,data):
    with p.open("x",encoding="utf8",newline="\n") as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write("\n")


def prospective(graph_source=GRAPH):
    from audit_expanded_role_optimizer_exposure import local_path
    sys.path.insert(0,str(H/"g-role-v2"));sys.path.insert(0,str(TOOL))
    import g_role_trainer as g
    from chat_arithmetic_replay_plan import ChatReplayPlan
    from twohop_tool_slot_plan import ToolSampler
    lock=load(H/"g-role-v2/g-lock.json")
    paths={k:local_path(ref) for k,ref,*_ in lock["source_spec"]}
    paths.update(expanded=I/"train.jsonl",mixed=MIX/"train.jsonl",graph=graph_source/"train.jsonl",
                 replay=ROOT/"data/multihop-six-replay/v2-public-info-proof/replay.jsonl",tool_supplement=ROOT/"data/multihop-six-replay/tool-supplement-v1/supplement.jsonl")
    sources={}
    for k in SOURCES:
        sources[k]=g.Corpus(paths[k],None,"",lambda *_:((0,1),(False,True)),2,replay=k=="replay")
    geometry=load_graph(graph_source);stream={k:random.Random(f"42/K/graph/{k}") for k in KINDS};bags={k:[] for k in KINDS}
    chat=ChatReplayPlan(OUT/"chat-seven-plus-one-replay-20261202-v1",paths["replay"],42,sources["replay"].by_cap["chat"])
    tool=ToolSampler(paths["tool_supplement"],42);rnd=random.Random(42);sha=hashlib.sha256();stages={}
    cnt=Counter();visits=Counter();supp=hashlib.sha256()
    checks={256,1000,3000,6000}
    for n in range(1,6001):
        batch=[]
        for k in KINDS:
            if not bags[k]:
                bags[k]=geometry[k].copy();stream[k].shuffle(bags[k])
            s=bags[k].pop();visits[s["scene"]]+=1
            for rep in REPS:batch.extend(("graph",j) for j in s["representations"][rep])
        for k in ("expanded",)*7+("mixed",)*4+("role",)*2+tuple(REVIEW[j%12] for j in range((n-1)*8,n*8)):
            anchor=sources[k]
            # Reconstruct the frozen row-uniform anchor/mate contract, including singleton groups.
            idx=rnd.randrange(len(anchor));gid=anchor.row_group[idx];members=anchor.members[gid] if gid>=0 else ()
            if len(members)<2:other=rnd.choice(anchor.singletons)
            else:
                other=rnd.choice(members)
                while idx==other:other=rnd.choice(members)
            batch.extend(((k,idx),(k,other)))
        for cap in g.CAPS:
            rows=chat.draw(n,rnd) if cap=="chat" else [rnd.choice(sources["replay"].by_cap[cap]) for _ in range(8)]
            batch.extend(("replay",i) for i in rows)
        bonus=tool.draw();tool.tally.update(cell for cell,_ in bonus)
        for cell,i in bonus:supp.update(struct.pack("<I",i));batch.append(("tool_supplement",i))
        check(len(batch)==120,"planned K batch length")
        sha.update(b"".join(struct.pack("<BI",SOURCES.index(k),j) for k,j in batch));cnt.update(k for k,j in batch)
        if n in checks:
            stages[str(n)]={"draw_sha256":sha.hexdigest(),"source_rows_consumed":dict(cnt),"graph_epochs":2*n/2048,
                            "distinct_graph_scenes":len(visits),"tool_indices_sha256":supp.hexdigest(),"tool_statistics":tool.statistics()}
    return {"seed":42,"source_order":SOURCES,"source_sha256":{k:digest(v) for k,v in paths.items()},
            "source_rows":{k:len(s) for k,s in sources.items()},"steps":stages}


def main():
    parser=argparse.ArgumentParser();parser.add_argument("action",choices=("sampler","package"));parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--graph-release",type=Path);parser.add_argument("--graph-source",type=Path,default=GRAPH)
    parser.add_argument("--v2-audit",type=Path);parser.add_argument("--audit-sha")
    parser.add_argument("--repair-dependencies",type=Path,nargs="*",default=[])
    parser.add_argument("--remote-graph",default="/root/autodl-tmp/twohop-paired-K-course-20261202-v1")
    a=parser.parse_args();target=a.out.resolve();target.mkdir(parents=True,exist_ok=True)
    if a.action=="sampler":
        write(target/"sampler-audit.json",prospective(a.graph_source));print(target/"sampler-audit.json");return
    proof=load(target/"sampler-audit.json");folder=target/"engine"
    independent=a.v2_audit or OUT/"twohop-paired-K-graph-independent-20261202-v1/audit.json"
    check(digest(independent)==(a.audit_sha if a.v2_audit else "14bed21e2452c70c1f29a7dbd99322cb8507651b8820a8f5f804547cc591cb4a"),"unregistered independent graph receipt")
    if a.v2_audit:
        check(digest(target/"ancestor-floors.json")=="d29b28cca5a66401fb94d4879ed253c7e9800b58de7a3979ea0fef3aed3cf01e",
              "wrong fixed G6k/I2k ancestor floors")
        expected={"k_repair_parent.py":"700c1d1ebffd57060283c688fc16dec2441870c7131e14b409cda4ce35f0e147",
                  "eval_tool_repair_gate.py":"2bd6431e4daefd6408684ae0b6c9e4de21399d7fde349c390cb0ce5daa0dcbb4"}
        check({p.name:digest(p) for p in a.repair_dependencies}==expected and len(expected)==len(a.repair_dependencies),"wrong repair certificate dependencies")
        check(digest(ROOT/"scripts/k_parent_and_names.py")=="9f432de53312f582967d5a31ffa8f69f907769d6432a0d63b58673eebc38690d","wrong I/R certification or names engine")
    graphroot=a.graph_release or a.graph_source
    names=["files.json","manifest.json","scenes.json","train.jsonl","fit.jsonl","open.jsonl","reservation-recheck.json","eval_twohop_paired_structures.py","eval_binding_multihop.py"]
    if a.v2_audit:names.extend(("audit.json","twohop_direction_worlds.py"))
    graphs={n:digest(graphroot/n) for n in names};g=load(graphroot/"manifest.json")
    audit=load(independent)
    if a.v2_audit:
        check(graphs["files.json"]=="cb7b5213a79cea57e788b1f879b28653e156759f90407a987295682937df1a20" and
              graphs["audit.json"]==digest(independent) and audit["verified"] and
              audit["fit_exact_train_rows"]==1536 and audit["manifest_sha256"]==graphs["manifest.json"] and
              audit["registry_sha256"]==graphs["scenes.json"] and all(graphs[k+".jsonl"]==v for k,v in audit["files"].items()) and
              audit["old_K1_or_new_train_open_named_graph_query_overlap"]==0 and not any(audit["raw_old_training_question_hits"].values()) and
              audit["reservation"]["matched_reserved_names"]==0,"independent direction-control audit or release differs")
    else:
        check(audit["verified"] and all(graphs[k]==v for k,v in audit["files_sha256"].items()) and
              audit["same_open_vs_training_exact_prompt_count"]==0,"independent graph audit differs")
    check(all(graphs[k]==v["sha256"] for k,v in g["files"].items()) and g["train_sha256"]==proof["source_sha256"]["graph"] and g["scenes_sha256"]==graphs["scenes.json"],"graph data mismatch")
    tools={n:digest(TOOL/n) for n in ("tool-repair.json","twohop_tool_slot_plan.py","eligible-train-indices.json","paired-512-updates.jsonl")}
    check(tools["tool-repair.json"]=="865db4212be75ef43876e36d197d286969e483ec7ea73364a38b8320efa608df","unregistered tool policy")
    folder.mkdir(exist_ok=False)
    for name in ENGINES:shutil.copyfile(ROOT/"scripts"/name,folder/name)
    shutil.copyfile(target/"sampler-audit.json",folder/"sampler-audit.json")
    if a.v2_audit:
        for source in a.repair_dependencies:shutil.copyfile(source,folder/source.name)
        shutil.copyfile(target/"ancestor-floors.json",folder/"ancestor-floors.json")
    shutil.copyfile(independent,folder/"independent-graph-audit.json")
    engine={f.name:digest(f) for f in folder.iterdir()}
    lock={"deployment":False,"remote_graph":a.remote_graph,"engine_files":engine,"graph_files":graphs,"tool_files":tools,"draw_sha256":{k:v["draw_sha256"] for k,v in proof["steps"].items()},
          "source_sha256":proof["source_sha256"],"registered_gates":[256,1000,3000,6000],"graph_pairs_per_step":2,"first_weight":.25,"lr":.00005}
    write(folder/"k-lock.json",lock)
    archive=target/("paired-K-engine-v2.tar.xz" if a.v2_audit else "paired-K-engine-v1.tar.xz")
    with tarfile.open(archive,"x:xz",preset=6) as t:
        for f in sorted(folder.iterdir()):
            info=tarfile.TarInfo(f.name);info.size=f.stat().st_size;info.mtime=0
            with f.open("rb") as data:t.addfile(info,data)
    with tarfile.open(archive) as t:
        check(set(t.getnames())=={p.name for p in folder.iterdir()} and all(hashlib.sha256(t.extractfile(n).read()).hexdigest()==digest(folder/n) for n in t.getnames()),"engine archive mismatch")
    write(target/"delivery.json",{"archive":archive.name,"sha256":digest(archive),"bytes":archive.stat().st_size,"k_lock_sha256":digest(folder/"k-lock.json")})
    print(target/"delivery.json")


if __name__=="__main__":main()
