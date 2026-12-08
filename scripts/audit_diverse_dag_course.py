"""Re-read printed sparse DAG dialogs, bound shortcuts, and verify public-name and exposure constraints."""
from collections import Counter,defaultdict
from itertools import groupby,product
from pathlib import Path
import json

from audit_held_name_exposure import NameMatcher
from audit_k_twohop_printed_worlds import parse as parse_k
from audit_small_query_triad import parse,signed,distance
from audit_triad_visit_rename import records,must,parts
from audit_visit_rename_stream import s0,save
from depth_name_isolation import possible_reserved
from diverse_dag_structures import canonical,unknown_type
from prepare_diverse_dag_twohop import DEST,POLICY

OUT=s0.OUT/'diverse-dag-inventory-20261202-v1'


def audit():
    mf=s0.read(DEST/'manifest.json')
    for name,digest in mf['files'].items():must(s0.sha(DEST/name)==digest,'changed source '+name)
    eligible=set((POLICY/'eligible-training-names.txt').read_text(encoding='utf8').split())
    protected=NameMatcher((POLICY/'protected-complete-names.txt').read_text(encoding='utf8').split())
    meta={r['scene']:r for r in s0.read(DEST/'families.json')};source_names={};sigs={};outputs={};all_q=set();index=[]
    for split in ('train','dev'):
        members=set();shapes=set();tuples=set();cores=set();onehop=set();full_dag=set();stats=Counter();n_by=Counter();deg_by=Counter();subtypes=Counter()
        outcomes=defaultdict(lambda:defaultdict(Counter));classes=Counter();instances=Counter();used_indices=0
        focal_by_family={};family_degree={}
        for scene,iterator in groupby(records(DEST/(split+'.jsonl')),lambda r:r['scene']):
            rows=list(iterator);reg=meta[scene];tables=defaultdict(dict)
            must(len(rows)==12 and len({r['id'] for r in rows})==12 and reg['split']==split,'incorrect scene shape')
            index.append({'split':split,'scene':scene,'family':reg['family'],'minimum_directed_edges':2,'first_row_0based':used_indices,'rows':12})
            used_indices+=12
            for r in rows:
                ff,q,es,ns,truth,h=parse(r['question'])
                must(truth==r['answer'] and r['messages']==[{'role':'user','content':r['question']},{'role':'assistant','content':'答案：'+truth+'。'}],
                    'parsed graph and gold differ')
                must(not any(any(protected.hits(m['content'])) or possible_reserved(m['content']) for m in r['messages']),'protected alias in printed text')
                must(r['question'] not in all_q,'repeated literal question');all_q.add(r['question']);classes[truth]+=1
                a,b=signed(q);positions=Counter((u,v) for u,v in es);must(len(positions)==len(ff),'repeated printed fact')
                if truth=='无法确定':
                    mechanism=unknown_type(es,a,b);must(h is None and mechanism==reg['unknown'],'unknown class differs')
                else:
                    start,end=(a,b) if truth=='是' else (b,a)
                    mid={n for n in ns if (start,n) in es and (n,end) in es}
                    must(len(mid)==1 and h==2,'expected unique two-edge proof')
                d={w:(sum(y==w for x,y in es),sum(x==w for x,y in es)) for w in ns}
                must(6<=len(ns)<=9 and len(ns)-1<=len(es)<=len(ns)+3 and all(0<sum(v) and max(v)<=3 for v in d.values()),'graph size/sparsity differs')
                must(all(len(w)==reg['width'] and w in eligible for w in ns),'name eligibility or printed width differs')
                weak=es|{(v,u) for u,v in es}
                features={'endpoints':(d[a],d[b]),'named_degrees':tuple(sorted(d.items())),
                        'literal_query':q,'symbol_and_width':tuple((len(x),len(y),sign) for x,y,sign in ff),
                        'endpoint_degrees_plus_weak_distance':(d[a],d[b],distance(weak,a,b))}
                for key,v in features.items():outcomes[key][(scene,r['representation'],r['cell'],v)][truth]+=1
                tables[r['representation'],r['cell']][r['world']]=(q,ff,es,ns,d)
            triples=[]
            for rep,cell in product(('base','augmented'),('forward','reverse')):
                grp=tables[rep,cell];must(set(grp)=={'positive','negative','unknown'},'three worlds incomplete')
                vals=[grp[w] for w in ('positive','negative','unknown')];qq,f0,e0,ns,d0=vals[0];root=signed(qq)
                must(all(q==qq and d==d0 and ns==ns0 for q,ff,es,ns0,d in vals),'query or real named degrees changed')
                must(all([(len(x),len(y),c) for x,y,c in ff]==[(len(x),len(y),c) for x,y,c in f0] for q,ff,es,ns0,d in vals),'signature or slot widths changed')
                if cell=='forward':
                    must(not members.intersection(ns),'alias reused across independent scene/view');members.update(ns)
                    ws=tuple(v[2] for v in vals);signature=canonical(ws,ns,root)
                    weak=canonical((e0,),ns,directed=False);single=canonical((e0,),ns,root)
                    skeletons={canonical((e,),ns) for e in ws};must(len(skeletons)==1,'world DAGs nonisomorphic')
                    must(weak==reg['weak_unrooted_family'] and signature==reg['rooted_directed_three_worlds'],'recovered family differs from registry')
                    neighbors=set(root)|{p for e in ws for u,v in e if u in root or v in root for p in (u,v)}
                    selection=tuple({(u,v) for u,v in es if u in neighbors and v in neighbors} for es in ws)
                    local=canonical(selection,neighbors,root)
                    triples.append((weak,signature,local));shapes.add(weak);tuples.add(signature);cores.add(local);onehop.add(single);full_dag.update(skeletons)
                    if rep=='base':
                        deg_by[str((d0[root[0]],d0[root[1]]))]+=1;family_degree[weak]=d0[root[0]]
                        n_by[(len(ns),len(e0))]+=1;subtypes[reg['unknown']]+=1;focal_by_family[weak]=len(neighbors)
            must(triples[0]==triples[1],'augmented lexical view changed structure')
            instances[reg['weak_unrooted_family']]+=1
        source_names[split]=members;sigs[split]=shapes
        closeness={key:sum(max(hist.values()) for hist in histos.values()) for key,histos in outcomes.items()}
        outputs[split]={'scenes':sum(instances.values()),'rows':sum(classes.values()),'families':len(shapes),'rooted_colored_triples':len(tuples),
            'unrooted_directed_single_dags':len(full_dag),'positive_rooted_single_dags':len(onehop),'rooted_near_query_three_worlds':len(cores),
            'near_query_vertex_count_by_distinct_family':dict(Counter(focal_by_family.values())),'family_query_degree_profiles':dict(Counter(map(str,family_degree.values()))),
            'family_instance_count_histogram':dict(Counter(instances.values())),'unknown_scenes':dict(subtypes),'row_class_counts':dict(classes),
            'actual_name_count_by_width':dict(Counter(map(len,members))),'sources_by_vertices_edges':{str(k):v for k,v in sorted(n_by.items())},
            'best_shortcut_correct_in_its_own_scene_view_query':closeness}
    must(sigs['train'].isdisjoint(sigs['dev']) and source_names['train'].isdisjoint(source_names['dev']),'weak family or alias leakage')
    for a,b in (('train','dev'),('dev','train')):
        must(not any(parts(n)&source_names[b] for n in source_names[a]),'names partially shared across splits')
    checks={}
    for family,file,which in (('small-query-triad-v1','train.jsonl','small'),('small-query-equal-degree-v1','open.jsonl','equal'),
                               ('twohop-paired-structure-k-v2','train.jsonl','K')):
        p=s0.DATA/family/file;previous=set();lookup={}
        for r in records(p):
            if r['representation']!='base':continue
            if which=='K':
                if r['cell'] not in ('forward','gain'):continue
                q=parse_k(r['question']);e=q.edges;ns=q.nodes
            else:
                if r['cell']!='forward':continue
                _,_,e,ns,_,_=parse(r['question'])
            if not 6<=len(ns)<=9:continue
            # Isomorphism prefilter is used only to skip shapes outside the proposed node-count range.
            previous.add(canonical((e,),ns,directed=False))
        checks[which]={'sha256':s0.sha(p),'prior_weak_skeletons_same_size':len(previous),'train_skeleton_intersection':len(sigs['train']&previous),
                       'dev_skeleton_intersection':len(sigs['dev']&previous)}
    must(all(v['train_skeleton_intersection']==v['dev_skeleton_intersection']==0 for v in checks.values()),'older course shares a full weak skeleton')
    save(OUT/'scene-index.json',index)
    return {'schema':'diverse-dag-printed-and-shortcut-v1','deployment':False,'splits':outputs,'prior_intersections':checks,
        'train_dev_full_unrooted_undirected_intersection':0,'whole_questions_repeated':0,'cross_split_name_substrings':0,
        'protected_name_hits_in_rendered_dialogs':0,'sealed_cases_opened':False,'scene_index_sha256':s0.sha(OUT/'scene-index.json'),
        'manifest_sha256':s0.sha(DEST/'manifest.json'),'script_sha256':s0.sha(Path(__file__))}


if __name__=='__main__':
    o=OUT/'printed-geometry.json';save(o,audit());print(s0.sha(o),flush=True)
