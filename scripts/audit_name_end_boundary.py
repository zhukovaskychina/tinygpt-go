"""Audit complete printed spelling interventions, exact earlier questions and public name exposure."""
from collections import Counter,defaultdict
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from audit_held_name_exposure import NameMatcher
from audit_k_twohop_printed_worlds import parse as parse_k
from seal_name_corpus import DIGITS
from verify_role_expansion import DIAG, ROOT, old_data, public_names, read, records, require, sha

MIX=DIAG/"one-fact-mixed-length-v1"
BOUND=DIAG/"name-end-boundary-v1"
RELEASE=ROOT/"out/name-end-boundary-release-20261202-v1"
SPLITS=("train","dev-novel")
TAILS={"谁较大？":"larger","谁较小？":"smaller","比字左边的名字是谁？":"left","比字右边的名字是谁？":"right"}


def interpret(q):
    m=re.fullmatch(r"([^比。]+)比([^比。]+)([大小])。(.*)",q)
    require(m is not None,"malformed untagged one-fact question")
    left,right,word,tail=m.groups()
    slot=TAILS.get(tail)
    if slot:
        ans={"larger":left if word=="大" else right,"smaller":right if word=="大" else left,
             "left":left,"right":right}[slot]
    else:
        m=re.fullmatch(r"请照抄这个名字：([^。]+)。",tail)
        require(m is not None and m[1] in (left,right),"incorrect printed copy instruction")
        ans=m[1];slot="copy_left" if ans==left else "copy_right"
    return left,right,word,slot,ans


def validate_split(split):
    rows=list(records(BOUND/(split+".jsonl")));families=defaultdict(lambda:defaultdict(list))
    require(len(rows)==len({r["question"] for r in rows})==len({r["id"] for r in rows}),"question or id repeated")
    for r in rows:families[r["boundary_family"]][r["boundary_variant"]].append(r)
    rosters=defaultdict(set);tally=Counter()
    for family,views in families.items():
        cells={};words={}
        for v,rs in views.items():
            require(len(rs)==24,"missing native view")
            joined={}
            for r in rs:
                a,b,comp,task,ans=interpret(r["question"]);pair=set((a,b))
                require(pair==set(r["pair"]) and ans==r["answer"] and comp==r["comparator"] and task==r["slot"] and
                        r["view"]==("ab" if a==r["pair"][0] else "ba") and
                        r["messages"]==[{"role":"user","content":r["question"]},{"role":"assistant","content":"答案："+ans+"。"}],
                        "native text differs from metadata")
                if v in words:require(words[v]==pair,"multiple rosters in a view")
                words[v]=pair
                key=(r["view"],comp,task)
                require(key not in joined,"duplicate comparison/slot")
                joined[key]=r
            cells[v]=joined
        require(cells["short"].keys()==cells["long"].keys(),"view cells differ")
        other,=words["long"]&words["short"];long,=words["long"]-{other};short,=words["short"]-{other}
        require(long[:-1]==short and not (set(other)&set(long)),"spelling change or unrelated partner invalid")
        ns={other,short,long}
        require(not(ns&rosters["all"]),"same identity in two boundary families of one split")
        for role,n in (("short",short),("long",long),("partner",other)):
            rosters[role].add(n);rosters["all"].add(n)
        c=Counter()
        for k,a in cells["short"].items():
            b=cells["long"][k]
            require(a["boundary_focus"]==short and b["boundary_focus"]==long and
                    b["question"].replace(long,short)==a["question"] and a["counterfactual_group"]==b["counterfactual_group"] and
                    b["answer"].replace(long,short)==a["answer"],"non-focal differences")
            inserts=len(b["question"])-len(a["question"]);changed=b["answer"]!=a["answer"]
            require(inserts==1+int(k[2].startswith("copy") and changed),"extra mention discrepancy")
            c["changed" if changed else "stable"]+=1;c["one_occurrence" if inserts==1 else "two_occurrences"]+=1
            c[("copy" if k[2].startswith("copy") else "role" if k[2] in ("larger","smaller") else "position")+
              ("/changed" if changed else "/stable")]+=1
        require((c["changed"],c["stable"],c["one_occurrence"],c["two_occurrences"])==(12,12,20,4),"unbalanced physical intervention")
        tally.update(c);tally["width/"+str(len(long))]+=1
    return rows,rosters,{"rows":len(rows),"families":len(families),"tests":tally}


def name_overlap(a,b):
    # Each direction counts distinct words of a. All words have length at least two.
    idx={s[i:j] for s in b for i in range(len(s)) for j in range(i+2,len(s)+1) if j-i<len(s)}
    return {"whole":len(a&b),"strict_substring_of_reference":len(a&idx),
            "contains_strict_reference":sum(any(s[i:j] in b for i in range(len(s)) for j in range(i+2,len(s)+1)
                                               if j-i<len(s)) for s in a)}


def visible_hits(candidates,path,pattern,matcher):
    # Raw filtering includes escaped JSON. Confirm using decoded message content only.
    cmd=["rg","--no-config","--no-heading","--no-filename","--no-line-number","--color","never",
         "-a","-F","-f",str(pattern),"-e","\\u","--",str(path)]
    hits=set();exact=set()
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        for line in proc.stdout:
            if path.suffix==".txt":
                name=line.decode("utf-8-sig").strip()
                hits.update(matcher.hits(name))
                if name in candidates:exact.add(name)
            else:
                row=json.loads(line)
                for msg in row["messages"]:hits.update(matcher.hits(msg["content"]))
        require(proc.wait() in (0,1),"source search failed")
    return hits,exact


def run(dest):
    pack=RELEASE/"name-boundary.tar.xz";locked=read(RELEASE/"files.json")
    with tarfile.open(pack,"r:xz") as arc:
        archive={m.name:hashlib.sha256(arc.extractfile(m).read()).hexdigest() for m in arc if m.isfile()}
    require({k:v for k,v in archive.items() if k!="files.json"}==locked and
            archive.get("files.json")==sha(RELEASE/"files.json"),"archive or members changed")
    contents={};names={};counts={}
    for s in SPLITS:
        contents[s],names[s],counts[s]=validate_split(s)
        require(sha(BOUND/(s+".jsonl"))==locked[s+".jsonl"],"source differs from transfer packet")
    require(not names["train"]["all"]&names["dev-novel"]["all"],"complete word crossed boundary splits")
    old_sources={f"mixed/{s}":MIX/(s+".jsonl") for s in ("train","dev-known","dev-novel")}
    old_sources.update({"role/"+s:DIAG/"one-fact-name-roles-v2-plain"/(s+".jsonl") for s in ("train","dev-known","dev-novel")})
    extra=ROOT/"out/single-fact-role-expansion-verified-20261202-v1/extracted"
    old_sources.update({"I/expanded-train":extra/"train.jsonl","I/fit":extra/"eval/train.jsonl","I/recombined":extra/"eval/dev-known.jsonl"})
    duplicate={};registered={}
    for tag,file in old_sources.items():
        questions=set();entities=set()
        for r in records(file):questions.add(r["question"]);entities.update(r["pair"])
        duplicate[tag]={}
        for s in SPLITS:
            duplicate[tag][s]={v:sum(r["question"] in questions for r in contents[s] if r["boundary_variant"]==v)
                               for v in ("long","short")}
        registered[tag]=entities
    guarded,source_sha=public_names(old_data()[0])
    for k,roster in guarded.items():registered["protected/"+k]=roster
    for tag in ("v1","v2"):
        file=DIAG/("twohop-paired-structure-k-"+tag)/"open.jsonl"
        registered["K-"+tag+"/opened-multichar"]={n for r in records(file) for n in parse_k(r["question"]).nodes if len(n)>1}
    registered["depth-direction/opened-novel"]=set((ROOT/"out/depth-course-direction-20261202-v1/opened-novel-names.txt").read_text(encoding="utf8").splitlines())
    registered["boundary/train"]=names["train"]["all"];registered["boundary/dev-novel"]=names["dev-novel"]["all"]
    lexical={key:{s:{part:name_overlap(ns,reference) for part,ns in typed.items()} for s,typed in names.items()}
             for key,reference in registered.items()}
    hist=read(MIX/"manifest.json")["historical_inputs_sha256"]
    paths={name:ROOT/name for name in hist}
    for name,fp in paths.items():require(sha(fp)==hist[name],"historical training source changed")
    depth_prior=read(ROOT/"out/depth-course-open-20261202-v1/name-inventory.json")
    for name,receipt in depth_prior["sources"].items():
        fp=ROOT/name;require(sha(fp)==receipt["sha256"],"historical depth source changed");paths[name]=fp
    extras=[MIX/"train.jsonl",BOUND/"train.jsonl",*(DIAG/("twohop-paired-structure-k-"+v)/"train.jsonl" for v in ("v1","v2")),
            *sorted((DIAG/"depth-course-3to9-v2").glob("h*-train.jsonl")),
            *sorted((DIAG/"depth-interior-direction-v1").glob("h*-train.jsonl"))]
    for fp in extras:paths[fp.relative_to(ROOT).as_posix()]=fp
    candidate=names["dev-novel"]["all"];match=NameMatcher(sorted(candidate));history={};per_word=defaultdict(list)
    with TemporaryDirectory() as tmp:
        pattern=Path(tmp)/"names.txt";pattern.write_text("\n".join(sorted(candidate))+"\n",encoding="utf8")
        for key,fp in paths.items():
            hits,exact=visible_hits(candidate,fp,pattern,match)
            history[key]={"file_sha256":sha(fp),"scope":"lexicon" if fp.suffix==".txt" else "per-message text",
                          "literal":{k:len(hits&ns) for k,ns in names["dev-novel"].items()},
                          "complete_lexicon_words":sorted(exact)}
            for n in hits:per_word[n].append(key)
    result={"status":"passed","pack_sha256":sha(pack),"member_sha256":archive,"split_interventions":counts,
            "complete_question_reuse":duplicate,"registered_name_sets":lexical,"historical_open_term_exposure":history,
            "historical_open_term_exposure_by_word":per_word,
            "public_source_receipts":source_sha,"old_surface_source_sha256":{k:sha(p) for k,p in old_sources.items()},
            "source_sha256":sha(Path(__file__)),"opaque_receipt":read(BOUND/"reservation-recheck.json")}
    with dest.open("x",encoding="utf8",newline="\n") as f:json.dump(result,f,indent=2,ensure_ascii=False);f.write("\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.parent.mkdir(parents=True,exist_ok=True);run(a.out)
