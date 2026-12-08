"""Check the released visit rows against registered public content; keep private acceptance files closed."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path

from audit_held_name_exposure import NameMatcher
from audit_multihop_answer import parse_question
from audit_visit_rename_open_body import dialogs,HAN,public_extra
from audit_triad_visit_rename import DATA,OUT,SMALL,records,parts,must
from audit_visit_rename_stream import ROOT,s0,save
from depth_name_isolation import possible_reserved


def corpus_hits(p,matcher):
    name=p.name
    hits=set();rows=0
    if name.endswith('.jsonl.gz'):
        with gzip.open(p,'rb') as f:
            for line in f:
                plan=json.loads(line);rows+=1
                for both in plan['names'].values():
                    for view in both:
                        for n in view:
                            hits.update(matcher.hits(n))
        # In these two renderers all entity boundaries have punctuation or 比/大/小, forbidden in the aliases.
        for fixed in ('【推理】请根据已知信息回答。','答案：是。','答案：否。','答案：无法确定。','吗？'):
            hits.update(matcher.hits(fixed))
    elif name.endswith('.jsonl'):
        for r in records(p):
            rows+=1
            for text in dialogs(r):
                hits.update(matcher.hits(text))
    elif name=='opened-novel-names.json':
        ns=s0.read(p);rows=len(ns)
        for n in ns:
            hits.update(matcher.hits(n))
    else:
        raise ValueError('unrecognized public source '+str(p))
    must(rows>0,'empty public input '+str(p))
    return rows,hits


def verify(policy):
    inputs=policy/'source-policy.json';eligible=policy/'eligible-training-names.txt';protected=policy/'protected-complete-names.txt'
    policy_data=s0.read(inputs)
    pack=s0.read(DATA/'manifest.json')
    for name,meta in pack['files'].items():
        p=(DATA/name).resolve()
        must(p.is_relative_to(DATA.resolve()) and s0.sha(p)==meta['sha256'],'released member SHA mismatch '+name)
    must(s0.sha(inputs)==s0.sha(DATA/'source-policy.json') and
         s0.sha(eligible)==pack['allowed_name_pool_sha256']==policy_data['eligible_names_sha256'] and
         s0.sha(protected)==pack['protected_names_sha256']==policy_data['protected_names_sha256'],'declared name policy differs')
    table=ROOT/'data/reasoning-diagnostics/char-identity-course-v1/character-frequencies.json'
    must(s0.sha(table)==policy_data['character_frequency_sha256'],'changed character frequency table')
    rank={c:r['source_quartile'] for c,r in s0.read(table).items()}
    seen_per_scene=defaultdict(set);assignment=Counter();rank_cells=Counter()
    for visit in records(DATA/'visits.jsonl'):
        seen=seen_per_scene[visit['scene']]
        for m in visit['names'].values():
            for u,w in m.items():
                cell=min(map(rank.__getitem__,u))
                must(w not in seen and len(u)==len(w) and min(map(rank.__getitem__,w))==cell,
                     'alias repeated in a base scene, or character frequency stratum differs')
                assignment[w]+=1;seen.add(w);rank_cells[len(w),cell]+=1
    aliases=set(assignment)
    declared={r['name']:r['visits'] for r in records(DATA/'used-names.jsonl')}
    must(assignment==declared,'published alias usage differs from visits')
    must(s0.sha(DATA/'open.jsonl')==s0.sha(SMALL/'open.jsonl') and
         s0.sha(DATA/'original-source.jsonl')==s0.sha(SMALL/'train.jsonl'),'open or original training controls differ')
    original={r['id']:r for r in records(SMALL/'train.jsonl')}
    controls=set()
    for k in range(1,4):
        part=list(records(DATA/f'original-alias-{k}/fit.jsonl'))
        ids={r['id'] for r in part}
        must(len(ids)==len(part)==1440 and len({r['scene'] for r in part})==120 and not controls&ids and
             all(original[r['id']]==r for r in part),'original alias control changed or repeated')
        controls.update(ids)
    must(controls==set(original),'original 360-scene control coverage incomplete')
    permitted=set(eligible.read_text(encoding='utf8').split())
    must(aliases<=permitted and all(HAN.fullmatch(w) and len(w) in (2,3,4) and not set('比大小')&set(w) and
         not possible_reserved(w) for w in aliases),'alias outside eligible lexicon or name grammar')
    historical=OUT/'historical-guard-preflight.json';hx=s0.read(historical)
    exclusions=OUT/'additional-exclusions.txt';historical_names=OUT/'historical-open-entities.txt'
    must(s0.sha(exclusions)==hx['exclude_list_sha256'] and s0.sha(historical_names)==hx['additional_complete_entities_sha256'],
         'historical protection receipt mismatch')
    must(not aliases.intersection(exclusions.read_text(encoding='utf8').split()),'alias in historical public probes')
    old=set(protected.read_text(encoding='utf8').split())|set(historical_names.read_text(encoding='utf8').split())
    protected_multi={w for w in old if len(w)>1}
    proper_substrings={w for n in old for w in parts(n)}
    must(not proper_substrings&aliases and not any(n[i:j] in old for n in aliases for i in range(len(n)) for j in range(i+1,len(n)+1)),
         'alias and a complete public entity nest')
    matcher=NameMatcher(sorted(aliases))
    policy_files=policy_data['public_visible_files']
    all_files={ROOT/k:v['sha256'] for k,v in policy_files.items()}
    for p in public_extra():
        key=p.relative_to(ROOT).as_posix()
        public_digest=hx['sweep']['files'][key]['sha256']
        must(p not in all_files or all_files[p]==public_digest,'disagreement about public source '+key)
        all_files[p]=public_digest
    result={}
    for p,want in sorted(all_files.items()):
        must(p.resolve().is_relative_to(ROOT) and not any('seal' in part.lower() or 'private' in part.lower() for part in p.parts),
             'not a registered public-only path')
        must(s0.sha(p)==want,'public source SHA changed '+str(p))
        n,hits=corpus_hits(p,matcher)
        must(not hits,f'{len(hits)} released training aliases appear in public text of {p}')
        result[p.relative_to(ROOT).as_posix()]={'sha256':want,'records_or_listed_names':n,'distinct_aliases_in_body':0}
    del matcher
    old_match=NameMatcher(sorted(old))
    full_rows=0;train_hash=hashlib.sha256()
    with (DATA/'train.jsonl').open('rb') as f:
        for line in f:
            full_rows+=1;train_hash.update(line)
            row=json.loads(line)
            found={x for m in row['messages'] for x in old_match.hits(m['content'])}
            must(not found,f'protected complete entities in real optimizer messages at physical row {full_rows-1}: {len(found)}')
            must(not any(possible_reserved(m['content']) for m in row['messages']),'reserved private grammar in messages')
    must(full_rows==144000,'missing actual training messages')
    historical_train=ROOT/'data/reasoning-multihop-2hop-big/v2-clean/train.jsonl'
    missing=aliases.copy();evidence=hashlib.sha256();nrows=0
    with historical_train.open('rb') as f:
        for line in f:
            evidence.update(line);nrows+=1
            r=json.loads(line);edges,u,v=parse_question(r['messages'][0]['content'])
            missing.discard(u);missing.discard(v)
            for a,b in edges:
                missing.discard(a);missing.discard(b)
    must(not missing and evidence.hexdigest()==policy_data['actual_train_evidence_sha256'],'alias lacks historical full entity evidence')
    return {'schema':'triad-visit-rename-actual-name-screen-v1','public_files':result,'public_file_count':len(result),
        'registered_file_count':len(policy_files),'policy_sha256':{p.name:s0.sha(p) for p in (inputs,eligible,protected)},
        'same_original_scene_alias_reuses':0,'original_char_frequency_quartile_mismatches':0,
        'length_and_rarest_character_quartile_assignments':{f'{k}/{q}':n for (k,q),n in sorted(rank_cells.items())},
        'unchanged_open_rows':1440,'original_topology_control_rows':len(controls),
        'historical_supplement_sha256':s0.sha(historical),'release_train_sha256':train_hash.hexdigest(),
        'historical_train_rows':nrows,'historical_full_entity_source_sha256':evidence.hexdigest(),
        'historical_training_entities_used_by_length':dict(sorted(Counter(map(len,aliases)).items())),
        'protected_single_entities':len(old-protected_multi),'protected_multi_entities':len(protected_multi),
        'actual_rows_both_roles_screened':full_rows,'opened_names_in_actual_messages':0,
        'released_names_in_registered_or_supplementary_open_bodies':0,'complete_entity_nesting_both_directions':0,
        'sealed_cases_opened':False,'reserved_grammar_hits':0,'script_sha256':s0.sha(Path(__file__))}


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--policy',type=Path,required=True);a=ap.parse_args()
    result=verify(a.policy)
    save(OUT/'names.json',result)
    geom=s0.read(OUT/'geometry.json')
    must(geom['files_sha256']['train.jsonl']==result['release_train_sha256'],'geometry and names refer to different releases')
    proof={k:s0.sha(OUT/k) for k in ('sampler.json','geometry.json','names.json')}
    release={'schema':'triad-visit-rename-independent-release-v1','status':'pass','deployment':False,'sealed_cases_opened':False,
        'files_sha256':geom['files_sha256'],'audit_sha256':proof,'steps':6000,'physical_rows':144000,'visits':12000,
        'matched_control_through_actual_step':3000,'eligible_as_training_input':True}
    save(OUT/'release-check.json',release)
    print(OUT/'release-check.json',s0.sha(OUT/'release-check.json'),flush=True)
