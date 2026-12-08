"""Read historical training texts and distinguish individual query graphs from genuine fixed-query triads."""
from collections import Counter,defaultdict
from functools import lru_cache
from itertools import groupby
from pathlib import Path
import json

from audit_k_twohop_printed_worlds import parse as parse_k
from audit_multihop_answer import parse_question
from audit_small_query_triad import parse,signed
from audit_triad_visit_rename import records,must
from audit_visit_rename_stream import s0,save
from diverse_dag_structures import canonical,reach,unknown_type

OUT=s0.OUT/'diverse-dag-inventory-20261202-v1'
ROOT=s0.ROOT;DATA=s0.DATA


def norm(edges,a,b):
    v={w:i for i,w in enumerate(dict.fromkeys([a,b,*[w for pair in edges for w in pair]]))}
    return tuple(sorted((v[x],v[y]) for x,y in edges)),len(v)


@lru_cache(maxsize=100000)
def clean_parsed(e,n):
    edges=set(e);ns=set(range(n));a,b=0,1
    up,down=reach(edges,a,b),reach(edges,b,a)
    answer='是' if up else '否' if down else '无法确定'
    return answer,up or down,unknown_type(edges,0,1) if not up and not down else 'known',canonical((edges,),ns,(0,1))


def clean(p):
    kinds=Counter();types=defaultdict(set);answers=Counter();groups=0
    for key,batch in groupby(records(p),lambda r:r['group']):
        pair=list(batch);groups+=1;must(len(pair)==2,'bad clean base/rename pair');prev=None
        for r in pair:
            fs,a,b=parse_question(r['question']);e,n=norm(fs,a,b)
            gold,h,kind,sig=clean_parsed(e,n)
            must(gold==r['answer'] and (prev is None or prev==sig),'clean semantics/rename mismatch');prev=sig
            kinds[kind]+=1;answers[gold]+=1;types[(kind,h)].add(sig)
    return {'sha256':s0.sha(p),'groups':groups,'rows':sum(answers.values()),'gold':dict(answers),'unknown_mechanisms':dict(kinds),
            'single_world_ordered_query_graphs':{str(k):len(v) for k,v in types.items()},'fixed_query_all_three_worlds':0,
            'design':'only one world and its name permutation per group'}


def family(p,kfamily=False):
    import networkx as nx
    registry=defaultdict(list);kinds=Counter();single=defaultdict(set);condition=Counter();degree_hits=defaultdict(Counter)
    population=Counter();triple=defaultdict(set);groups=Counter();known_hops=Counter()
    for id_,batch in groupby(records(p),lambda r:r['scene']):
        tables=defaultdict(dict);population['scenes']+=1
        orient={}
        for r in batch:
            if kfamily:
                obs=parse_k(r['question']);es=obs.edges;query=obs.query;ns=obs.nodes;gold=obs.gold;h=len(obs.path)-1 if obs.path else None
            else:
                _,query,es,ns,gold,h=parse(r['question'])
            must(r['answer']==gold and r['messages'][0]['content']==r['question'],'parsed answer differs');population['rows']+=1
            a,b=signed(query);d={v:(sum(y==v for x,y in es),sum(x==v for x,y in es)) for v in ns}
            local=(d[a],d[b]);tag=unknown_type(es,a,b) if gold=='无法确定' else 'known'
            kinds[tag]+=1;degree_hits[local][gold]+=1
            if h:known_hops[h]+=1
            tables[r['representation'],query][r['world']]=(gold,es,ns,local,tuple(sorted(d.items())))
            if r['representation']=='base':
                # Exact graph isomorphism is checked after a cheap invariant to avoid factorial permutations on 15-vertex K worlds.
                nodes_seen={a:0,b:1}
                for x,y in es:
                    for val in (x,y):nodes_seen.setdefault(val,len(nodes_seen))
                graph=nx.DiGraph();graph.add_nodes_from((i,{'root':i+1 if i<2 else 0}) for i in nodes_seen.values())
                graph.add_edges_from((nodes_seen[x],nodes_seen[y]) for x,y in es)
                bucket=(len(ns),len(es),local,tuple(sorted(d.values())),tag,gold,h)
                pool=registry[bucket]
                for ix,old in enumerate(pool):
                    if nx.is_isomorphic(graph,old,node_match=lambda x,y:x['root']==y['root']):break
                else:ix=len(pool);pool.append(graph)
                single[(tag,h)].add((bucket,ix))
            if not kfamily and r['representation']=='base' and r['cell']=='forward':
                orient[r['world']]=(es,ns,(a,b))
        for cells in tables.values():
            vv=list(cells.values());aa={r[0] for r in vv};groups[len(aa)]+=1
            if len(aa)>1 and len({r[3] for r in vv})==1:condition['multi_outcome_same_endpoint_degrees']+=1
            if len(aa)==3:
                condition['all3']+=1
                if len({r[3] for r in vv})==1:condition['all3_same_endpoint_degrees']+=1
                if len({r[4] for r in vv})==1:condition['all3_same_named_degrees']+=1
        if orient:
            e,n,roots=orient['positive'];es=tuple(orient[w][0] for w in ('positive','negative','unknown'))
            triple[r['hops']].add(canonical(es,n,roots))
    return {'sha256':s0.sha(p),**population,'known_row_proof_lengths':dict(known_hops),'all_row_mechanisms':dict(kinds),
            'single_world_ordered_query_graphs_base_view':{str(k):len(v) for k,v in single.items()},
            'fixed_literal_queries_per_scene_and_view_by_outcome_count':dict(groups),'control_groups':dict(condition),
            'triple_counts_by_hops':{str(k):len(v) for k,v in triple.items()},
            'same_source_best_endpoint_degree_table':{'correct':sum(max(c.values()) for c in degree_hits.values()),'n':sum(population[k] for k in ('rows',))}},triple


if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True);pclean=ROOT/'data/reasoning-multihop-2hop-big/v2-clean/train.jsonl'
    report={'clean':clean(pclean)};alltypes={}
    for name,p,k in (('small',DATA/'small-query-triad-v1/train.jsonl',False),('equal-train',DATA/'small-query-equal-degree-v1/train.jsonl',False),
            ('equal-open',DATA/'small-query-equal-degree-v1/open.jsonl',False),('K-v2',DATA/'twohop-paired-structure-k-v2/train.jsonl',True)):
        report[name],alltypes[name]=family(p,k)
    report['equal_open_triple_intersection']={name:{str(h):len(shapes&alltypes['equal-open'].get(h,set())) for h,shapes in groups.items()} for name,groups in alltypes.items()}
    report['code_sha256']=s0.sha(Path(__file__));save(OUT/'inventory.json',report);print(s0.sha(OUT/'inventory.json'))
