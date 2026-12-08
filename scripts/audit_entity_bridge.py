"""Recover evidence spans, graph and answers from Chinese text independently of the generator."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from itertools import groupby
from pathlib import Path

ORD="一二三四五六七八"
UNKNOWN="无法确定"
FACT=re.compile(r"([^比。]+)比([^比。]+)([大小])。")
PREFIX=re.compile(r"(?:【(?:抽取|推理)】)?只按题中的比较回答，不能确定就答无法确定。名单：([^。]+)。")


def require(ok,why):
    if not ok:
        raise ValueError(why)


@dataclass
class Parsed:
    gold:str
    family:str
    spans:list
    gold_spans:list
    roster:tuple
    facts:tuple       # canonical larger → smaller, preserving printed order
    surface:tuple    # actual left, right, sign
    reach:set
    query:str
    anchors:tuple


@lru_cache(maxsize=512)
def graph(evidence):
    header=PREFIX.match(evidence)
    roster=tuple(header[1].split("、"))
    require(len(roster)==len(set(roster)),"duplicate roster")
    pos=header.end()
    spans,edges,surface=[],[],[]
    while m:=FACT.match(evidence,pos):
        left,right,sign=m.groups()
        require(left!=right and {left,right}<=set(roster),"undeclared fact endpoint")
        surface.append((left,right,sign))
        edges.append((left,right) if sign=="大" else (right,left))
        spans.extend((m.span(1),m.span(2)))
        pos=m.end()
    require(pos==len(evidence) and len(edges)==len(set(edges)) and edges,"invalid evidence")
    # Warshall closure and separate length-two enumeration, neither uses labels or metadata.
    reach=set(edges)
    for k in roster:
        reach.update((a,b) for a in roster for b in roster if (a,k) in reach and (k,b) in reach)
    require(not any((n,n) in reach for n in roster),"cyclic evidence")
    return roster,tuple(edges),tuple(surface),tuple(spans),reach


def inspect_question(question):
    h=PREFIX.match(question)
    require(h is not None,"unrecognized prefix")
    # Every fact ends with 。 whereas some questions end in ？ or 。.
    pos=h.end()
    while m:=FACT.match(question,pos):
        pos=m.end()
    query=question[pos:]
    roster,edges,surface,positions,reach=graph(question[:pos])
    spans=list(positions)
    anchors=()
    def one(values):
        vals=set(values)
        return next(iter(vals)) if len(vals)==1 else UNKNOWN
    def ordinal(x):
        return ORD.index(x)
    if m:=re.fullmatch(r"(?:请照抄名字：(.+)。|请原样写出(.+)这个名字。)",query):
        k=1 if m[1] else 2
        family,gold="copy",m[k]
        a,b=m.span(k)
        spans.append((pos+a,pos+b))
    elif m:=re.fullmatch(r"第([一二三四五六七八])条比较(?:的([左右])边是谁|里，比字([前后])面是谁)？",query):
        left=(m[2] or m[3]) in ("左","前")
        family,gold=("subject" if left else "object"),surface[ordinal(m[1])][0 if left else 1]
    elif m:=re.fullmatch(r"(?:谁直接比(.+)([大小])|直接比(.+)([大小])的对象是谁)？",query):
        anchor,op=(m[1],m[2]) if m[1] else (m[3],m[4])
        up=op=="大"
        gold=one(hi if up else lo for hi,lo in edges if (lo if up else hi)==anchor)
        family="direct_"+("up" if up else "down")
        anchors=(anchor,)
    elif m:=re.fullmatch(r"(?:第(.)条和第(.)条比较共同提到谁|哪一个名字同时出现在第(.)条和第(.)条比较中)？",query):
        i,j=(m[1],m[2]) if m[1] else (m[3],m[4])
        family,gold="middle",one(set(edges[ordinal(i)])&set(edges[ordinal(j)]))
    elif m:=re.fullmatch(r"(?:只看第(.)条，与(.+)比较的是谁|在第(.)条中，(.+)与谁比较)？",query):
        i,anchor=(m[1],m[2]) if m[1] else (m[3],m[4])
        pair=set(edges[ordinal(i)])
        require(anchor in pair,"wrong local partner anchor")
        family,gold="local_partner",one(pair-{anchor})
    elif m:=re.fullmatch(r"(?:从(.+)出发，连续两次找直接比它([大小])的对象，最后是谁|先找直接比(.+)([大小])的对象，再找直接比那个对象([大小])的对象，最后得到谁)？",query):
        anchor,op=(m[1],m[2]) if m[1] else (m[3],m[4])
        require(not m[5] or m[5]==op,"inconsistent two-hop query")
        up=op=="大"
        pairs=[(b,a) if up else (a,b) for a,b in edges]
        gold=one(d for a,b in pairs for c,d in pairs if a==anchor and b==c)
        family="twohop_"+("up" if up else "down")
        anchors=(anchor,)
    elif m:=re.fullmatch(r"(由这些比较可知，|根据上面的事实，)?([^比]+)比([^比]+)([大小])吗？",query):
        x,y=m[2],m[3]
        require(x!=y and {x,y}<=set(roster),"bad query anchors")
        if m[4]=="小":
            x,y=y,x
        gold="是" if (x,y) in reach else "否" if (y,x) in reach else UNKNOWN
        family="probe" if m[1]=="由这些比较可知，" else "label"
        anchors=(m[2],m[3])
    else:
        raise ValueError(f"unrecognized printed question: {query}")
    gold_spans=[] if family in ("probe","label") or gold==UNKNOWN else [(a,b) for a,b in spans if question[a:b]==gold]
    require(gold in ("是","否",UNKNOWN) or (gold in roster and gold_spans),"gold evidence missing")
    return Parsed(gold,family,spans,gold_spans,roster,edges,surface,reach,query,anchors)


def degree(nodes,edges):
    return {n:(sum(a==n for a,b in edges),sum(b==n for a,b in edges)) for n in nodes}


def audit_scene(rows):
    by=defaultdict(dict)
    contrast=defaultdict(list)
    for r in rows:
        p=inspect_question(r["question"])
        require(p.gold==r["answer"] and r["messages"]==[{"role":"user","content":r["question"]},
                {"role":"assistant","content":f"答案：{p.gold}。"}],"gold/message disagrees with independent graph")
        expected="copy" if r["facet"].startswith("copy_") else "probe" if r["facet"].startswith("probe_") else "label" if r["facet"] in ("yes","no","unknown") else r["facet"]
        require(expected==p.family and r["facet"] not in by[r["view"]],"facet mismatch or duplicate")
        require([list(x) for x in p.spans]==r["evidence_name_spans"] and [list(x) for x in p.gold_spans]==r["gold_name_spans"],"wrong evidence spans")
        by[r["view"]][r["facet"]]=p
        contrast[r["counterfactual_group"]].append(p.gold)
    require(all(2<=len(a)<=3 and len(set(a))==len(a) for a in contrast.values()),"contrast group draws equal gold")
    stage=rows[0]["stage"]
    require(set(by)==({"base","rename","rewrite","counter","sham"} if stage=="broken" else {"base","rename","rewrite","counter"}),"missing variant")
    base=by["base"]["yes"]
    for view,fields in by.items():
        yes,no,unk=(fields[k] for k in ("yes","no","unknown"))
        require(yes.gold=="是" and no.gold=="否" and unk.gold==UNKNOWN and yes.anchors==no.anchors[::-1],"unbalanced triad")
        require(all(p.roster==yes.roster and p.surface==yes.surface for p in fields.values()),"triad/evidence drift")
        require(yes.roster==base.roster or view=="rename","changed unrequested names")
        if view=="rename":
            translate=dict(zip(base.roster,yes.roster,strict=True))
            require(not set(base.roster)&set(yes.roster) and tuple((translate[x],translate[y],s) for x,y,s in base.surface)==yes.surface,"rename is not bijective")
            require(all(p.gold==translate.get(by["base"][k].gold,by["base"][k].gold) for k,p in fields.items()),"rename broke gold correspondence")
        if view=="rewrite":
            require(yes.surface==tuple((y,x,"小" if s=="大" else "大") for x,y,s in reversed(base.surface)),"rewrite drift")
        facts=set(yes.facts)
        present={n for e in facts for n in e}
        if any(a!=b and (a,b) not in yes.reach and (b,a) not in yes.reach for a in present for b in present):
            require(set(unk.anchors)<=present,"unknown used absent endpoint unnecessarily")
    stats={"contrast_groups":len(contrast),"fit_candidate_views":len(by)}
    if stage=="broken":
        triple=[by[v]["probe_forward"] for v in ("base","counter","sham")]
        back=[by[v]["probe_reverse"] for v in ("base","counter","sham")]
        require(len({p.query for p in triple})==len({p.query for p in back})==1,"rewiring changed query text")
        require(triple[0].gold==triple[2].gold!=UNKNOWN and back[0].gold==back[2].gold!=triple[0].gold
                and triple[1].gold==back[1].gold==UNKNOWN,"missing changed or invariant query")
        require(len({frozenset(p.facts) for p in triple})==3 and len({len(p.facts) for p in triple})==1,"not three genuine fixed-size rewirings")
        degrees=[degree(p.roster,p.facts) for p in triple]
        require(degrees[0]==degrees[1]==degrees[2],"rewiring changed node degree")
        mixed=all(min(degrees[0][n])>0 for n in triple[0].anchors)
        require(mixed==(rows[0]["rewire_class"]=="mixed_endpoints"),"endpoint degree stratum mismatch")
        stats["mixed_endpoints" if mixed else "terminal_endpoints"]=1
    return stats,{tuple(sorted(by[v]["yes"].roster)) for v in ("base","rename")},by


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    if args.out.exists(): raise FileExistsError(args.out)
    manifest=json.loads((args.pack/"manifest.json").read_bytes())
    seen_rosters=set()
    train_q,dev_q=set(),set()
    report={}
    names={s:set() for s in ("train","dev_seen","dev_rename")}
    for stage in manifest["stages"]:
        training={}
        for split in ("train","fit","dev"):
            path=args.pack/f"{split}-{stage}.jsonl"
            info=manifest["files"][path.name]
            require(sha(path)==info["sha256"],"source hash mismatch")
            stats=Counter()
            locked=[]
            with path.open("rb") as f:
                for scene,items in groupby(f,key=lambda raw:json.loads(raw)["scene"]):
                    raw=list(items)
                    rows=[json.loads(x) for x in raw]
                    require(len({r["scene"] for r in rows})==1 and len({r["id"] for r in rows})==len(rows),"scene or ID mismatch")
                    current,rosters,views=audit_scene(rows)
                    stats.update(current); stats["scenes"]+=1; stats["rows"]+=len(rows)
                    stats["tagged_scenes" if rows[0]["tagged"] else "natural_scenes"]+=1
                    if split=="train": training[scene]=hashlib.sha256(b"".join(raw)).digest()
                    if split=="fit": require(training[scene]==hashlib.sha256(b"".join(raw)).digest(),"fit drift")
                    else:
                        require(not rosters&seen_rosters,"train/dev roster reused")
                        seen_rosters.update(rosters)
                        for view,b in views.items():
                            names["train" if split=="train" else "dev_rename" if view=="rename" else "dev_seen"].update(b["yes"].roster)
                        qs=train_q if split=="train" else dev_q
                        qs.update(hashlib.sha256(r["question"].encode()).digest() for r in rows)
                    if stage=="broken" and split!="train":
                        locked.extend(x for x,r in zip(raw,rows) if r["view"] in ("base","counter","sham") and r["facet"].startswith("probe_"))
            require(stats["scenes"]==info["scenes"] and stats["rows"]==info["rows"],"file cardinality")
            if locked:
                degree_file=args.pack/f"degree-control-{split}.jsonl"
                require(degree_file.read_bytes()==b"".join(locked) and sha(degree_file)==manifest["files"][degree_file.name]["sha256"],"degree control selection drift")
            report[path.name]=dict(stats)
            print(path.name,stats["scenes"],"scenes",flush=True)
    require(not train_q&dev_q and not names["train"]&names["dev_rename"] and names["dev_seen"]<=names["train"],"train/dev contamination")
    args.out.write_text(json.dumps({"status":"passed","files":report,"distinct_training_prompts":len(train_q),
          "distinct_development_prompts":len(dev_q),"train_dev_prompt_intersection":0,"train_dev_roster_intersection":0,
          "source_entity_name_counts":{k:len(v) for k,v in names.items()},
          "dev_rename_complete_entity_overlap":0,"independent_parser_sha256":sha(Path(__file__)),
          "manifest_sha256":sha(args.pack/"manifest.json")},indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
