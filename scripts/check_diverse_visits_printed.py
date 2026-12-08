"""Validate physical direct and renamed DAG visits and the associated witness questions from Chinese text."""
from collections import Counter,defaultdict
from contextlib import ExitStack
import hashlib
import itertools
import json
from pathlib import Path

from verify_diverse_dag_text import DATA, ROOT, distance, parse, sha, want


def run():
    new=DATA/"diverse-dag-twohop-visits-v1"
    old=DATA/"small-query-triad-visit-rename-v1"
    dag=DATA/"diverse-dag-twohop-v1"
    proof=ROOT/"out/diverse-dag-twohop-independent-20261202-v1/graph-audit.json"
    topology=json.loads(proof.read_bytes())
    want(all(sha(dag/(k+".jsonl"))==topology["panels"][k]["sha256"] for k in ("train","dev")),"different topology release")
    want(topology["overlaps"]["train/dev"]["skeletons"]==0 and topology["panels"]["train"]["unrooted_undirected_single"]==48
         and topology["panels"]["dev"]["unrooted_undirected_single"]==18,"wrong disjoint topology reference")
    parents=list(map(json.loads,(dag/"train.jsonl").read_bytes().splitlines()))
    graphbase=[parse(r) for r in parents]
    opened={w for l in (dag/"dev.jsonl").read_bytes().splitlines() for w in parse(json.loads(l)).words}
    widths=set(map(len,opened))
    def exposure(rows):
        found=set();n=0
        for row in rows:
            txt="\n".join(m["content"] for m in row["messages"])
            hit={txt[i:i+k] for k in widths for i in range(0,len(txt)-k+1) if txt[i:i+k] in opened}
            n+=bool(hit);found.update(hit)
        return n,found
    fit={r["id"]:r for r in map(json.loads,(new/"fit.jsonl").read_bytes().splitlines())}
    nfit=len(fit);seen=Counter();cells=Counter();polarity=Counter();families=Counter();groups=Counter()
    first12=hashlib.sha256();names_seen=set();all_aliases=set();per_scene=defaultdict(set)
    exposed_names=defaultdict(set);exposed_rows=Counter()
    files={"current":new/"train.jsonl","visit":new/"visits.jsonl","direct":old/"train.jsonl",
           "prior_visit":old/"visits.jsonl","aux":new/"premises/train.jsonl","updates":new/"premises/updates.jsonl"}
    with ExitStack() as ctx:
        streams={k:ctx.enter_context(p.open("rb")) for k,p in files.items()}
        for step in range(1,6001):
            f=streams
            direct=[next(f["direct"]) for _ in range(24)]
            body=[next(f["current"]) for _ in range(24)]
            want(direct[:12]==body[:12],("direct bytes",step))
            for l in body[:12]:first12.update(l)
            vh=next(f["visit"]);want(vh==next(f["prior_visit"]),("direct index",step));next(f["prior_visit"])
            v=json.loads(next(f["visit"]));base=v["scene"];seen[base]+=1;families[v["family"]]+=1
            want((v["step"],v["visit"],v["first_row_0based"],v["rows"])==(step,seen[base],(step-1)*24+12,12),step)
            maps=v["names"]
            key=tuple(tuple(sorted(m.items())) for _,m in sorted(maps.items()))
            want(key not in per_scene[base],("repeated map",step));per_scene[base].add(key)
            want(set(maps)=={"base","augmented"} and set(maps["base"].values()).isdisjoint(maps["augmented"].values()),step)
            for m in maps.values():
                want(len(set(m.values()))==len(m) and all(len(a)==len(b) for a,b in m.items()),step)
                all_aliases.update(m.values())
            rows=list(map(json.loads,body[12:]))
            actual=[]
            for idx,row in zip(v["base_rows"],rows,strict=True):
                src=parents[idx];g=graphbase[idx];p=parse(row);actual.append(p)
                m=maps[src["representation"]]
                want(set(m)==set(g.words) and src["scene"]==base and row["base_row"]==idx and row["visit"]==v["visit"] and row["step"]==step and
                     row["scene"]==v["visit_scene"] and row["base_id"]==src["id"],step)
                want(all(src[k]==row[k] for k in ("answer","representation","world","cell","layout","blocker")),step)
                trans=lambda literal:(m[literal[0]],m[literal[1]],literal[2])
                want(tuple(map(trans,g.rows))==p.rows and trans(g.literal_query)==p.literal_query,("renaming",step))
                dist=[distance(p.edges,*ends) for ends in (p.roots,p.roots[::-1])]
                expected=([2,None] if row["answer"]=="是" else [None,2] if row["answer"]=="否" else [None,None])
                want(dist==expected,(step,dist));polarity[row["answer"]]+=1
                if row["id"] in fit:
                    want(row==fit.pop(row["id"]) and v["visit"]==1,("fit",step))
            u=json.loads(next(f["updates"]))
            auxrows=[json.loads(next(f["aux"])) for _ in range(4)]
            first=(step-1)*24
            forward=u["source_forward_row_0based"]-first-12
            reverse=u["source_reverse_row_0based"]-first-12
            want(u["step"]==step and u["world"] in ("positive","negative") and 0<=forward<reverse<12 and
                 rows[forward]["cell"]=="forward" and rows[reverse]["cell"]=="reverse" and
                 all(rows[forward][k]==u[k] for k in ("step","scene","representation","world")),("premise world",step))
            ref=actual[forward];rev=actual[reverse]
            want(ref.rows==rev.rows and ref.roots==rev.roots[::-1],step)
            hi,lo=ref.roots if rows[forward]["answer"]=="是" else ref.roots[::-1]
            mid=[n for n in ref.words if (hi,n) in ref.edges and (n,lo) in ref.edges]
            want(len(mid)==1,("unique witness",step))
            for k,r in enumerate(auxrows):
                p=parse(r);i=r["aux_row_0based"]
                want(i==(step-1)*4+k and r["source_forward_id"]==rows[forward]["id"] and r["source_reverse_id"]==rows[reverse]["id"]
                     and r["midpoint"]==mid[0] and p.rows==ref.rows,("printed aux context",step))
                edge,order=r["role"].split("-")
                a,b=(hi,mid[0]) if edge=="first" else (mid[0],lo)
                if order=="ascending":a,b=b,a
                wording=p.literal_query
                want(wording==(a,b,ref.literal_query[2]) and (p.roots in p.edges)==(r["answer"]=="是") and
                     ((p.roots[::-1] in p.edges)==(r["answer"]=="否")),("aux answer",step))
                groups[r["answer"]]+=1
            want(len({r["role"] for r in auxrows})==4 and len({r["answer"] for r in auxrows})==2,step)
            cells[u["representation"]+"/"+u["world"]]+=1
            for k,rs in (("old-direct",map(json.loads,body[:12])),("new-dag",rows),("premises",auxrows)):
                n,hit=exposure(rs);exposed_rows[k]+=n;exposed_names[k].update(hit)
        want(not any(f.read(1) for f in streams.values()),"unexpected trailing data")
    want(not fit and Counter(seen.values())=={21:240,20:48} and len(seen)==288 and len(families)==48,"coverage")
    want(exposed_rows["old-direct"]==390 and exposed_rows["new-dag"]==exposed_rows["premises"]==0,"unexpected name exposure")
    result=dict(manifest_sha256=sha(new/"manifest.json"),files={k:sha(p) for k,p in files.items()},checker_sha256=sha(Path(__file__)),
                old_direct_byte_identical_rows=72000,direct_72000_sha256=first12.hexdigest(),new_dag_rows=72000,dag_gold=polarity,
                unique_dag_names=len(all_aliases),unique_source_scenes=len(seen),total_visits=sum(seen.values()),visits_per_scene=Counter(seen.values()),
                distinct_train_families=len(families),fit_exact_physical_rows=nfit,one_hop_gold=groups,auxiliary_source_views=cells,
                opened_dev_names=len(opened),opened_names_in_actual_messages={k:len(v) for k,v in exposed_names.items()},
                rows_with_opened_names=exposed_rows,independent_structure_audit=sha(proof))
    dest=ROOT/"out/diverse-dag-twohop-independent-20261202-v1/6000-visits.json"
    with dest.open("x",encoding="utf8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    print(dest,sha(dest),flush=True)


if __name__=="__main__":run()
