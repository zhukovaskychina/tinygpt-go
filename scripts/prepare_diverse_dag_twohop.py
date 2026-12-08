"""Build an offline, family-disjoint sparse DAG course with three matched counterfactual worlds."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations,product
import json
from pathlib import Path
import random
import hashlib

from audit_small_query_triad import parse
from audit_triad_visit_rename import records,must
from audit_visit_rename_stream import s0,save
from diverse_dag_structures import canonical,reach,unknown_type

BASE=s0.DATA
DEST=BASE/'diverse-dag-twohop-v1'
POLICY=s0.OUT/'small-triad-visit-rename-release-20261202-v1/name-policy-v2'
SEED='diverse-sparse-DAG-20261202-v1'
KINDS=('fork','collider','disconnected')
WIDTHS=(2,3,4)


def forbidden_shapes():
    excluded=set();source={}
    for name,file in (('small-query-triad-v1','train.jsonl'),('small-query-equal-degree-v1','open.jsonl')):
        p=BASE/name/file;source[name]=s0.sha(p)
        for r in records(p):
            if (r['representation'],r['world'],r['cell'])==('base','positive','forward'):
                _,_,edges,ns,_,_=parse(r['question']);excluded.add(canonical((edges,),ns,directed=False))
    return excluded,source


def proposals(rng,disconnected):
    n=rng.choice((8,9)) if disconnected else rng.choice((6,7,8,9))
    cut=rng.choice((3,n-3)) if disconnected else n
    pairs=[(u,v) for u,v in combinations(range(n),2) if u<cut and v<cut or u>=cut and v>=cut]
    if len(pairs)<n:return
    edges=frozenset(rng.sample(pairs,rng.randint(n-1,min(len(pairs),n+3))))
    ind=Counter(v for u,v in edges);out=Counter(u for u,v in edges)
    if any(ind[v]+out[v]==0 for v in range(n)) or max(ind.values())>3 or max(out.values())>3:return
    deg={v:(ind[v],out[v]) for v in range(n)};weak=edges|{(v,u) for u,v in edges}
    for a in range(n):
        for b in range(a+1,n):
            ms={m for m in range(n) if (a,m) in edges and (m,b) in edges}
            if deg[a]!=deg[b] or len(ms)!=1 or (a,b) in edges:continue
            m=next(iter(ms))
            for z in range(n):
                if z in (a,m,b) or deg[z]!=deg[b] or reach(edges,a,z)!=None or reach(edges,z,a)!=None:continue
                kind=unknown_type(edges,a,z)
                if kind not in KINDS:continue
                core={a,m,b,z}
                if any(not any((d:=reach(weak,role,v)) is not None and d<=2 for role in core) for v in range(n)):continue
                yield n,edges,a,b,z,kind


def worlds(s):
    n,edges,a,b,z,kind=s
    def swap(x,y):
        d={x:y,y:x}
        return frozenset((d.get(u,u),d.get(v,v)) for u,v in edges)
    return edges,swap(a,b),swap(b,z)


def select(train_count,dev_count):
    excluded,src=forbidden_shapes();rng=random.Random(SEED+'/structures');used=set(excluded);chosen=defaultdict(list)
    # One family occurs in exactly one split and in exactly one mechanism stratum.
    fractions={'fork':0.42,'collider':0.42}
    target={}
    for split,count in (('train',train_count),('dev',dev_count)):
        targets={k:int(count*p) for k,p in fractions.items()};targets['disconnected']=count-sum(targets.values())
        target.update({(split,k):v for k,v in targets.items()})
    loops=0
    while any(len(chosen[g])<t for g,t in target.items()):
        loops+=1
        if loops>2500000:raise ValueError('registered structural quotas infeasible')
        for scene in proposals(rng,loops%3==0):
            n,es,a,b,z,kind=scene
            slots=[s for s in ('train','dev') if len(chosen[s,kind])<target[s,kind]]
            if not slots:continue
            shape=canonical((es,),range(n),directed=False)
            if shape in used:continue
            split=min(slots,key=lambda t:len(chosen[t,kind])/target[t,kind]);used.add(shape)
            chosen[split,kind].append(scene);break
    return {split:[s for k in KINDS for s in chosen[split,k]] for split in ('train','dev')},src,loops


def rows_for(scene,split,family,instance,pools,used,prior,prior_parts):
    n,es,a,b,z,kind=scene;rng=random.Random(f'{SEED}/{split}/{family}/{instance}')
    # Shuffle the role labels before the positive/negative/unknown slot permutations, then independently shuffle fact order.
    width=WIDTHS[(instance+family)%3];nodes=list(range(n));w=worlds(scene)
    names=[]
    for _ in range(2*n):
        for attempt in range(100000):
            candidate=rng.choice(pools[width])
            sub={candidate[i:j] for i in range(len(candidate)) for j in range(i+2,len(candidate)+1)}
            if candidate not in used and candidate not in prior_parts and not sub&prior:
                names.append(candidate);used.add(candidate);break
        else:raise RuntimeError('failed to choose disjoint aliases')
    masks=[rng.randrange(2) for _ in es]
    sorted_edges=sorted(es);world_names=({},{a:b,b:a},{b:z,z:b})
    left_order=list(range(len(es)));rng.shuffle(left_order);other=left_order.copy()
    while other==left_order:rng.shuffle(other)
    small=bool((family+instance)%2)
    shape=canonical((es,),nodes,directed=False);tri=canonical(w,nodes,(a,b))
    sid=f'dag-{split}-{family:03d}-{instance:02d}';answer={('positive',False):'是',('positive',True):'否',
        ('negative',False):'否',('negative',True):'是',('unknown',False):'无法确定',('unknown',True):'无法确定'}
    out=[]
    for rep,ns,order in (('base',names[:n],left_order),('augmented',names[n:],other)):
        for label,mapping,edges in zip(('positive','negative','unknown'),world_names,w,strict=True):
            fs=[]
            for j in order:
                x,y=sorted_edges[j];x,y=mapping.get(x,x),mapping.get(y,y)
                if masks[j]:x,y=y,x
                fs.append(ns[x]+'比'+ns[y]+('小' if masks[j] else '大')+'。')
            body='请根据已知信息回答。'+''.join(fs)
            for back in (False,True):
                x,y=(b,a) if back^small else (a,b);q=body+ns[x]+'比'+ns[y]+('小吗？' if small else '大吗？')
                gold=answer[label,back];cell='reverse' if back else 'forward'
                r={'id':sid+'/'+rep+'/'+label+'/'+cell,'scene':sid,'group':sid+'/'+rep,'representation':rep,'view':rep,
                   'world':label,'cell':cell,'stage':'twohop','layout':kind,'blocker':kind,'hops':2,'width':str(width),'style':str(width),
                   'cohort':'training-pool' if split=='train' else 'independent-dev-combination','slot':'label','split':split,'edit':'rename-and-shuffle',
                   'counterfactual_group':sid+'/'+rep+'/'+cell,'question':q,'answer':gold,'messages':[{'role':'user','content':q},{'role':'assistant','content':'答案：'+gold+'。'}]}
                out.append(r)
    return out,{'scene':sid,'split':split,'family':family,'instance':instance,'nodes':n,'edges':len(es),'unknown':kind,'width':width,
                'weak_unrooted_family':shape,'rooted_directed_three_worlds':tri}


def build(out,selected,sources,loops,train_repeats,dev_repeats):
    pool_file=POLICY/'eligible-training-names.txt'
    must(s0.sha(pool_file)=='fb60b04d51e13200ea1c7cc54898a4f06d39cd1a2efca8306333e90f39d7d64a','changed eligible name policy')
    pool=defaultdict(list)
    for word in pool_file.read_text(encoding='utf8').split():pool[len(word)].append(word)
    used=set();index=[];out.mkdir(exist_ok=False)
    for split,repeats in (('train',train_repeats),('dev',dev_repeats)):
        prior=set(used)
        prior_parts={w[i:j] for w in prior for i in range(len(w)) for j in range(i+2,len(w)+1)}
        with (out/(split+'.jsonl')).open('x',encoding='utf8',newline='\n') as f:
            for family,s in enumerate(selected[split]):
                for j in range(repeats):
                    rows,reg=rows_for(s,split,family,j,pool,used,prior,prior_parts);index.append(reg)
                    for r in rows:f.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    save(out/'families.json',index)
    save(out/'manifest.json',{'schema':'diverse-dag-twohop-v1','deployment':False,'seed':SEED,'trials':loops,'training_families':len(selected['train']),
        'dev_families':len(selected['dev']),'training_instances_per_family':train_repeats,'dev_instances_per_family':dev_repeats,
        'size_limit':[6,9],'max_edges':'n+3','max_in_or_out_degree':3,'original_panels_sha256':sources,'name_policy_sha256':s0.sha(pool_file),
        'generator_sha256':s0.sha(Path(__file__)),'canonicalizer_sha256':s0.sha(Path(__file__).with_name('diverse_dag_structures.py')),
        'files':{p.name:s0.sha(p) for p in out.iterdir()}})


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=DEST);p.add_argument('--train-families',type=int,default=48)
    p.add_argument('--dev-families',type=int,default=18);p.add_argument('--train-repeats',type=int,default=6)
    p.add_argument('--dev-repeats',type=int,default=3);p.add_argument('--plan',action='store_true');a=p.parse_args()
    selected,sources,trials=select(a.train_families,a.dev_families)
    print('feasible',trials,{k:dict(Counter((r[0],r[-1]) for r in v)) for k,v in selected.items()},flush=True)
    if not a.plan:build(a.out,selected,sources,trials,a.train_repeats,a.dev_repeats)
