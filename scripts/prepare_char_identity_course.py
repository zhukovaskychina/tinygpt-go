"""Generate train-only character/name foundations and two separately labelled open controls."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random

from eval_binding_multihop import sha

ROOT = Path(__file__).resolve().parents[1]
STAGES = ("echo","copy","identity","index")
KINDS = ("edit","prefix","suffix")
ORD = "一二三四"
TAGS = {"echo":"【抽取】","copy":"【抽取】","index":"【抽取】","identity":"【推理】"}


def read_checkpoint_vocab(path):
    # Read only the vocabulary near the beginning of a Go JSON checkpoint.
    decoder = json.JSONDecoder()
    with path.open(encoding="utf-8") as src:
        s = ""
        while len(s) < 8_000_000:
            chunk = src.read(65536)
            if not chunk:
                break
            s += chunk
            if '"vocabulary"' in s:
                try:
                    vocab,_ = decoder.raw_decode(s.split('"vocabulary"',1)[1].split(":",1)[1].lstrip())
                    return set(vocab)
                except (ValueError, IndexError):
                    pass
    raise ValueError("checkpoint vocabulary missing or not near start")


def substrings(n):
    return {n[i:j] for i in range(len(n)) for j in range(i+2,len(n)+1) if (i,j)!=(0,len(n))}


def masks(n):
    return {n[:i]+"*"+n[i+1:] for i in range(len(n))}


class Reserved:
    def __init__(self, dev_names):
        self.exact = set(dev_names)
        self.parts = {s for n in self.exact for s in substrings(n)}
        self.masks = {s for n in self.exact for s in masks(n)}

    def conflicts(self,n):
        return (n in self.exact or n in self.parts or bool(substrings(n) & self.exact)
                or bool(masks(n) & self.masks))


def candidate_pairs(names, needed, rng):
    source = set(names)
    pairs = {k:[] for k in KINDS}
    order = list(names)
    rng.shuffle(order)
    signatures = {}
    for n in order:
        for k, fragment in (("prefix",n[:-1]),("suffix",n[1:])):
            if len(pairs[k]) < needed and len(fragment)>=2 and fragment in source:
                pairs[k].append((fragment,n))
        if len(pairs["edit"]) < needed:
            i = rng.randrange(len(n))
            sig = n[:i]+"*"+n[i+1:]
            other = signatures.get(sig)
            if other is not None:
                pairs["edit"].append((n,other))
                del signatures[sig]
            else:
                signatures[sig] = n
        if all(len(p)>=needed for p in pairs.values()):
            break
    for pool in pairs.values():
        rng.shuffle(pool)
    return pairs


def select_families(pairs, n, reserved):
    selected, used = [], set()
    # Draw in round-robin order; each complete family occurs in only one scene.
    pos = {k:0 for k in KINDS}
    for _ in range(n):
        for kind in KINDS:
            while pos[kind] < len(pairs[kind]):
                a,b = pairs[kind][pos[kind]]
                pos[kind] += 1
                if not ({a,b} & used) and not any(reserved.conflicts(x) for x in (a,b)):
                    selected.append((kind,a,b))
                    used.update((a,b))
                    break
            else:
                raise ValueError(f"too few disjoint {kind} families, selected {len(selected)}")
    return selected


def emit(writers, split, scene, stage, kind, variant, prompt, answer, family, allow=(False,True)):
    for tagged in allow:
        text = (TAGS[stage] if tagged else "") + prompt
        g = f"{split}/{scene}/{stage}"
        row={"id":f"{g}/{variant}/{int(tagged)}","scene":f"{split}/{scene}","group":g,"split":split,
             "stage":stage,"family_kind":kind,"family":list(family),"variant":variant,"tagged":tagged,
             "question":text,"answer":answer,"messages":[{"role":"user","content":text},
                                                        {"role":"assistant","content":f"答案：{answer}。"}]}
        dest=writers[stage] if split=="train" else writers[split]
        dest.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")


def lexical_scene(writers,split,i,kind,a,b,rng):
    scene=f"family-{i:06}"
    if rng.randrange(2):
        a,b=b,a
    def put(stage,v,p,y):
        emit(writers,split,scene,stage,kind,v,p,y,(a,b))
    for key,name in (("a",a),("b",b)):
        put("copy",key,f"请抄写这个名字：{name}。",name)
        pos=rng.randrange(len(name))
        other=rng.choice([j for j,ch in enumerate(name) if ch != name[pos]])
        for v,j in (("first",pos),("changed",other)):
            put("index",f"char-{key}-{v}",f"名字：{name}。请写出第{ORD[j]}个字。",name[j])
    for v,ls in (("ab",(a,b)),("ba",(b,a))):
        for j in (0,1):
            put("index",f"list-{v}-{j}",f"名单：{'、'.join(ls)}。请写出第{ORD[j]}个名字。",ls[j])
    for v,x,y in (("aa",a,a),("ab",a,b),("bb",b,b),("ba",b,a)):
        put("identity",v,f"名字：{x}、{y}。两个名字完全相同吗？","是" if x==y else "否")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--names",type=Path,default=ROOT/"data/train-names.txt")
    ap.add_argument("--checkpoint",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--train-families-per-kind",type=int,default=2048)
    ap.add_argument("--dev-families-per-kind",type=int,default=128)
    ap.add_argument("--dev-characters-per-quartile",type=int,default=64)
    ap.add_argument("--seed",type=int,default=2026120201)
    args=ap.parse_args()
    if min(args.train_families_per_kind,args.dev_families_per_kind,args.dev_characters_per_quartile)<1:
        ap.error("counts must be positive")
    if args.out.exists():
        ap.error("destination exists")
    names=args.names.read_text(encoding="utf-8").splitlines()
    vocab=read_checkpoint_vocab(args.checkpoint)
    if len(set(names))!=len(names) or any(not 2<=len(x)<=4 or not set(x)<=vocab for x in names):
        raise ValueError("unequal names, sizes or checkpoint chars")
    freq=Counter(c for n in names for c in n)
    if any(not "\u3400"<=c<="\u9fff" for c in freq):
        raise ValueError("unexpected source characters for this prompt grammar")
    rng=random.Random(args.seed)
    # Ignore duplicated-character-only names in paired char-index questions.
    # Exclude boilerplate strings as name operands to avoid incidental prompt leakage.
    boilerplate="请抄写这个字请抄写这个名字名字名单请写出第一个字第二个名字两个名字完全相同吗答案抽取推理字表"
    lexical=[n for n in names if len(set(n))>=2 and n not in boilerplate]
    pairs=candidate_pairs(lexical,6*(args.train_families_per_kind+args.dev_families_per_kind),rng)
    dev=select_families(pairs,args.dev_families_per_kind,Reserved(()))
    reservation=Reserved(n for _,a,b in dev for n in (a,b))
    train=select_families(pairs,args.train_families_per_kind,reservation)
    chars=sorted(freq,key=lambda c:(freq[c],c))
    quartiles=[chars[i*len(chars)//4:(i+1)*len(chars)//4] for i in range(4)]
    dev_chars=[c for q in quartiles for c in rng.sample(q,min(args.dev_characters_per_quartile,len(q)))]
    args.out.mkdir(parents=True)
    paths={k:args.out/(f"train-{k}.jsonl" if k in STAGES else f"{k}.jsonl") for k in (*STAGES,"dev","fit")}
    writers={k:p.open("x",encoding="utf-8",newline="\n") for k,p in paths.items()}
    try:
        forbidden_pairs=set()
        for split,alphabet in (("train",chars.copy()),("dev",dev_chars.copy())):
            for _ in range(10000):
                rng.shuffle(alphabet)
                ordered=[(a,alphabet[(j+1)%len(alphabet)]) for j,a in enumerate(alphabet)]
                if not any(p in forbidden_pairs for p in ordered):
                    break
            else:
                raise ValueError("could not make split-independent char contexts")
            forbidden_pairs.update(ordered)
            for i,(a,b) in enumerate(ordered):
                scope = split if split=="train" else "fit"
                scene=f"echo-{i:05d}"
                emit(writers,scope,scene,"echo","one-char","literal",f"请抄写这个字：{a}。",a,(a,))
                for j,target in enumerate((a,b)):
                    emit(writers,split,scene,"echo","one-char",f"context-{j}",
                         f"字表：{a}、{b}。请写出第{ORD[j]}个字。",target,(a,b))
        for split,families in (("train",train),("dev",dev)):
            for i,(k,a,b) in enumerate(families):
                lexical_scene(writers,split,i,k,a,b,rng)
    finally:
        for f in writers.values():
            f.close()
    char_stats={c:{"source_occurrences":freq[c],"source_quartile":k+1,
                   "train_echo_target_rows":6,"dev_echo_target_rows":4 if c in dev_chars else 0}
                for k,q in enumerate(quartiles) for c in q}
    freq_path=args.out/"character-frequencies.json"
    freq_path.write_text(json.dumps(char_stats,ensure_ascii=False,sort_keys=True)+"\n",encoding="utf-8")
    manifest={"schema":"char-identity-course-v1","deployment":False,"seed":args.seed,
              "source_names_sha256":sha(args.names),"vocab_checkpoint_sha256":sha(args.checkpoint),
              "generator_sha256":sha(Path(__file__)),"frequency_sha256":sha(freq_path),"source_characters":len(freq),
              "family_counts":{"train":len(train),"dev":len(dev)},"splits_note":"open dev; fit repeats isolated echo prompts",
              "files":{p.name:{"sha256":sha(p),"rows":sum(1 for _ in p.open(encoding="utf-8"))} for p in paths.values()}}
    (args.out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(manifest,ensure_ascii=False))


if __name__=="__main__":
    main()

