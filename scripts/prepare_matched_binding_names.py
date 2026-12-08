"""Freeze three name-only views of the existing 100 original training scenes."""
import argparse
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

from audit_binding_curriculum import binding_check
from audit_held_name_exposure import NameMatcher
from prepare_binding_multihop import parse_row
from train_binding_course import Corpus, sample_update

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CUR = DATA / "reasoning-diagnostics/entity-binding-curriculum-v1"
CHAR = DATA / "reasoning-diagnostics/char-identity-course-v1"
TRAIN = [CUR/"train-binding.jsonl", DATA/"reasoning-diagnostics/name-partner-binding-v1/train.jsonl",
         CUR/"train-hops1.jsonl", CUR/"train-hops2.jsonl", DATA/"multihop-six-replay/v1/replay.jsonl"]
ALL_SOURCES = [*TRAIN, DATA/"mixed-7m/v1/train.jsonl", *sorted(CHAR.glob("train-*.jsonl"))]
ORIGINAL = ROOT / "out/mixed-training-fit-frozen-v1/train-binding.jsonl"
PUBLIC = DATA / "reasoning-diagnostics/name-binding-multihop-v1/holdout-pool.jsonl"
NAME = r"[^比大小，：、；。？\s]{2,4}"
FACT = re.compile(rf"({NAME})比({NAME})[大小]。")
SEED = 2026120217


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def iterrows(path):
    with path.open(encoding="utf8") as f:
        yield from map(json.loads, f)


def spans(row):
    """Only complete entity positions in the user prompt, never global replacement."""
    q = row["question"]
    start = len("【抽取】")
    check(q.startswith("【抽取】"), "missing native tag")
    if row["kind"] == "copy":
        m = re.fullmatch(rf"【抽取】(?:请照抄这个名字：|请原样写出名字：)({NAME})。", q)
        return [m.span(1)]
    if row["kind"] == "ordinal":
        m = re.fullmatch(rf"【抽取】名单：({NAME})、({NAME})、({NAME})、({NAME})。请写出第[一二三四]个名字。", q)
        return [m.span(i) for i in range(1,5)]
    positions = []
    while m := FACT.match(q,start):
        positions.extend((m.span(1),m.span(2)))
        start = m.end()
    check(len(positions)==4 and re.fullmatch(r"第[一二]条比较(?:的[左右]边是谁|中，谁更[大小])？",q[start:]), q)
    return positions


def names(row):
    return [row["question"][a:b] for a,b in spans(row)]


def renamed(row, mapping, view):
    q = row["question"]
    chunks = list(q)
    for a,b in spans(row):
        chunks[a:b] = mapping[q[a:b]]
    question = "".join(chunks)
    answer = mapping[row["answer"]]
    target = dict(row, id=f"{row['id']}/{view}", question=question, answer=answer, view=view,
                  slot=row["kind"], style=row["profile"], hops=0, split="opened-diagnostic",
                  messages=[{"role":"user","content":question},{"role":"assistant","content":f"答案：{answer}。"}])
    check(spans(row)==spans(target) and names(target)==[mapping[n] for n in names(row)], "span drift")
    return target


def signature(words):
    codes = {}
    return tuple(tuple(codes.setdefault(ch,len(codes)) for ch in w) for w in words)


def public_names():
    proposed = set()
    for r in iterrows(PUBLIC):
        facts,query,_,_ = parse_row(r)
        proposed.update(query)
        proposed.update(n for pair in facts for n in pair)
    check(len(proposed)==6125,"opened public pool drift")
    for r in iterrows(CHAR/"dev.jsonl"):
        proposed.update(n for n in r["family"] if len(n)>=2)
    return proposed


def training_exposure(candidate):
    matcher = NameMatcher(sorted(candidate))
    seen = set()
    source_stats = {}
    for path in ALL_SOURCES:
        h = hashlib.sha256()
        doc_count = 0
        found = set()
        with path.open("rb") as source:
            for raw in source:
                h.update(raw)
                doc_count += 1
                for message in json.loads(raw)["messages"]:
                    found.update(matcher.hits(message["content"]))
        source_stats[path.relative_to(ROOT).as_posix()] = {
            "sha256":h.hexdigest(),"rows":doc_count,"candidate_name_literal_hits":len(found)}
        seen.update(found)
        print(path.name,doc_count,"public names matched",len(found),flush=True)
    return seen,source_stats


def sampled_binding():
    # The sampler uses only source group membership and row index.
    stub = lambda *_: ([0,1],[False,True])
    sources = [Corpus(p,None,None,stub,2,replay=(k==4)) for k,p in enumerate(TRAIN)]
    draws = Counter()
    rng = random.Random(42)
    totals = [0]*4
    for _ in range(10000):
        batch, used = sample_update(rng,sources[:4],[30,35,15,20],sources[4],120)
        totals = [a+b for a,b in zip(totals,used)]
        draws.update(i for s,i in batch if s is sources[0])
    counts,copies,questions,rosters = Counter(),defaultdict(set),set(),set()
    for i,r in enumerate(iterrows(TRAIN[0])):
        ns = names(r)
        counts.update({n:draws[i] for n in ns})
        questions.add(r["question"])
        if r["kind"]=="copy":
            copies[r["question"].rsplit("：",1)[0]].add(r["answer"])
        if r["kind"]=="ordinal":
            rosters.add(tuple(sorted(ns)))
    return counts,copies,questions,rosters,totals


class Pool:
    def __init__(self,names_):
        self.names = set(names_)
        self.by_length = defaultdict(list)
        self.nested = defaultdict(list)
        for n in sorted(self.names):
            self.by_length[len(n)].append(n)
            for j in range(2,len(n)):
                s = n[:j]
                if s in self.names:
                    self.nested[j,len(n)].append((s,n))
                    self.nested[len(n),j].append((n,s))
        self.initial = defaultdict(list)
        self.final = defaultdict(list)
        for n in sorted(self.names):
            self.initial[len(n),n[0]].append(n)
            self.final[len(n),n[-1]].append(n)

    def sample(self,old,rng,copy_forbid,blocked_rosters,used,mode):
        a,b,*rest = old
        base = self.by_length[len(a)]
        if mode=="full" and (a.startswith(b) or b.startswith(a)):
            pairs = self.nested[len(a),len(b)]
            if not pairs:
                return None
        else:
            pairs = None
        for _ in range(4500):
            if pairs is not None:
                x,y = rng.choice(pairs)
            else:
                x = rng.choice(base)
                if a[0]==b[0]:
                    options = self.initial[len(b),x[0]]
                elif a[-1]==b[-1]:
                    options = self.final[len(b),x[-1]]
                else:
                    options = self.by_length[len(b)]
                if not options:
                    continue
                y = rng.choice(options)
            if x==y or x in copy_forbid or {x,y}&used:
                continue
            if mode=="full" and signature([a,b])!=signature([x,y]):
                continue
            selected=[x,y]
            for length in map(len,rest):
                selected.append(rng.choice(self.by_length[length]))
            if len(set(selected))!=4 or set(selected)&used or tuple(sorted(selected)) in blocked_rosters:
                continue
            if mode=="full" and signature(old)!=signature(selected):
                continue
            return selected
        return None


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    check(not args.out.exists(),"output exists")
    check(digest(ORIGINAL)=="1a3a71daac056d02a75d64f9e20de44f3c19c04d00f087e58d0867ad2072ea61","original selection changed")
    original=list(iterrows(ORIGINAL))
    excluded={n for r in original for n in names(r)}
    declared_train=set((DATA/"train-names.txt").read_text(encoding="utf8").splitlines())
    candidate={n for n in public_names()-declared_train if re.fullmatch(NAME,n)}
    seen,source_stats=training_exposure(candidate)
    counts,copy_forbid,questions,rosters,draw_totals=sampled_binding()
    familiar=Pool({n for n,c in counts.items() if c>0}-excluded)
    novel=Pool(candidate-seen-excluded)
    check(familiar.names<=declared_train and not novel.names&declared_train,"cross-pool entity")
    available={v:p for v,p in (("familiar",familiar),("public_novel",novel))}
    variants=("original",*available)
    used={v:set() for v in available}
    records, maps, scenes = [],[],set()
    rng=random.Random(SEED)
    for group,rows_ in groupby(original,key=lambda r:r["group"]):
        rows=list(rows_)
        old=[rows[0]["answer"],rows[1]["answer"]]
        old += [n for n in names(rows[1]) if n not in old]
        check(len(old)==len(set(old))==4 and group not in scenes,"invalid original scene")
        scenes.add(group)
        copy_prefix=rows[0]["question"].rsplit("：",1)[0]
        result={}
        for mode in ("full","length+boundary"):
            for view,pool in available.items():
                result[view]=pool.sample(old,rng,copy_forbid[copy_prefix],rosters,used[view],mode)
            if all(result.values()):
                break
        check(all(result.values()), f"no length-preserving name set for {group}")
        result["original"]=old
        for view in variants:
            dst=result[view]
            mapping=dict(zip(old,dst,strict=True))
            items=[renamed(r,mapping,view) for r in rows]
            binding_check(items,set(dst))  # separate parser recomputes each target from printed evidence
            if view!="original":
                check(all(r["question"] not in questions for r in items),"renamed prompt found in original training file")
                used[view].update(dst)
            records.extend(items)
        maps.append({"scene":group,"original_profile":rows[0]["profile"],"names_in_role_order":result,
                     "familiar_optimizer_prompt_row_draws_for_name":[counts[n] for n in result["familiar"]],
                     "same_character_equality_pattern":all(signature(old)==signature(result[v]) for v in available),
                     "original_focus_prefix":old[0].startswith(old[1]) or old[1].startswith(old[0]),
                     "renamed_focus_prefix":{v:(result[v][0].startswith(result[v][1]) or result[v][1].startswith(result[v][0])) for v in available}})
    check(len(scenes)==100 and len(records)==1800 and len(used["familiar"])==len(used["public_novel"])==400,"bad counts")
    args.out.mkdir(parents=True)
    def dump(name,content):
        (args.out/name).write_bytes(content.encode("utf8"))
    for name,rows in (("cases.jsonl",records),("mappings.jsonl",maps)):
        dump(name,"".join(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n" for r in rows))
    manifest={"schema":"matched-binding-names-v1","opened":True,"deployment":False,"seed":SEED,"scenes":100,"rows":len(records),
              "views":variants,"original_file_sha256":digest(ORIGINAL),"training_sources":source_stats,
              "public_sources":{p.relative_to(ROOT).as_posix():digest(p) for p in (PUBLIC,CHAR/"dev.jsonl")},
              "source_pool_sha256":digest(DATA/"train-names.txt"),"available_public_novel_names":len(novel.names),
              "familiar_complete_names_drawn_in_A":400,"A_10000_reconstructed_new_row_totals":draw_totals,
              "original_or_renamed_name_pool_intersection":0,"matched_full_character_geometry_scenes":sum(r["same_character_equality_pattern"] for r in maps),
              "matched_prompt_lengths_rows":1200,"new_prompts_present_in_original_binding_training":0,
              "case_sha256":digest(args.out/"cases.jsonl"),"mappings_sha256":digest(args.out/"mappings.jsonl"),
              "generator_sha256":digest(Path(__file__)),"parser_sha256":digest(Path(__file__).with_name("audit_binding_curriculum.py"))}
    dump("manifest.json",json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in manifest.items() if k in ("scenes","rows","case_sha256","matched_full_character_geometry_scenes","A_10000_reconstructed_new_row_totals")}),flush=True)


if __name__=="__main__":
    main()
