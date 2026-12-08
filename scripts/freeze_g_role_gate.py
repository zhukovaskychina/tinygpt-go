"""Freeze a small G controller, two checkpoint hooks, input hashes and verified matrix references."""
import argparse
import ast
import hashlib
import io
import json
import tarfile
from pathlib import Path

from audit_held_name_exposure import NameMatcher
from run_bridge_stage import matrix_raw

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"out"
EVIDENCE=OUT/"reasoning-expansion/clean-goal-20261201"
ENGINE_SHA="c99c17459f17b110aff2fc0ddc57182b40317b292d4f8acff2f568d499dc0a83"
C2="b9fd550676d6fbe4c296c17c3b380d75316b46095ca83bfa02711356ad77d516"
A10="680a14536608ccec7b19dd346351e3ea6964f42509d16e69436a7de05e02eac4"

def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def encoded(obj):
    return (json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode()

def read(path):
    return json.loads(path.read_bytes())

def gated_trainer(raw):
    code=raw.decode().replace("\r\n","\n")
    # Alter the notification after completed snapshots only. The optimizer and all sampling stay in the frozen source.
    replacements={
        "def main():":"def main(checkpoint_gate=None):",
        '                snapshot(f"candidate.step{step}.json")':'''                name = f"candidate.step{step}.json"
                record = snapshot(name)
                if checkpoint_gate:
                    failures = checkpoint_gate(step, args.out_dir/name, record)
                    if failures:
                        record.update(status="gate-stopped", stopped_at=now(), gate_failures=failures)
                        save_json(args.out_dir/(name+".meta.json"), record)
                        save_json(args.out_dir/"run.json", record)
                        print(f"stopped_at={record['stopped_at']} step={step} failures={failures}", flush=True)
                        return''',
        '        final.update(finished_at=now(),status="finished")':'''        if checkpoint_gate:
            final["gate_failures"] = checkpoint_gate(n_done, args.out_dir/"candidate.json", final)
        final.update(finished_at=now(),status="finished")'''}
    for old,new in replacements.items():
        if code.count(old)!=1:raise ValueError("unexpected frozen trainer checkpoint interface")
        code=code.replace(old,new)
    return code.encode()

def public_exposure(course,names):
    table=read(names)
    public={name for row in table.values() for name in row["public_novel"]["names"]}
    matcher=NameMatcher(sorted(public))
    seen=set()
    for line in course.read_bytes().splitlines():
        for msg in json.loads(line)["messages"]:seen.update(matcher.hits(msg["content"]))
    clean=[g for g,v in table.items() if not seen.intersection(v["public_novel"]["names"])]
    return {"novel_names":len(public),"new_train_hits":len(seen),"h2_clean_groups":sum(g.startswith("open-rewire-2-") for g in clean)}

def build(dest):
    released=OUT/"single-fact-role-engine-20261202-v1"
    eng=released/"role-engine-v1.tar.xz"
    if sha(eng)!=ENGINE_SHA:raise ValueError("unexpected 7+1 engine")
    with tarfile.open(eng) as t:
        engine=read(released/"engine-lock.json")
        if any(hashlib.sha256(t.extractfile(n).read()).hexdigest()!=v for n,v in engine.items()):raise ValueError("engine lock mismatch")
        derived=gated_trainer(t.extractfile("train_char_identity_tools.py").read())
    files={"g_role_trainer.py":derived}
    bridge=OUT/"bridge-trainer-20261202-v1"
    # Use E/F's existing validated panel runner, retry receipts and matrix turn-level validator as-is.
    common=(bridge/"run_bridge_stage.py").read_text(encoding="utf8")
    members=[ast.get_source_segment(common,f) for f in ast.parse(common).body if isinstance(f,ast.FunctionDef) and f.name in ("job","matrix_raw")]
    if len(members)!=2:raise ValueError("unexpected bridge gate interface")
    files["g_panel_utils.py"]=("import json, os, subprocess, sys\nimport run_char_identity_continuation as base\n\n"+"\n\n".join(members)+"\n").encode()
    files["run_char_identity_continuation.py"]=(bridge/"run_char_identity_continuation.py").read_bytes()
    for n in ("run_g_role_gate.py","eval_entity_bridge_degree.py"):
        files[n]=(ROOT/"scripts"/n).read_bytes()
    # Use the same bridge evaluation implementation for both degree and one-stage launches.
    with tarfile.open(OUT/"entity-bridge-v2-20261202/entity-bridge-v2.tar.xz") as t:
        for n in ("eval_binding_multihop.py","eval_entity_bridge.py"):
            files[n]=t.extractfile(n).read()
    refs=read(bridge/"c-references.json")
    role=read(OUT/"one-fact-name-roles-plain-20261202-v2/delivery.json")["files"]
    rew=read(OUT/"open-degree-rewire-20261202-v1/delivery.json")["files"]
    with tarfile.open(OUT/"matched-binding-names-20261202-v1/matched-binding-names-ac.tar.xz") as t:
        matched={n:hashlib.sha256(t.extractfile(n).read()).hexdigest() for n in
                 ("eval_matched_binding_names.py","eval_binding_multihop.py","cases.jsonl","manifest.json","mappings.jsonl","persona.json")}
    old=("curriculum/train-binding.jsonl","partner/train.jsonl","curriculum/train-hops1.jsonl","curriculum/train-hops2.jsonl")
    bf=read(bridge/"bridge-lock.json")["files"]
    sources=[("role","role/train.jsonl",60,9216)]
    sources.extend((k,"c/train-"+k+".jsonl",v,n) for k,v,n in zip(("echo","copy","identity","index"),(8,10,2,4),(23952,24576,49152,98304)))
    sources.extend((k,"a/"+p,v,n) for k,p,v,n in zip(("binding","partner","hops1","hops2"),old,(2,2,1,1),(48000,336000,54000,60000)))
    sources.extend((k,"bridge/train-"+k+".jsonl",v,n) for k,v,n in zip(("one","two","distractor","broken"),(3,3,2,2),(22528,30720,30720,38400)))
    external={"role":role,"engine":engine,"matched":matched,"rewire":rew,
              "a":{p:refs["a"][p] for p in (*old,"matrix/cases.jsonl","scripts/eval_multihop_matrix.py","scripts/evaluate_elementary.py","tools/torch_train.py","tools/torch_gpt.py")},
              "c":{k:refs["bundle"][k] for k in ("train-echo.jsonl","train-copy.jsonl","train-identity.jsonl","train-index.jsonl","supplement.jsonl")},
              "bridge":{k:bf[k] for k in ("manifest.json","train-one.jsonl","train-two.jsonl","train-distractor.jsonl","train-broken.jsonl","dev-one.jsonl","degree-control-dev.jsonl")}}
    external["a"]["replay/public-info-proof-v2.jsonl"]=refs["approved_enhanced_replay_sha256"]
    cases=EVIDENCE/"matrix/cases.jsonl"
    if sha(cases)!=external["a"]["matrix/cases.jsonl"]:raise ValueError("matrix source changed")
    base_matrices={}
    for short,path,weight in (("run1",EVIDENCE/"initial/raw/matrix-run1",refs["a"].get("base/run1-full.json","d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e")),
                              ("A",EVIDENCE/"foundation-10k-final/raw/binding-foundation/final-matrix",A10),
                              ("C2k",EVIDENCE/"char-c2k-gates-final/progress-evals/matrix-2000",C2)):
        base_matrices[short]={"matrix":matrix_raw(path,cases),"weight":weight,"raw":sha(path/"raw.jsonl"),"summary":sha(path/"summary.json")}
    cbase=read(EVIDENCE/"bridge-training-audit-20261202/E/step-0/evaluations/step-0/report.json")
    if cbase["checkpoint_sha256"]!=C2 or cbase["matrix"]!=base_matrices["C2k"]["matrix"]:raise ValueError("C2 identity")
    cdev=cbase["bridge"]["dev"]
    expo=public_exposure(ROOT/"data/reasoning-diagnostics/one-fact-name-roles-v2-plain/train.jsonl",
                         OUT/"open-degree-rewire-20261202-v1/local-packet/names-by-scene.json")
    lock={"external":external,"model_config":refs["model_config"],"persona_sha256":refs["persona_sha256"],
          "source_spec":sources,"six_references":base_matrices,"C2k_bridge":{"one_roles":cdev["one"]["groups"]["roles_both_base"]["correct"],
          "one_all3":cdev["one"]["groups"]["all3_base"]["correct"],"degree_all6":cdev["broken"]["groups"]["degree_changed_and_stable_all6"]["correct"]},
          "released_engine_sha":ENGINE_SHA,"new_role_rewire_exposure":expo,
          "local_files":{n:hashlib.sha256(v).hexdigest() for n,v in files.items()}}
    files["g-lock.json"]=encoded(lock)
    dest.mkdir(parents=True,exist_ok=False)
    for n,v in files.items():(dest/n).write_bytes(v)
    tar=dest/"g-role-gates-v2.tar.xz"
    with tarfile.open(tar,"x:xz",preset=6) as t:
        for n,v in sorted(files.items()):
            m=tarfile.TarInfo(n);m.size=len(v);t.addfile(m,io.BytesIO(v))
    with tarfile.open(tar) as t:
        if {m.name:t.extractfile(m).read() for m in t.getmembers()}!=files:raise ValueError("archive readback failed")
    print(sha(tar),sha(dest/"g-lock.json"),tar.stat().st_size,expo)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    build(a.out)
