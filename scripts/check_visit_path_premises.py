"""Re-read the four directional premises from Chinese text and quantify degree-only shortcuts."""
from collections import Counter, defaultdict
from itertools import islice
from pathlib import Path
import re

from audit_held_name_exposure import NameMatcher
from depth_name_isolation import possible_reserved
from prepare_small_query_triad import save
from prepare_visit_path_premises import OUT,SRC,ROOT
from verify_role_expansion import read,records,require,sha

RELEASE=ROOT/"out/small-query-visit-premises-release-20261202-v1"
OPEN=ROOT/"out/reasoning-expansion/clean-goal-20261201/twohop-premises-same-paragraph-v1/cases"
REG=ROOT/"out/small-triad-visit-rename-release-20261202-v1/name-policy-v2/protected-complete-names.txt"
CLAUSE=re.compile(r"([\u3400-\u9fff]{2,4})比([\u3400-\u9fff]{2,4})(大|小)")


def parse(q):
    clauses=q.removeprefix("请根据已知信息回答。").removesuffix("吗？").split("。")
    matches=[CLAUSE.fullmatch(c) for c in clauses]
    require(all(matches),"unexpected Chinese clause")
    *facts,query=[m.groups() for m in matches]
    return facts,query,{(l,r) if sign=="大" else (r,l) for l,r,sign in facts}


def run():
    RELEASE.mkdir(exist_ok=False)
    opened={r["question"] for p in sorted(OPEN.glob("*.jsonl")) for r in records(p)}
    allorig={r["question"] for r in records(SRC/"train.jsonl")}
    matcher=NameMatcher(sorted(REG.read_text(encoding="utf8").split()))
    names=set();prompts=set();features=defaultdict(lambda:defaultdict(Counter));data=iter(records(OUT/"train.jsonl"))
    parent=iter(records(SRC/"train.jsonl"));counts=Counter();legs=Counter()
    for step,block in enumerate(records(OUT/"updates.jsonl"),1):
        old=list(islice(parent,24));rows=list(islice(data,4))
        f=old[block["source_forward_row_0based"]-(step-1)*24];rev=old[block["source_reverse_row_0based"]-(step-1)*24]
        prefix=f["question"].rsplit("。",1)[0]
        _,q,edge=parse(f["question"])
        ins=Counter(v for u,v in edge);outs=Counter(u for u,v in edge)
        origin,target=q[:2] if (q[2]=="大")== (f["answer"]=="是") else q[:2][::-1]
        mid=[m for u,m in edge if u==origin and (m,target) in edge]
        require(len(mid)==1 and (origin,target) not in edge and (target,origin) not in edge and
                (rev["question"].rsplit("。",1)[0],rev["answer"]==f["answer"])==(prefix,False),"incorrect parent pair")
        hi=mid[0]
        required={(origin,hi):"first-descending",(hi,origin):"first-ascending",(hi,target):"second-descending",(target,hi):"second-ascending"}
        require(len(rows)==4 and {r["role"] for r in rows}==set(required.values()) and
                Counter(r["answer"] for r in rows)=={"是":2,"否":2},"incomplete four-question proof")
        for row in rows:
            facts,(l,r,sign),actual=parse(row["question"])
            canonical=(l,r) if sign=="大" else (r,l)
            require(row["world"] in ("positive","negative") and row["step"]==step and row["midpoint"]==hi and
                    actual==edge and row["role"]==required[l,r] and row["representation"]==f["representation"] and
                    row["question"].rsplit("。",1)[0]==prefix and ((canonical in edge) != (canonical[::-1] in edge)) and
                    row["answer"]==("是" if canonical in edge else "否"),"gold or source differs from actual text")
            require(row["messages"]==[{"role":"user","content":row["question"]},{"role":"assistant","content":"答案："+row["answer"]+"。"}] and
                    not any(any(matcher.hits(m["content"])) or possible_reserved(m["content"]) for m in row["messages"]),"unprotected or non-native prompt")
            require(row["question"] not in prompts,"repeated auxiliary question")
            prompts.add(row["question"]);names.update(v for l0,r0,sign0 in facts for v in (l0,r0))
            counts[row["layout"]]+=1;legs[(row["role"],row["answer"])]+=1
            dl=(ins[l],outs[l]);dr=(ins[r],outs[r])
            for k,v in (("left_degree",dl),("right_degree",dr),("both_degrees",(dl,dr)),("polarity_only",0)):
                features[row["layout"],k][(sign,v)][row["answer"]]+=1
    require(next(data,None) is None and next(parent,None) is None and len(prompts)==24000 and
            not prompts.intersection(opened|allorig),"overlapping original/open prompts")
    report=dict(sha256=sha(OUT/"train.jsonl"),verifier_sha256=sha(Path(__file__)),main_rows=144000,aux_rows=len(prompts),
        total_updates=step,unique_used_names=len(names),opened_unique_prompts_checked=len(opened),
        exact_overlap_with_existing_144k=0,exact_overlap_with_registered_premise_panels=0,
        protected_name_hits_in_visible_messages=0,reserved_grammar_hits=0,protected_name_sha256=sha(REG),
        same_paragraph_two_verified_legs_groups=step,cells={f"{k}/{v}":c for (k,v),c in sorted(legs.items())},
        in_sample_degree_only_upper_bound={layout:{k:sum(max(c.values()) for c in stat.values())
            for (group,k),stat in features.items() if group==layout} for layout in counts},rows_by_layout=dict(counts))
    save(RELEASE/"printed-audit.json",report)
    print(sha(RELEASE/"printed-audit.json"),report["in_sample_degree_only_upper_bound"],flush=True)


if __name__=="__main__":
    run()
