"""Verify every physical exposure against the original printed triad and independent sampler."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from audit_anchored_plus_small_graph_sampler import SmallStream,read_course,SMALL
from audit_small_query_triad import parse
from audit_visit_rename_stream import OUT,U32,save,s0
from depth_name_isolation import possible_reserved

DATA=SMALL.with_name('small-query-triad-visit-rename-v1')


def must(ok,message):
    if not ok:
        raise ValueError(message)


def records(path):
    with path.open('rb') as f:
        yield from map(json.loads,f)


def validate_row(source,row,expected_map):
    before,q1,_,entities,gold,dist=parse(source['question'])
    after,q2,_,aliases,observed,depth=parse(row['question'])
    expected=set(expected_map)
    must(set(entities)==expected and set(aliases)==set(expected_map.values()),'unmapped, missing or extraneous entity')
    def mapped(clause):
        u,v,sign=clause
        return expected_map[u],expected_map[v],sign
    must(tuple(map(mapped,before))==after and mapped(q1)==q2,'fact/query sign, order or equality changed')
    must(len(source['question'])==len(row['question']) and (dist,gold)==(depth,observed) and
         row['answer']==source['answer']==gold,'length, graph-derived label or path length differs')
    must(row['messages']==[{'role':'user','content':row['question']},{'role':'assistant','content':'答案：'+gold+'。'}],
         'training supervision differs from audited text')
    must(not any(possible_reserved(m['content']) for m in row['messages']),'potential protected name grammar in user/assistant text')
    return entities,aliases


def parts(name):
    return {name[i:j] for i in range(len(name)) for j in range(i+2,len(name)+1)}


def check_pack():
    control=s0.read(OUT/'sampler.json')
    original=list(records(SMALL/'train.jsonl')); fit=list(records(SMALL/'fit.jsonl')); opened=list(records(SMALL/'open.jsonl'))
    original_fit={r['scene'] for r in fit}
    open_ids={r['scene'] for r in opened}
    must(len(original_fit)==120 and len(open_ids)==120 and not ({r['scene'] for r in original}&open_ids),'original fit/open contracts changed')
    original_qs={r['question'] for r in original}
    open_qs={r['question'] for r in opened}
    stream=SmallStream(read_course(SMALL/'train.jsonl'))
    all_names=set()
    word_length=Counter();stage_visits=Counter();seen=Counter();eligible_fit={}
    map_visits=defaultdict(set);seen_printed=set();uses=Counter();logical_owner={};shared_owners=set()
    by_entity=defaultdict(set)
    name_sha=hashlib.sha256();mapped=hashlib.sha256();checkpoints={}
    train=iter(records(DATA/'train.jsonl'));visits=iter(records(DATA/'visits.jsonl'))
    known_renamed={};logical_counts=Counter()
    for step in range(1,6001):
        for j,(stage,scene,indices) in enumerate(stream.draw(step)):
            start=(step-1)*24+j*12
            v=next(visits)
            seen[scene]+=1;stage_visits[stage]+=1
            must((v['step'],v['scene'],v['first_row_0based'],v['visit'],v['stage'],v['rows'])==
                 (step,scene,start,seen[scene],stage,12) and list(indices)==v['base_rows'],
                 f'scene order differs at {step}/{j}')
            maps=v['names']
            must(set(maps)=={'base','augmented'},'visit does not include both complete name maps')
            oldnames=set.union(*(set(m) for m in maps.values()))
            newnames=[w for m in maps.values() for w in m.values()]
            must(len(newnames)==len(set(newnames)) and not set(newnames)&oldnames,
                 f'alias reused or name unchanged within {step}/{scene}')
            must(not any(a in b for a in newnames for b in newnames if a!=b),'nested names within a scene')
            must(all(len(a)==len(b) and 2<=len(b)<=4 for m in maps.values() for a,b in m.items()),'character width changed')
            mapping_id=tuple(sorted((rep,u,w) for rep,m in maps.items() for u,w in m.items()))
            must(mapping_id not in map_visits[scene],'identical rename map repeated for same scene')
            map_visits[scene].add(mapping_id)
            for rep,u,w in mapping_id:
                by_entity[scene,rep,u].add(w)
                uses[w]+=1
                if logical_owner.setdefault(w,scene)!=scene:
                    shared_owners.add(w)
            name_sha.update(json.dumps(mapping_id,ensure_ascii=False,separators=(',',':')).encode()+b'\n')
            all_names.update(newnames)
            word_length.update(map(len,newnames))
            for orig_index in indices:
                r=next(train);src=original[orig_index]
                must((r['base_scene'],r['base_id'],r['base_row'],r['step'],r['visit'])==
                     (scene,src['id'],orig_index,step,v['visit']),f'training index/visit drift at {start}')
                for k in ('stage','layout','cohort','world','cell','representation','width','edit','answer','hops'):
                    must(src[k]==r[k],f'task stratum changed at {start} {k}')
                validate_row(src,r,maps[r['representation']])
                q=r['question']
                must(q not in original_qs and q not in open_qs and q not in seen_printed,'identical training or open dialog repeated')
                seen_printed.add(q)
                mapped.update(U32.pack(orig_index));logical_counts[orig_index]+=1
                if seen[scene]==1 and scene in original_fit:
                    must(r['id'] not in eligible_fit,'duplicate first-fit ID')
                    eligible_fit[r['id']]=r
            if seen[scene]==1:
                known_renamed[scene]=v['visit']
        if str(step) in control['gates']:
            expected=control['gates'][str(step)]
            must(mapped.hexdigest()==expected['base_rows_u32'],f'mapping prefix at step {step}')
            checkpoints[str(step)]={'base_rows_u32':mapped.hexdigest(),'mapping_utf8_sha256':name_sha.hexdigest(),
                                    'physical_rows':step*24,'unique_names':len(all_names),'unique_base_rows':len(logical_counts)}
    must(next(visits,None) is None and next(train,None) is None and
         len(seen)==360 and len(seen_printed)==144000 and len(logical_counts)==4320,'extra or missing scenes/rows')
    new_fit=list(records(DATA/'fit.jsonl'))
    must(len(new_fit)==len(eligible_fit)==1440 and {r['base_scene'] for r in new_fit}==original_fit and
         {r['id'] for r in new_fit}==set(eligible_fit),'fixed physical fit uses an incorrect visit or underlying scene')
    for row in new_fit:
        must(row==eligible_fit[row['id']],'fit row differs from actual first optimizer presentation')
    nested=[(w,short) for w in sorted(all_names) for short in sorted(parts(w)-{w}) if short in all_names]
    return {'schema':'triad-visit-rename-physical-graph-check-v1','files_sha256':{
        p.name:s0.sha(p) for p in (DATA/'train.jsonl',DATA/'visits.jsonl',DATA/'fit.jsonl',DATA/'manifest.json')},
        'original_sha256':{p.name:s0.sha(p) for p in (SMALL/'train.jsonl',SMALL/'train-index.json',SMALL/'fit.jsonl',SMALL/'open.jsonl')},
        'independent_sampler_sha256':s0.sha(OUT/'sampler.json'),'script_sha256':s0.sha(Path(__file__)),
        'gates':checkpoints,'stage_visits':dict(stage_visits),'base_scenes':len(seen),'original_scene_visits':dict(sorted(Counter(seen.values()).items())),
        'unique_names_by_length':dict(sorted(Counter(map(len,all_names)).items())),'name_assignments_by_length':dict(sorted(word_length.items())),
        'within_scene_nested_pairs':0,'whole_training_nested_pairs':len(nested),
        'alias_used_in_multiple_distinct_base_scenes':len(shared_owners),
        'alias_visit_frequency_histogram':dict(sorted(Counter(uses.values()).items())),
        'distinct_aliases_per_original_identity':dict(sorted(Counter(map(len,by_entity.values())).items())),
        'whole_training_nested_detail_sha256':hashlib.sha256(json.dumps(nested,ensure_ascii=False).encode()).hexdigest(),
        'seen_physical_fit_rows':len(eligible_fit),'fit_original_scenes':len(original_fit),'open_independent_original_scenes':len(open_ids),
        'distinct_training_questions':len(seen_printed),'visit_ordinal_first_values':dict(Counter(known_renamed.values())),
        'logical_to_physical_name_mappings':12000,'all_names_sha256':hashlib.sha256(('\n'.join(sorted(all_names))+'\n').encode()).hexdigest()}


if __name__=='__main__':
    dest=OUT/'geometry.json'
    save(dest,check_pack())
    print(dest,s0.sha(dest),flush=True)
