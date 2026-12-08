"""Build H's opened training-control partitions, precompute its optimizer trace, and freeze the portable runner."""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import random
import shutil
import sys
import tarfile

from bridge_degree_six import WholeSceneSampler, digest, load, require, write
import train_h_scene as h

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"out"
G = OUT/"single-fact-role-gate-20261202-v2"
FROZEN = OUT/"bridge-degree-six-sampler-20261202-v1"
DIAG = ROOT/"data/reasoning-diagnostics"
BRIDGE = DIAG/"entity-bridge-course-v2"
REPLAY = ROOT/"data/multihop-six-replay/v2-public-info-proof/replay.jsonl"
SUPP = ROOT/"data/multihop-six-replay/tool-supplement-v1/supplement.jsonl"
G_SHA = "e8fbae5608948b68199b7b55831994006bbbe58fc05e4bbab63eddf04daf60ed"


def training_sources():
    sources = [DIAG/"one-fact-name-roles-v2-plain/train.jsonl"]
    sources.extend(DIAG/f"char-identity-course-v1/train-{k}.jsonl" for k in ("echo","copy","identity","index"))
    courses = DIAG/"entity-binding-curriculum-v1"
    sources.extend([courses/"train-binding.jsonl",DIAG/"name-partner-binding-v1/train.jsonl",
                    courses/"train-hops1.jsonl",courses/"train-hops2.jsonl"])
    sources.extend(BRIDGE/f"train-{k}.jsonl" for k in ("one","two","distractor","broken"))
    g = load(G/"g-lock.json")
    require(digest(G/"g-lock.json") == G_SHA, "wrong G external lock")
    for path, (name,ref,_,_) in zip(sources,g["source_spec"],strict=True):
        group,relative = ref.split("/",1)
        require(digest(path) == g["external"][group][relative], "wrong training source "+name)
    require(digest(REPLAY) == g["external"]["a"]["replay/public-info-proof-v2.jsonl"] and
            digest(SUPP) == g["external"]["c"]["supplement.jsonl"], "wrong original replay")
    return sources


def panels(out):
    subset = load(FROZEN/"scenes.json")
    idx = {i for scene in subset if not scene["tiny_fit"] for i in scene["rows"]}
    require(len(idx) == 496*6, "wrong remaining controls")
    out.mkdir(parents=True,exist_ok=False)
    for n in ("manifest.json","scenes.json"):
        shutil.copyfile(FROZEN/n,out/n)
    shutil.copytree(FROZEN/"tiny-fit",out/"tiny-fit")
    remainder = out/"remainder"
    remainder.mkdir()
    path = remainder/"degree-control-fit.jsonl"
    with (BRIDGE/"train-broken.jsonl").open("rb") as f, path.open("xb") as g:
        for i,line in enumerate(f):
            if i in idx:
                g.write(line)
    write(remainder/"manifest.json",{"controls_per_stage":496,"files":{path.name:{"sha256":digest(path)}},
            "role_tiny_mode":"opened original training-source controls excluded from H updates",
            "role_all_mode":"members of actual H full training source","previous_fixed_fit_scenes":84,
            "outside_previous_fixed_fit":412})


def audit(degree, out):
    sys.path.insert(0,str(G))
    import g_role_trainer as g
    from chat_arithmetic_replay_plan import ChatReplayPlan
    new_paths = training_sources()
    control_q = {}
    for panel in ("tiny-fit","remainder"):
        with (degree/panel/"degree-control-fit.jsonl").open("rb") as f:
            for row in map(json.loads,f):
                require(row["question"] not in control_q, "duplicate probe text")
                control_q[row["question"]] = panel
    # Check if ordinary review/replay could present an excluded original H question under another ID.
    for src in [*new_paths[:-1],REPLAY,SUPP]:
        with src.open("rb") as f:
            for row in map(json.loads,f):
                require(all(m["content"] not in control_q for m in row["messages"] if m["role"]=="user"),
                        "a review source contains a whole-scene control question")
    def stub(*unused):
        return [0,1],[False,True]
    data_args = (None,None,stub,2)
    new = [g.Corpus(p,*data_args) for p in new_paths]
    old = g.Corpus(REPLAY,*data_args,replay=True)
    supp = g.Corpus(SUPP,*data_args)
    sources = {src:j for j,src in enumerate([*new,old,supp])}
    plan = OUT/"chat-seven-plus-one-replay-20261202-v1"
    records = {}
    for scope in ("tiny_fit","all"):
        for dose in (24,36):
            for plan_enabled in (False,True):
                rng = random.Random(42)
                stream = h.SceneStream(WholeSceneSampler(degree,new_paths[-1],42,scope))
                supp_sampler = g.SupplementSampler(SUPP,42)
                chat = ChatReplayPlan(plan,REPLAY,42,old.by_cap["chat"]) if plan_enabled else None
                accum = hashlib.sha256()
                counts = Counter()
                scenes = Counter()
                gates = {}
                for step in range(1,513):
                    picks, items, bonus = h.sample(rng,new,old,supp,supp_sampler,chat,stream,dose,step,g)
                    accum.update(h.draw_bytes(picks,sources))
                    counts.update(h.ALL_SOURCES[sources[s]] for s,i in picks)
                    scenes.update(item["scene"] for item in items)
                    if step in (64,256,512):
                        gates[str(step)] = {"draw_sha256":accum.hexdigest(),"distinct_scenes":len(scenes),
                            "min_visits_all_eligible":min(scenes[s["scene"]] for s in stream.original.scenes),
                            "max_visits":max(scenes.values()),"actual_counts":dict(counts)}
                records[f"{scope}/{dose}/chat-{'7+1' if plan_enabled else 'uniform'}"] = gates
    write(out,{"source_hashes":{k:digest(p) for k,p in zip(h.ALL_SOURCES,[*new_paths,REPLAY,SUPP],strict=True)},
               "same_literal_prompt_in_any_other_training_source":0,"all_focused_prompts_checked":len(control_q),
               "source_index_format":"uint8 source then uint32 little-endian submitted-original-row",
               "seed":42,"trace":records,"first_weight_does_not_enter_sampling":True,
               "sampler_sha256":digest(Path(h.__file__)),"freeze_sha256":digest(Path(__file__))})


def pack(degree, out, reference):
    require(digest(G/"g-lock.json") == G_SHA,"wrong G version")
    require(load(reference)["sampler_sha256"] == digest(Path(h.__file__)), "draw reference uses another H training module")
    out.mkdir(parents=True,exist_ok=False)
    files = {}
    files["sampler-audit.json"] = reference
    for n in ("train_h_scene.py","run_h_scene_gate.py","bridge_degree_six.py","audit_entity_bridge.py"):
        files[n] = ROOT/"scripts"/n
    for n in [*load(G/"g-lock.json")["local_files"],"g-lock.json"]:
        files["g-role-v2/"+n] = G/n
    for name,src in files.items():
        dst = out/name
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,dst)
    locked = {p.relative_to(degree).as_posix():digest(p) for p in sorted(degree.rglob("*")) if p.is_file()}
    lock = {"schema":"H-whole-scene-gated-v2","deployment":False,"g_lock_sha256":G_SHA,
            "files":{n:digest(src) for n,src in sorted(files.items())},"degree_files":locked}
    write(out/"h-lock.json",lock)
    members = {**{n:out/n for n in files},"h-lock.json":out/"h-lock.json",**{"degree/"+n:degree/n for n in locked}}
    archive = out/"h-scene-gate-v2.tar.xz"
    with archive.open("xb") as f, tarfile.open(fileobj=f,mode="w:xz",preset=6) as tar:
        for name,src in sorted(members.items()):
            data = src.read_bytes()
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            tar.addfile(entry,io.BytesIO(data))
    with tarfile.open(archive,"r:xz") as tar:
        require(set(tar.getnames()) == set(members), "archive member mismatch")
        for name,p in members.items():
            require(digest(p) == hashlib.sha256(tar.extractfile(name).read()).hexdigest(),"compressed member mismatch")
    print("archive",archive.stat().st_size,digest(archive),"lock",digest(out/"h-lock.json"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("panels","audit","pack"))
    p.add_argument("--degree",type=Path)
    p.add_argument("--audit",type=Path,help="frozen 8-setting real-source sampler audit when packaging")
    p.add_argument("--out",type=Path,required=True)
    a = p.parse_args()
    if a.action=="panels":
        panels(a.out)
    else:
        require(a.degree is not None,"need --degree")
        if a.action=="audit":
            audit(a.degree,a.out)
        else:
            require(a.audit is not None,"need --audit to package expected draws")
            pack(a.degree,a.out,a.audit)
