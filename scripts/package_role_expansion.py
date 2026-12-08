"""Freeze and transport role expansion. Score original and matched-composition panels with the frozen V2 scorer."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from itertools import combinations, groupby
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory


PROFILES = ("common","rare","shared-prefix","shared-suffix")
QUERIES = {"left":"比字左边的名字是谁？","right":"比字右边的名字是谁？","larger":"谁较大？","smaller":"谁较小？"}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def compact(row):
    return (json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n").encode()


def write(path, value):
    with path.open("x",encoding="utf8",newline="\n") as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stable(text):
    return hashlib.sha256(("role-expansion-panels-20261202/"+text).encode()).digest()


def render(group,pair,profile):
    for view,order in (("ab",pair),("ba",pair[::-1])):
        left,right = order
        for cmp in ("大","小"):
            high,low = (left,right) if cmp=="大" else (right,left)
            answers = {"copy_left":left,"copy_right":right,"left":left,"right":right,"larger":high,"smaller":low}
            for slot,gold in answers.items():
                tail = QUERIES.get(slot,"请照抄这个名字："+gold+"。")
                prompt = f"{left}比{right}{cmp}。{tail}"
                yield {"id":f"{group}/{view}/{cmp}/{slot}","group":group,"scene":group,"pair":pair,
                       "split":"dev-known","profile":profile,"style":profile,"view":view,"comparator":cmp,"slot":slot,"hops":1,
                       "question":prompt,"answer":gold,"messages":[{"role":"user","content":prompt},
                                                                  {"role":"assistant","content":f"答案：{gold}。"}]}


def make_panels(source, dest):
    from eval_one_fact_name_roles import audit_pair
    from verify_role_expansion import check_profile, old_data, public_names, DIAG, records
    from audit_held_name_exposure import NameMatcher
    old, _ = old_data()
    protected, _ = public_names(old)
    matcher = NameMatcher(sorted(set.union(*protected.values())))
    freq = read(DIAG/"char-identity-course-v1/character-frequencies.json")
    edges = {pair for by_scene in old.values() for pair in by_scene.values()}
    families = defaultdict(list)
    for r in records(source/"scene-pairs.jsonl"):
        families[r["family"]].append(r)
        edges.add(tuple(sorted(r["pair"])))
    per_profile = defaultdict(list)
    for family,rows in families.items():
        per_profile[rows[0]["profile"]].append(family)
    fit = {}
    novel = []
    for profile in PROFILES:
        ordered = sorted(per_profile[profile],key=lambda f:stable("family/"+f))
        for family in ordered[:32]:
            pick = min(families[family],key=lambda r:stable("source/"+r["group"]))
            fit[pick["group"]] = family
        added = 0
        for family in ordered[32:]:
            rows = families[family]
            names = sorted({n for r in rows for n in r["pair"]})
            for pair in sorted(combinations(names,2),key=lambda p:stable("diagonal/"+"/".join(p))):
                if pair in edges:
                    continue
                try:
                    check_profile(profile,*pair,freq)
                except ValueError:
                    continue
                gid = "expanded-new-partner-"+stable("group/"+family).hex()[:20]
                probes = list(render(gid,list(pair),profile))
                audit_pair(probes,"")
                if any(next(iter(matcher.hits(m["content"])),None) is not None for r in probes for m in r["messages"]):
                    continue
                require(set(pair)<=set(names) and all(set(pair)!=set(r["pair"]) for r in rows), "not an untrained diagonal")
                novel.append((family,probes))
                edges.add(pair)
                added += 1
                break
            if added==64:
                break
        require(added==64, "insufficient protected-name-safe unused combinations in "+profile)
    dest.mkdir()
    fit_ids = set()
    split_info = {}
    with (dest/"train.jsonl").open("xb") as out:
        for group,stream in groupby(records(source/"train.jsonl"),lambda r:r["group"]):
            if group in fit:
                rows = list(stream)
                audit_pair(rows,"")
                fit_ids.add(group)
                out.writelines(compact(r) for r in rows)
    require(fit_ids==fit.keys() and len(fit_ids)==128, "training-fit selection incomplete")
    with (dest/"dev-known.jsonl").open("xb") as out:
        for fam,rows in novel:
            out.writelines(compact(r) for r in rows)
    for split,n in (("train",128),("dev-known",256)):
        split_info[split+".jsonl"] = {"pairs":n,"rows":n*24,"sha256":sha(dest/(split+".jsonl"))}
    write(dest/"manifest.json", {"schema":"one-fact-role-expansion-open-panels-v1","user_prompt_tag":"",
          "files":split_info,"train":"fixed actual extension training pairs",
          "dev-known":"previously untrained combinations, each name occurred with two other partners in the training source",
          "per_family_limit":1,"distinct_families_between_panels":True,
          "exposure_definition":"training source membership; optimizer-confirmed exposure requires the selected model's draw trace",
          "fit_group_to_family":fit, "new_group_to_family":{rows[0]["group"]:fam for fam,rows in novel}})


def package(a):
    audit = read(a.audit)
    require(audit["verified"] and audit["checker_sha256"]==sha(Path(__file__).with_name("verify_role_expansion.py")),
            "missing current independent verification")
    for n,v in audit["expanded_file_hashes"].items():
        require(sha(a.source/n)==v,"post-audit input drift: "+n)
    a.out.mkdir(parents=True,exist_ok=False)
    make_panels(a.source,a.out/"eval")
    inputs = {n:a.source/n for n in audit["expanded_file_hashes"]}
    inputs.update({"audit.json":a.audit,"package_role_expansion.py":Path(__file__)})
    inputs.update({"eval/"+p.name:p for p in (a.out/"eval").iterdir()})
    hashes = {k:sha(p) for k,p in sorted(inputs.items())}
    index = {"schema":"expanded-single-fact-delta-v1","deployment":False,"files":hashes,
             "old_v2":audit["original_v2_file_sha256"],"only_new_training_source":"train.jsonl",
             "original_panel":"old V2 train384, dev-known120, dev-novel120","additional_panels":"128 as-trained pairs and 256 unused combinations"}
    lock_path = a.out/"files.json"
    write(lock_path,index)
    members = {**inputs,"files.json":lock_path}
    dst = a.out/"single-fact-roles-expansion-delta-v1.tar.xz"
    with tarfile.open(dst,"x:xz",preset=5,format=tarfile.USTAR_FORMAT) as tar:
        for n,path in sorted(members.items()):
            info = tarfile.TarInfo(n)
            info.size = path.stat().st_size
            with path.open("rb") as f:
                tar.addfile(info,f)
    validated = {}
    with tarfile.open(dst,"r|xz") as tar:
        for member in tar:
            require(member.name in members and member.name not in validated,"unexpected or duplicate archive member")
            validated[member.name] = hashlib.file_digest(tar.extractfile(member),"sha256").hexdigest()
    require(validated=={**hashes,"files.json":sha(lock_path)},"compressed archive readback failed")
    write(a.out/"delivery.json",{"archive":dst.name,"bytes":dst.stat().st_size,"sha256":sha(dst),"files_sha256":sha(lock_path),
                                "new_train_sha256":hashes["train.jsonl"],"additional_eval_manifest_sha256":hashes["eval/manifest.json"],
                                "source_verification_sha256":hashes["audit.json"]})
    print(json.dumps(read(a.out/"delivery.json")))


def validate(a):
    lock = read(a.pack/"files.json")
    require(sha(a.pack/"files.json")==a.lock_sha,"delta lock changed")
    for folder, entries in ((a.pack,lock["files"]),(a.base,lock["old_v2"])):
        for n, expected in entries.items():
            require(sha(folder/n)==expected,"wrong frozen file: "+n)
    return lock


def score(a):
    validate(a)
    require(a.batch_size>0,"invalid batch size")
    a.out.mkdir(parents=True,exist_ok=False)
    scorer = a.base/"eval_one_fact_name_roles.py"
    common = ["--model",a.model,"--tools",a.tools,"--tokens",32,"--device",a.device,"--batch-size",a.batch_size]
    if a.cpu_threads:
        common.extend(["--cpu-threads",a.cpu_threads])
    def run(pack,subdir,splits):
        subprocess.run(list(map(str,[sys.executable,"-u",scorer,"--pack",pack,"--out",a.out/subdir,*common,"--splits",*splits])),check=True)
    if a.panel in ("original","both"):
        run(a.base,"original",("train","dev-known","dev-novel"))
    if a.panel in ("expansion","both"):
        with TemporaryDirectory() as temp:
            staging = Path(temp)
            for n in ("manifest.json","train.jsonl","dev-known.jsonl"):
                shutil.copyfile(a.pack/"eval"/n,staging/n)
            shutil.copyfile(a.base/"persona.json",staging/"persona.json")
            run(staging,"expansion",("train","dev-known"))
    write(a.out/"cohorts.json",{"checkpoint_sha256":sha(a.model),"delta_lock_sha256":a.lock_sha,"panel":a.panel,
          "original/train":"384 original training-source pairs","original/dev-known":"120 original familiar-name development pairs",
          "original/dev-novel":"120 original novel-name development pairs","expansion/train":"128 extension training-source pairs",
          "expansion/dev-known":"256 untrained partner combinations of names from extension training"})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action",required=True)
    make = sub.add_parser("package")
    for key in ("source","audit","out"):
        make.add_argument("--"+key,type=Path,required=True)
    for action in ("preflight","score"):
        cmd = sub.add_parser(action)
        for key in ("pack","base"):
            cmd.add_argument("--"+key,type=Path,required=True)
        cmd.add_argument("--lock-sha",required=True)
        if action=="score":
            for key in ("out","model","tools"):
                cmd.add_argument("--"+key,type=Path,required=True)
            cmd.add_argument("--panel",choices=("original","expansion","both"),default="both")
            cmd.add_argument("--device",choices=("cpu","cuda"),default="cpu")
            cmd.add_argument("--batch-size",type=int,default=32)
            cmd.add_argument("--cpu-threads",type=int,default=0)
    a = p.parse_args()
    if a.action=="package":
        package(a)
    elif a.action=="score":
        score(a)
    else:
        validate(a)
        print("Original and expanded inputs verified.")


if __name__=="__main__":
    main()
