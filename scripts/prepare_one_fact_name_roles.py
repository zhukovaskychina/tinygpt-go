"""Build a small fully crossed name-valued single-fact fit course with differential role controls."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import random
import re
import subprocess
import sys

from audit_held_name_exposure import NameMatcher
from prepare_char_identity_course import read_checkpoint_vocab
from prepare_matched_binding_names import ALL_SOURCES


ROOT=Path(__file__).resolve().parents[1];D=ROOT/"data";DIAG=D/"reasoning-diagnostics"
NAME_SET=ROOT/"out/open-rewire-source-audit-20261202-v1/names.json"
FREQ=DIAG/"char-identity-course-v1/character-frequencies.json"
BRIDGE=DIAG/"entity-bridge-course-v2"
HIST=[*ALL_SOURCES,D/"multihop-six-replay/v2-public-info-proof/replay.jsonl",D/"multihop-six-replay/tool-supplement-v1/supplement.jsonl",
      *(BRIDGE/f"train-{s}.jsonl" for s in ("one","two","distractor","broken"))]
FACETS=("copy_left","copy_right","left","right","larger","smaller")
PROFILES=("common","rare","shared-prefix","shared-suffix")
PROMPT={"left":"比字左边的名字是谁？","right":"比字右边的名字是谁？","larger":"谁较大？","smaller":"谁较小？"}
HEAD="【抽取】"
COPY="请照抄这个名字："
SEED=202612021579


def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def substr(n):
    return {n[i:j] for i in range(len(n)) for j in range(i+2,len(n)+1)}


def valid_name(n,freq,vocab):
    return (2<=len(n)<=4 and all(c in vocab and c in freq for c in n) and
            not set(n)&set("比大小较？。") and not any(n in t for t in [HEAD,COPY,*PROMPT.values()]))


class Selection:
    def __init__(self,rng,freq):
        self.rng=rng;self.freq=freq;self.names=set();self.parts=set()

    def collect(self,source,n):
        available=sorted(source);self.rng.shuffle(available)
        options={}
        for profile in ("shared-prefix","shared-suffix"):
            buckets=defaultdict(list)
            for name in available:
                key=name[:-1] if profile=="shared-prefix" else name[1:]
                buckets[(len(name),key)].append(name)
            pairs=[]
            for siblings in buckets.values():
                if len(siblings)<2:continue
                # Draw several distinct pairings per collision bucket, avoiding a quadratic candidate table.
                for _ in range(3):
                    self.rng.shuffle(siblings);pairs.extend(zip(siblings[::2],siblings[1::2]))
            self.rng.shuffle(pairs);options[profile]=pairs
        for profile in ("rare","common"):
            names=[s for s in available if (all(self.freq[c]["source_quartile"]>=3 for c in s) if profile=="common"
                                            else any(self.freq[c]["source_quartile"]==1 for c in s))]
            pairs=[]
            for _ in range(5):
                self.rng.shuffle(names)
                pairs.extend((a,b) for a,b in zip(names[::2],names[1::2]) if not set(a)&set(b))
            self.rng.shuffle(pairs);options[profile]=pairs
        records=[]
        for j in range(n):
            profile=PROFILES[j%4]
            while options[profile]:
                a,b=options[profile].pop()
                if a==b or a in b or b in a:continue
                if any(x in self.parts or substr(x)&self.names for x in (a,b)):continue
                if self.rng.randrange(2):a,b=b,a
                self.names.update([a,b]);self.parts.update(substr(a)|substr(b))
                records.append((profile,a,b));break
            else:raise ValueError(f"insufficient independent pairs for {profile}, requested {n}")
        return records


def scan(proposed,novel):
    lookup={n:idx for idx,(_,a,b) in enumerate(proposed) for n in (a,b)}
    novel_names={n for _,a,b in novel for n in (a,b)};matcher=NameMatcher(sorted(set(lookup)|novel_names))
    cooccur=set();seen_novel=set();locks={}
    expected=json.loads(NAME_SET.read_bytes())["sources"]
    bridge=json.loads((BRIDGE/"manifest.json").read_bytes())["files"]
    for path in HIST:
        h=hashlib.sha256();rows=0;witness=set();seen=set()
        with path.open("rb") as f:
            for line in f:
                h.update(line);rows+=1
                names=set()
                for msg in json.loads(line)["messages"]:names.update(matcher.hits(msg["content"]))
                seen.update(names&novel_names)
                paired=Counter(lookup[n] for n in names if n in lookup)
                witness.update(i for i,c in paired.items() if c==2)
        rel=path.relative_to(ROOT).as_posix()
        original=(bridge[path.name] if path.parent==BRIDGE else next(v for k,v in expected.items() if k.replace("\\","/")==rel))
        if h.hexdigest()!=original["sha256"]:raise ValueError("historical input changed "+rel)
        cooccur.update(witness);seen_novel.update(seen)
        locks[rel]={"sha256":h.hexdigest(),"rows":rows,"rejected_pair_hits":len(witness),"public_literal_names_hit":len(seen)}
        print("screened",path,rows,flush=True)
    return cooccur,seen_novel,locks


def render(gid,pair,split,profile):
    for order in ("ab","ba"):
        l,r=pair if order=="ab" else pair[::-1]
        for comp in ("大","小"):
            fact=l+"比"+r+comp+"。"
            larger,smaller=(l,r) if comp=="大" else (r,l)
            gold=dict(copy_left=l,copy_right=r,left=l,right=r,larger=larger,smaller=smaller)
            for facet in FACETS:
                suffix=COPY+gold[facet]+"。" if facet.startswith("copy_") else PROMPT[facet]
                q=HEAD+fact+suffix;ans=gold[facet]
                yield {"id":f"{gid}/{order}/{comp}/{facet}","group":gid,"scene":gid,"pair":pair,"split":split,
                       "profile":profile,"view":order,"comparator":comp,"slot":facet,"style":profile,"hops":1,
                       "question":q,"answer":ans,"messages":[{"role":"user","content":q},{"role":"assistant","content":"答案："+ans+"。"}]}


def verify(rs):
    if len(rs)!=24:raise ValueError("expected 24 records in a crossed name pair")
    names=rs[0]["pair"];cells={}
    fl={k:v for k,v in PROMPT.items()}
    for r in rs:
        if r["pair"]!=names or r["group"]!=rs[0]["group"]:raise ValueError("mixed group")
        q=r["question"];m=re.fullmatch(r"【抽取】([^比。]+)比([^比。]+)(大|小)。(.+)",q)
        if not m:raise ValueError("malformed printed fact")
        left,right,cmp,suffix=m.groups()
        role=r["slot"];order="ab" if [left,right]==list(names) else "ba" if [right,left]==list(names) else None
        expected={"left":left,"right":right,"larger":left if cmp=="大" else right,"smaller":right if cmp=="大" else left,
                  "copy_left":left,"copy_right":right}[role]
        if (r["view"]!=order or r["comparator"]!=cmp or r["answer"]!=expected or
            suffix!=(COPY+expected+"。" if role.startswith("copy_") else fl[role]) or
            r["messages"]!=[{"role":"user","content":q},{"role":"assistant","content":"答案："+expected+"。"}]):
            raise ValueError("wrong rendered row or target")
        key=(order,cmp,role)
        if key in cells:raise ValueError("duplicate cell")
        cells[key]=r
    if len(cells)!=24 or any(sum(r["answer"]==n for r in rs)!=12 for n in names):raise ValueError("unbalanced answers")
    for order in ("ab","ba"):
        other="ab" if order=="ba" else "ba"
        for cmp in ("大","小"):
            flip="小" if cmp=="大" else "大"
            for role in ("larger","smaller"):
                x,y,e=[cells[k] for k in ((order,cmp,role),(order,flip,role),(other,flip,role))]
                if (sum(a!=b for a,b in zip(x["question"],y["question"],strict=True))!=1 or
                        x["answer"]==y["answer"] or x["answer"]!=e["answer"]):raise ValueError("invalid counterfactual")
    return cells


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--train-pairs",type=int,default=384);p.add_argument("--dev-pairs",type=int,default=120)
    p.add_argument("--seed",type=int,default=SEED);p.add_argument("--checkpoint",type=Path,default=ROOT/"out/elementary-20m/run1-full.json")
    args=p.parse_args()
    if args.out.exists() or min(args.train_pairs,args.dev_pairs)<4:raise ValueError("new output and at least 4 pairs per split required")
    names=json.loads(NAME_SET.read_bytes());freq=json.loads(FREQ.read_bytes());vocab=read_checkpoint_vocab(args.checkpoint)
    if sha(NAME_SET)!="286dec065f59cd7072119e5b5364092c137cc327b6ad7051d23210e26f5b2a6f" or sha(FREQ)!="46b9092a190700d0fd156ef0633098829a8feb4e9d819fa3e26e409099a23b00":
        raise ValueError("source names or character frequency registry changed")
    rng=random.Random(args.seed);pick=Selection(rng,freq)
    fam={n for n in names["familiar"] if valid_name(n,freq,vocab)};nov={n for n in names["public_novel"] if valid_name(n,freq,vocab)}
    # Reserve extras to discard any historical co-occurrence without inspecting result outputs.
    known=pick.collect(fam,args.dev_pairs+max(40,args.dev_pairs//2))
    public=pick.collect(nov,args.dev_pairs+max(40,args.dev_pairs//2))
    train=pick.collect(fam,args.train_pairs)
    blocked,seen,locks=scan(known,public)
    def take(rows):
        quota=Counter(PROFILES[j%4] for j in range(args.dev_pairs));picked=[]
        for t in rows:
            if quota[t[0]]:picked.append(t);quota[t[0]]-=1
        if len(picked)!=args.dev_pairs:raise ValueError("not enough clean balanced candidates; increase the reserve")
        return picked
    dev=take([v for i,v in enumerate(known) if i not in blocked])
    novel=take([v for v in public if not set(v[1:])&seen])
    args.out.mkdir(parents=True,exist_ok=False)
    files={};profile_info={}
    for split,src in (("train",train),("dev-known",dev),("dev-novel",novel)):
        path=args.out/(split+".jsonl");stats=Counter()
        with path.open("xb") as f:
            for i,(prof,a,b) in enumerate(src):
                gid=f"{split}-{i:05d}";rs=list(render(gid,[a,b],split,prof));verify(rs)
                for r in rs:
                    if any(c not in vocab for m in r["messages"] for c in m["content"]):raise ValueError("OOV dialogue")
                    f.write((json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n").encode())
                stats[prof]+=1
        files[path.name]={"sha256":sha(path),"pairs":len(src),"rows":24*len(src)};profile_info[split]=dict(stats)
    trainfile=args.out/"train.jsonl"
    proc=subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck",str(trainfile)],check=True,capture_output=True,text=True,encoding="utf-8")
    seal=json.loads(proc.stdout)
    if seal["matched_reserved_names"] or list(seal["sources"].values())!=[sha(trainfile)]:raise ValueError("anonymous reservation check failed")
    (args.out/"reservation-recheck.json").write_bytes((json.dumps(seal,indent=2)+"\n").encode())
    manifest={"schema":"one-fact-name-roles-v1","opened":True,"deployment":False,"seed":args.seed,"files":files,
              "profiles":profile_info,"name_registry_sha256":sha(NAME_SET),"name_frequency_sha256":sha(FREQ),
              "ordinary_checkpoint_sha256":sha(args.checkpoint),"generator_sha256":sha(Path(__file__)),
              "historical_cooccurrence_unit":"all visible user/assistant turns in one source trajectory",
              "candidate_pairs_rejected_as_historical_cooccurrences":len(blocked),"candidate_public_names_found":len(seen),
              "eligible_public_names_absent_from_all_listed_training_sources":all(not set(v[1:])&seen for v in novel),
              "historical_training_sources":locks,"reservation_aggregate_sha256":sha(args.out/"reservation-recheck.json")}
    (args.out/"manifest.json").write_bytes((json.dumps(manifest,ensure_ascii=False,indent=2)+"\n").encode())
    print(json.dumps(files),flush=True)


if __name__=="__main__":main()
