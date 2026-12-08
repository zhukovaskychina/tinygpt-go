"""Parse every rendered prompt and independently check family, counterfactual and charset contracts."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from eval_binding_multihop import sha
from prepare_char_identity_course import read_checkpoint_vocab

CHAR=r"([\u3400-\u9fff])"
NAME=r"([\u3400-\u9fff]{2,4})"
ORD="一二三四"


def decode(text):
    tag = ""
    if text.startswith(("【抽取】","【推理】")):
        tag,text = text[:4],text[4:]
    if m:=re.fullmatch("请抄写这个字："+CHAR+"。",text):
        return "echo","literal",m.groups(),m[1],tag
    if m:=re.fullmatch("字表："+CHAR+"、"+CHAR+"。请写出第([一二])个字。",text):
        return "echo","context",m.groups()[:2],m[1+ORD.index(m[3])],tag
    if m:=re.fullmatch("请抄写这个名字："+NAME+"。",text):
        return "copy","copy",m.groups(),m[1],tag
    if m:=re.fullmatch("名字："+NAME+"、"+NAME+"。两个名字完全相同吗？",text):
        return "identity","identity",m.groups(),"是" if m[1]==m[2] else "否",tag
    if m:=re.fullmatch("名字："+NAME+"。请写出第([一二三四])个字。",text):
        return "index","char-index",(m[1],),m[1][ORD.index(m[2])],tag
    if m:=re.fullmatch("名单："+NAME+"、"+NAME+"。请写出第([一二])个名字。",text):
        return "index","list-index",m.groups()[:2],m[1+ORD.index(m[3])],tag
    raise ValueError(f"unknown prompt {text}")


def check(cond, label):
    if not cond:
        raise ValueError(label)


def family_kind(a,b):
    if len(a)==len(b) and sum(x!=y for x,y in zip(a,b))==1:
        return "edit"
    lo,hi=sorted((a,b),key=len)
    if len(hi)!=len(lo)+1:
        return None
    return "prefix" if hi.startswith(lo) else "suffix" if hi.endswith(lo) else None


def near_collision(train,dev):
    def keys(w):
        return {(len(w),i,w[:i],w[i+1:]) for i in range(len(w))}
    patterns={k for n in dev for k in keys(n)}
    short_in_dev={n[a:b] for n in dev for a in range(len(n)) for b in range(a+2,len(n)+1)}
    for n in train:
        if n in short_in_dev or keys(n)&patterns or any(d in n for d in dev if len(d)<len(n)):
            raise ValueError(f"cross-split lexical neighbor: {n}")


def audit(pack,names_path,checkpoint):
    man=json.loads((pack/"manifest.json").read_text(encoding="utf-8"))
    check(sha(names_path)==man["source_names_sha256"] and sha(checkpoint)==man["vocab_checkpoint_sha256"],"source SHA")
    vocab=read_checkpoint_vocab(checkpoint)
    source=set(names_path.read_text(encoding="utf-8").splitlines())
    frequencies=Counter(ch for n in source for ch in n)
    fp=pack/"character-frequencies.json"
    check(sha(fp)==man["frequency_sha256"],"char stats SHA")
    freq=json.loads(fp.read_text(encoding="utf-8"))
    check({c:v["source_occurrences"] for c,v in freq.items()}==dict(frequencies),"source char counts")
    ordered=sorted(frequencies,key=lambda c:(frequencies[c],c))
    for q in range(4):
        check(all(freq[c]["source_quartile"]==q+1 for c in ordered[q*len(ordered)//4:(q+1)*len(ordered)//4]),
              "source frequency quartiles")
    groups=defaultdict(list)
    names=defaultdict(set)
    scenes=defaultdict(dict)
    prompts=defaultdict(set)
    ids=set()
    echo=defaultdict(Counter)
    lexical_targets=defaultdict(Counter)
    counts=Counter()
    templates=defaultdict(set)
    all_files={"train-echo.jsonl","train-copy.jsonl","train-identity.jsonl","train-index.jsonl","dev.jsonl","fit.jsonl"}
    check(set(man["files"])==all_files,"files")
    for filename,info in man["files"].items():
        path=pack/filename
        check(sha(path)==info["sha256"],filename+" SHA")
        expected_split="train" if filename.startswith("train-") else path.stem
        n=0
        with path.open(encoding="utf-8") as f:
            for line in f:
                r=json.loads(line)
                k,variant,values,gold,tag=decode(r["question"])
                n+=1
                split=r["split"]; scene=r["scene"]; group=r["group"]
                check(split==expected_split and k==r["stage"] and (split!="train" or filename==f"train-{k}.jsonl"),r["id"])
                check(gold==r["answer"] and tag==(("【推理】" if k=="identity" else "【抽取】") if r["tagged"] else ""),r["id"])
                check(r["messages"]==[{"role":"user","content":r["question"]},{"role":"assistant","content":f"答案：{gold}。"}],r["id"])
                check(set(r["question"]+r["messages"][1]["content"])<=vocab,r["id"]+" OOV")
                check(r["question"] not in prompts[split] and r["id"] not in ids,r["id"]+" duplicate prompt/ID")
                prompts[split].add(r["question"]);ids.add(r["id"])
                check(group==f"{scene}/{k}" and scene.startswith(split+"/"),group)
                groups[group].append((r["variant"],r["tagged"],values,gold,variant))
                counts[(split,k)]+=1
                templates[split].add((k,variant,bool(tag)))
                if k=="echo":
                    check(set(values)<=frequencies.keys(),group)
                    echo[split][gold]+=1
                    continue
                family=tuple(r["family"])
                check(len(family)==2 and set(values)<=set(family) and set(family)<=source,r["id"])
                check(family_kind(*family)==r["family_kind"],r["id"]+" near-miss")
                check(scenes[split].setdefault(scene,family)==family,scene)
                names[split].update(values)
                if k!="identity":
                    lexical_targets[(split,k)].update(gold)
        check(n==info["rows"],filename+" rows")
    for split,families in scenes.items():
        unique={n for family in families.values() for n in family}
        check(len(unique)==2*len(families)==2*man["family_counts"][split],split+" family reuse")
    check(prompts["train"].isdisjoint(prompts["dev"]) and prompts["fit"]<=prompts["train"],"prompt overlap/fit controls")
    check(templates["dev"]<=templates["train"],"development templates")
    near_collision(names["train"],names["dev"])
    for gid,items in groups.items():
        stage=gid.rsplit("/",1)[-1]
        coverage=[(variant,tagged) for variant,tagged,_,_,_ in items]
        check(len(set(coverage))==len(coverage),gid+" duplicate case")
        variants={v for v,_ in coverage}
        check(set(coverage)=={(v,t) for v in variants for t in (True,False)},gid+" tagged/plain")
        plain=[(variant,vals,ans,semantic) for variant,tagged,vals,ans,semantic in items if not tagged]
        if stage=="identity":
            check(variants=={"aa","ab","bb","ba"} and len({vals for _,vals,_,_ in plain})==4
                  and Counter(a for _,_,a,_ in plain)=={"是":2,"否":2},gid+" binary quartet")
        elif stage=="copy":
            check(variants=={"a","b"} and len({a for _,_,a,_ in plain})==2,gid+" both names")
        elif stage=="index":
            check(variants=={"char-a-first","char-a-changed","char-b-first","char-b-changed",
                             "list-ab-0","list-ab-1","list-ba-0","list-ba-1"},gid)
            for pair in ("char-a-","char-b-","list-ab-","list-ba-"):
                check(len({ans for v,_,ans,_ in plain if v.startswith(pair)})==2,gid+" index flip")
        elif gid.startswith("fit/"):
            check(variants=={"literal"},gid)
        else:
            wanted={"context-0","context-1"}|({"literal"} if gid.startswith("train/") else set())
            check(variants==wanted and len({a for _,_,a,s in plain if s=="context"})==2,gid)
    for ch in freq:
        check(echo["train"][ch]==freq[ch]["train_echo_target_rows"]==6,ch+" echo balance")
        check(echo["dev"][ch]==freq[ch]["dev_echo_target_rows"],ch+" dev balance")
    qcounts=Counter(freq[c]["source_quartile"] for c in echo["dev"] if echo["dev"][c]>0)
    check(len(qcounts)==4 and max(qcounts.values())-min(qcounts.values())<=1,"dev echo quartile balance")
    return {"verified":True,"counts":{f"{s}/{k}":n for (s,k),n in sorted(counts.items())},
            "multi_names":{s:len(ns) for s,ns in names.items()},"source_characters":len(freq),
            "train_dev_prompt_overlap":0,"lexical_train_dev_equal_substitution_or_substring_neighbors":0,
            "literal_fit_prompts_in_train":len(prompts["fit"]),"uniform_train_echo_targets_per_character":6,
            "dev_target_characters_by_source_quartile":dict(qcounts),
            "train_dev_lexical_scenes":{s:len(d) for s,d in scenes.items()},
            "meanings":"lexical counts below exclude echo and binary labels; tally gold name/char string occurrences",
            "lexical_gold_character_counts":{f"{s}/{k}":dict(c) for (s,k),c in lexical_targets.items()},
            "manifest_sha256":sha(pack/"manifest.json"),"auditor_sha256":sha(Path(__file__))}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pack",type=Path,required=True)
    ap.add_argument("--names",type=Path,required=True)
    ap.add_argument("--checkpoint",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    report=audit(args.pack,args.names,args.checkpoint)
    with args.out.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(report,f,ensure_ascii=False,indent=2);f.write("\n")
    print(json.dumps({k:v for k,v in report.items() if k!="lexical_gold_character_counts"},ensure_ascii=False))


if __name__=="__main__":
    main()

