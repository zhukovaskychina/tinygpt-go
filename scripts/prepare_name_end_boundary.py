"""Match complete names to their one-character-shorter forms in the same native question."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory

import expand_one_fact_name_roles as expanded
from audit_held_name_exposure import NameMatcher
from eval_one_fact_name_roles import audit_pair
import prepare_one_fact_name_roles as names


ROOT = names.ROOT
MIX = ROOT / "data/reasoning-diagnostics/one-fact-mixed-length-v1"
SEED = 202612023023


def rows(path):
    return list(map(json.loads,path.read_bytes().splitlines()))


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def build(out):
    rng = random.Random(SEED)
    manifest = json.loads((MIX/"manifest.json").read_bytes())
    require(names.sha(MIX/"pairs.jsonl")==manifest["pair_registry_sha256"],"mixed source changed")
    prior = rows(MIX/"pairs.jsonl")
    groups,_,original_locks = expanded.protected()
    depths = ROOT/"out/depth-course-direction-20261202-v1/opened-novel-names.txt"
    require(names.sha(depths)=="093e27f5c454e70f80d1158684e2671bf3674e40754bb2800d17df0e87de6f19","changed deep panel")
    common_block = set.union(*groups.values()) | set(depths.read_text(encoding="utf8").splitlines())
    # Familiar recombinations deliberately share earlier training names. Only the new dev cohort is novel.
    public = {n for r in prior if r["split"]=="dev-novel" for n in r["pair"]}
    public.update(n[:-1] for n in tuple(public) if len(n)>2)
    train_guard = NameMatcher(sorted(common_block | public))
    open_guard = NameMatcher(sorted(common_block))
    families = []
    all_names = {}
    for split, budget in (("dev-novel",48),("train",80)):
        used = set()
        guard = open_guard if split=="dev-novel" else train_guard
        candidates = [r for r in prior if r["split"]==split]
        rng.shuffle(candidates)
        counts = Counter()
        for row in candidates:
            other, full = sorted(row["pair"],key=len)
            short = full[:-1]
            width = len(full)
            spells = {short,full,other}
            if counts[width]>=budget or len(spells)!=3 or any(set(other)&set(full)) or spells & used:
                continue
            family = f"boundary-{split}-{len(used)//3:04d}"
            views = {}
            flip = bool(rng.getrandbits(1))
            for variant, target in (("short",short),("long",full)):
                pair = [other,target] if flip else [target,other]
                rendered = list(names.render(f"{family}/{variant}",pair,split,f"{width-1}-to-{width}"))
                for r in rendered:
                    r["question"] = r["messages"][0]["content"] = r["question"].removeprefix(names.HEAD)
                    r.update(boundary_family=family,boundary_variant=variant,boundary_focus=target,
                             counterfactual_group=f"{family}/{r['view']}/{r['comparator']}/{r['slot']}")
                audit_pair(rendered,user_prompt_tag="")
                views[variant] = rendered
            combined = views["short"]+views["long"]
            if any(any(guard.hits(m["content"])) for r in combined for m in r["messages"]):
                continue
            for a,b in zip(views["short"],views["long"]):
                require(a["counterfactual_group"]==b["counterfactual_group"] and
                        b["question"].replace(full,short)==a["question"] and
                        b["answer"].replace(full,short)==a["answer"],"unmatched printed boundary pair")
            require(sum(a["answer"]!=b["answer"] for a,b in zip(views["short"],views["long"]))==12,
                    "expected twelve changes and twelve unrelated-name controls")
            families.append((split,combined))
            used.update(spells)
            counts[width]+=1
        require(counts=={3:budget,4:budget},f"insufficient independent spelling families: {split} {counts}")
        all_names[split]=used
    require(not all_names["train"] & all_names["dev-novel"],"name crossed splits")
    out.parent.mkdir(parents=True,exist_ok=True)
    require(not out.exists(),"output already exists")
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage=Path(tmp)/"source"
        stage.mkdir()
        files={}
        for split in ("train","dev-novel"):
            sequence=[r for tag,rr in families if tag==split for r in rr]
            p=stage/(split+".jsonl")
            with p.open("xb") as f:
                for r in sequence:
                    f.write(expanded.compact(r))
            require(len({r["question"] for r in sequence})==len(sequence),"duplicate native question within split")
            files[p.name]={"families":len(sequence)//48,"pairs":len(sequence)//24,"rows":len(sequence),"sha256":names.sha(p)}
        check = subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck",*files],
                               cwd=stage,capture_output=True,check=True,encoding="utf8")
        receipt=json.loads(check.stdout)
        require(receipt["matched_reserved_names"]==0 and receipt["sources"]=={k:x["sha256"] for k,x in files.items()},
                "sealed-name receipt differs")
        (stage/"reservation-recheck.json").write_text(json.dumps(receipt,indent=2),encoding="utf8")
        details={"schema":"matched-name-end-v1","user_prompt_tag":"","files":files,"seed":SEED,"deployment":False,
                 "source_mixed_pairs_sha256":names.sha(MIX/"pairs.jsonl"),"seed_panels_sha256":original_locks,
                 "opened_depth_names_sha256":names.sha(depths),"opaque_recheck_sha256":names.sha(stage/"reservation-recheck.json"),
                 "generator_sha256":names.sha(Path(__file__)),"protected_complete_spellings":len(common_block),
                 "split_note":"long world reuses already-open or training names from its matching source; short spellings are prefixes with no claimed historical novelty"}
        (stage/"manifest.json").write_text(json.dumps(details,ensure_ascii=False,indent=2),encoding="utf8")
        stage.rename(out)
    print(json.dumps(files))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    build(p.parse_args().out)
