"""Lock one selected checkpoint to the sealed pack, run both complete arms and score."""
import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from seal_name_corpus import DEST, DIGITS, NameMatcher, sha, screen


def proportions(successes, n):
    p, z = successes / n, 1.959963984540054
    mid = (p + z*z/(2*n)) / (1 + z*z/n)
    half = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / (1 + z*z/n)
    return {"correct":successes,"scenes":n,"rate":p,"wilson95":[max(0., mid-half), min(1., mid+half)]}


def recheck_reserved(names, paths):
    if shutil.which("rg"):
        return screen(names, paths)
    matcher, found = NameMatcher(names), set()
    for p in paths:
        with p.open("rb") as fh:
            for line in fh:
                if b"\\u" in line:
                    line=DIGITS.sub(lambda m: chr(int(m[1],16)).encode("utf-8", "surrogatepass"),line)
                found.update(matcher.hits(line.decode("utf-8","replace")))
    return found


def check_alternate_familiar(archive, lineage):
    # A different legitimate training mixture can also establish familiarity.
    # Machine-check actual messages, not labels/metadata outside the dialogue.
    from freeze_multihop_acceptance import parse
    required=set()
    with zipfile.ZipFile(archive) as z, z.open("familiar.jsonl") as src:
        for line in src:
            facts, query, _, _ = parse(json.loads(line))
            required.update(query)
            required.update(n for a,b,_ in facts for n in (a,b))
    matcher, found=NameMatcher(required),set()
    for p in lineage:
        if p.suffix.lower()!=".jsonl":
            continue
        with p.open(encoding="utf-8-sig") as fh:
            for line in fh:
                row=json.loads(line)
                for m in row.get("messages",[]):
                    found.update(matcher.hits(m["content"]))
        if required<=found:
            return
    raise ValueError(f"familiar-name control lacks verified training-text exposure for {len(required-found)} names")


def grade(path, cases):
    with path.open(encoding="utf-8") as fh:
        rows = [json.loads(x) for x in fh]
    by_group = defaultdict(dict)
    checked = set()
    for r in rows:
        k=r["id"]
        if k not in cases or k in checked or any(r[key]!=cases[k][key] for key in ("question","answer","slot","group","style","view","hops")):
            raise ValueError("predictions do not match sealed cases")
        checked.add(k)
        by_group[r["group"]][r["view"],r["slot"]]=r
    if checked != cases.keys():
        raise ValueError("missing sealed predictions")
    buckets=defaultdict(list)
    for members in by_group.values():
        r=next(iter(members.values()))
        h,style=r["hops"],r["style"]
        keyset=[f"depth/{h}",f"cell/{h}/{style}",f"{'primary' if h<=6 else 'ood'}/style/{style}"]
        for key in keyset:
            buckets[key].append(members)
    result={}
    for key,groups in sorted(buckets.items()):
        counts=Counter()
        ces=[]
        token_ces=[]
        stops=Counter()
        formatted=total=0
        for grp in groups:
            def ok(*slots):
                return all(grp[view,slot]["correct"] for view in ("base","rename") for slot in slots)
            for slot in ("yes","no","unknown","flip","copy","subject","object"):
                counts[slot]+=ok(slot)
            counts["all3_both_views"]+=ok("yes","no","unknown")
            counts["flip_pair_both_views"]+=ok("yes","flip")
            counts["all_name_roles_both_views"]+=ok("copy","subject","object")
            counts["all14"]+=all(v["correct"] for v in grp.values())
            for r in grp.values():
                if r["three_class_ce"] is not None:
                    ces.append(r["three_class_ce"])
                token_ces.extend(r["answer_token_ce"])
                stops[r["finish_reason"]]+=1
                formatted+=r["format_ok"] and r["finish_reason"] in ("eos","newline")
                total+=1
        result[key]={"group_metrics":{m:proportions(v,len(groups)) for m,v in counts.items()},
                     "strict_format_and_stop":formatted/total,"stop_histogram":stops,"rows":total,
                     "conditional_three_label_ce":sum(ces)/len(ces),"answer_token_ce":sum(token_ces)/len(token_ces)}
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pack-dir",type=Path,default=DEST)
    ap.add_argument("--model",required=True,type=Path)
    ap.add_argument("--candidate-sha256",required=True,help="preselected development winner")
    ap.add_argument("--persona",required=True,type=Path)
    ap.add_argument("--lineage",required=True,type=Path,nargs="+",help="all actual training files in checkpoint lineage, including base-model training; use mounted or byte-identical files")
    ap.add_argument("--tools",type=Path,default=Path(__file__).resolve().parents[1]/"tools")
    ap.add_argument("--device",default="cuda")
    ap.add_argument("--batch-size",default=32,type=int)
    args=ap.parse_args()
    d=args.pack_dir
    manifest=json.loads((d/"manifest.json").read_text(encoding="utf-8"))
    exposure=json.loads((d/"exposure-summary.json").read_text(encoding="utf-8"))
    if sha(d/"exposure-summary.json")!=manifest["exposure_summary_sha256"] or sha(d/"exposure-sources.json")!=exposure["source_manifest_sha256"] or sha(d/"name-families.json")!=exposure["families_sha256"]:
        raise ValueError("changed exposure freeze")
    registered=set(json.loads((d/"exposure-sources.json").read_text(encoding="utf-8")).values())
    lineage={str(p):sha(p) for p in [*args.lineage,args.persona]}
    extra=[p for p in [*args.lineage,args.persona] if lineage[str(p)] not in registered]
    if extra:
        names={n for family in json.loads((d/"name-families.json").read_text(encoding="utf-8")) for n in family}
        if recheck_reserved(names,extra):
            raise ValueError("new training/persona text contains a reserved name; final pack is ineligible")
    archive=d/"sealed-cases.zip"
    if sha(archive)!=manifest["zip_sha256"] or sha(args.model)!=args.candidate_sha256.lower():
        raise ValueError("archive or preselected candidate SHA256 mismatch")
    if manifest["known_source_sha256"] not in lineage.values():
        check_alternate_familiar(archive,args.lineage)
    out=d/"one-shot-results"
    out.mkdir(exist_ok=True)
    script=Path(__file__).with_name("eval_binding_multihop.py")
    policy={"candidate_sha256":args.candidate_sha256.lower(),"manifest_sha256":sha(d/"manifest.json"),
            "archive_sha256":sha(archive),"persona_sha256":sha(args.persona),"lineage":sorted(lineage.values()),
            "grader_sha256":sha(Path(__file__)),"evaluator_sha256":sha(script),"device":args.device,
            "batch_size":args.batch_size,"tokens":32,"torch_gpt_sha256":sha(args.tools/"torch_gpt.py"),
            "torch_train_sha256":sha(args.tools/"torch_train.py")}
    lockfile=out/"selected-before-open.json"
    if lockfile.exists():
        locked=json.loads(lockfile.read_text(encoding="utf-8"))
        if locked["policy"]!=policy:
            raise ValueError("pack has already been assigned to a different candidate or evaluation policy")
    else:
        with lockfile.open("x",encoding="utf-8") as lock:
            json.dump({"locked_at":datetime.now().astimezone().isoformat(),"policy":policy},lock,indent=2)
    results={}
    with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory() as temp:
        for arm in ("familiar","novel"):
            blob=z.read(arm+".jsonl")
            if hashlib.sha256(blob).hexdigest()!=manifest["cases"][arm]["sha256"]:
                raise ValueError("sealed arm hash mismatch")
            cases={r["id"]:r for r in map(json.loads,blob.splitlines())}
            if len(cases)!=manifest["cases"][arm]["rows"]:
                raise ValueError("sealed arm rows or id coverage")
            f=Path(temp)/(arm+".jsonl")
            f.write_bytes(blob)
            # Preserve interrupted attempts. Same locked candidate and policy only.
            previous=sorted((out/arm).glob("attempt-*"))
            ready=next((p for p in previous if (p/"summary.json").exists()),None)
            if ready is None:
                ready=out/arm/f"attempt-{len(previous)+1:03d}"
                ready.parent.mkdir(exist_ok=True)
                subprocess.run([sys.executable,"-u",str(script),"--model",str(args.model),"--persona",str(args.persona),
                                "--cases",str(f),"--out",str(ready),"--tools",str(args.tools),"--pack","binding",
                                "--device",args.device,"--batch-size",str(args.batch_size),"--tokens","32"],check=True)
            meta=json.loads((ready/"inputs.json").read_text(encoding="utf-8"))
            s=json.loads((ready/"summary.json").read_text(encoding="utf-8"))
            files=meta["sha256"]
            if (files["model"]!=policy["candidate_sha256"] or files["cases"]!=manifest["cases"][arm]["sha256"]
                or files["persona"]!=policy["persona_sha256"] or files["script"]!=policy["evaluator_sha256"]
                or files["torch_gpt"]!=policy["torch_gpt_sha256"] or files["torch_train"]!=policy["torch_train_sha256"]
                or sha(ready/"raw.jsonl")!=s["raw_sha256"]):
                raise ValueError("prediction provenance mismatch")
            results[arm]=grade(ready/"raw.jsonl",cases)
    gate=manifest["gate"]
    required=[*(f"depth/{h}" for h in gate["primary_depths"]),
              *(f"primary/style/{s}" for s in gate["strata"])]
    failures=[]
    for key in required:
        for arm,buckets in results.items():
            if buckets[key]["strict_format_and_stop"]+1e-12<gate["minimum_strict_format_and_stop"]:
                failures.append([key,arm,"strict_format_and_stop"])
        for metric in gate["required_pass_metrics"]:
            rates={arm:b[key]["group_metrics"][metric]["rate"] for arm,b in results.items()}
            failures.extend([key,arm,metric] for arm,val in rates.items() if val+1e-12<gate["minimum_rate"])
            if rates["familiar"]-rates["novel"]>gate["maximum_familiar_minus_novel"]+1e-12:
                failures.append([key,"familiar_minus_novel",metric])
    report={"primary_pass":not failures,"failed_gates":failures,"results":results,
            "ood_depths_report_only":gate["extrapolation_depths"],"policy":policy}
    target=out/"acceptance.json"
    raw=json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+"\n"
    if target.exists():
        if target.read_text(encoding="utf-8")!=raw:
            raise ValueError("existing final report changed")
    else:
        with target.open("x",encoding="utf-8") as fh:
            fh.write(raw)
    print(json.dumps({"primary_pass":not failures,"failed_gate_count":len(failures)}))


if __name__=="__main__":
    main()
