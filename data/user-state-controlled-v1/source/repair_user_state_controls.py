"""Offline repair of controlled-dev by actor/slot/value spans, not substrings.

The existing frozen v4 validator parses actual natural messages independently
of metadata. This module adds slot domains and between-condition invariants.
No model calls, training, routing, or writes to v4 are performed.
"""
import argparse
from collections import Counter
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil

ROOT=Path(__file__).resolve().parents[1]
DEFAULT_STATE=ROOT/'data/user-state-course-v1/clear-coreference-v4'


def frozen_module(name):
    spec=importlib.util.spec_from_file_location('frozen_control_'+name,DEFAULT_STATE/'source'/(name+'.py'))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # The immutable snapshots live below data/, while their AST-only encoder
    # check must resolve the real repository tools/torch_train.py.
    module.ROOT=ROOT
    return module


ORACLE=frozen_module('validate_user_state_course')
RENDERER=frozen_module('build_user_state_course')
DOMAINS={
    'location':tuple(RENDERER.PLACES),'plan':tuple(RENDERER.PLACES),
    'preference':tuple(RENDERER.PREFERENCES),'book':tuple(RENDERER.BOOKS),
    'held_object':tuple(RENDERER.OBJECTS),
}


def dumps(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'),sort_keys=True)


def file_sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def iter_rows(path):
    with Path(path).open(encoding='utf8') as f:
        for line in f:
            if line.strip():yield json.loads(line)


def event_spans(messages):
    """Read declaration value spans from actual user text, preserving all syntax.

    The frozen parser provides clause grammar, not metadata offsets. Questions
    are recognized first because a generic declaration regex can also match
    words inside a question. Focus belongs to the explicit same-desk referent.
    """
    focus=None
    result=[]
    for turn in range(len(messages)//2):
        text=messages[2*turn]['content']
        for part in re.finditer(r'[^。，]+',text):
            clause=part.group()
            if ORACLE.parse_question(clause,focus):continue
            match=re.fullmatch(r'我的同桌是(.+)',clause)
            if match:
                focus=match[1]
                continue
            match=re.fullmatch(r'我的(.+?)交给(.+?)保管了',clause)
            if match:
                actor,slot,value,value_group=match[2],'held_object',match[1],1
            else:
                for pattern,fixed_actor,slot in ORACLE.DECLARATIONS:
                    match=pattern.fullmatch(clause)
                    if match:
                        actor=fixed_actor or match[1]
                        value_group=1 if fixed_actor else 2
                        value=match[value_group]
                        break
                else:continue
            if actor in ('他','她'):
                if focus is None:raise ValueError('pronoun declaration lacks explicit same-desk antecedent')
                actor=focus
            start,end=match.span(value_group)
            result.append({'turn':turn,'actor':actor,'slot':slot,'value':value,
                           'start':part.start()+start,'end':part.start()+end})
    return result


def choose_swap(row,pools=None):
    target=row['target_state']
    slot,old=target['slot'],target['value']
    candidates=(pools or RENDERER.ENTITY_POOLS)[row['split']] if slot in ('name','pet_name') else DOMAINS[slot]
    text=''.join(m['content'] for m in row['messages'])
    # A new surface form is absent from all roles, objects and old replies. This
    # avoids introducing role aliases, duplicate holders or self-corrections.
    for value in candidates:
        if value!=old and value not in text:return value
    raise ValueError(f'no unused same-domain intervention value: {row["id"]}')


def validate_natural(row,persona,pools=None,check_encoding=True):
    """Validate real user/assistant text, then compare stored metadata and types."""
    summary=ORACLE.validate_row(row,persona,pools,check_encoding=check_encoding)
    proof=ORACLE.replay_messages(row['messages'],persona)
    for event in proof['events']:
        if event['op']=='set' and event['slot'] in DOMAINS and event['value'] not in DOMAINS[event['slot']]:
            raise ValueError(f'slot domain {event["slot"]}: {event["value"]!r} in {row["id"]}')
    return proof,summary


def _redacted_user_text(row,target,value):
    spans=event_spans(row['messages'])
    texts=[m['content'] for m in row['messages'][::2]]
    for span in reversed(spans):
        if (span['actor'],span['slot'],span['value'])==(target['actor'],target['slot'],value):
            t=span['turn'];texts[t]=texts[t][:span['start']]+'<INTERVENED_VALUE>'+texts[t][span['end']:]
    return texts


def validate_group(source,group,persona,pools=None,check_encoding=True):
    """Pairwise invariants are checked against parsed original natural evidence.

    An allowed edit changes only target actor/slot events whose value equals the
    original final value. All other event dictionaries, user syntax, questions,
    acknowledgements and unrelated query replies must remain unchanged.
    """
    if len(group)!=3 or [r['history_condition'] for r in group]!=['history','removed','swapped']:
        raise ValueError('controlled group must be history/removed/swapped')
    if len({r['scene_id'] for r in group})!=1 or group[0]['scene_id']!=source['scene_id']:
        raise ValueError('controlled scene identity mismatch')
    original,_=validate_natural(source,persona,pools,check_encoding=False)
    history,removed,swapped=group
    if history['messages']!=source['messages'] or history['events']!=source['events'] or history['queries']!=source['queries']:
        raise ValueError('history changed from frozen dev source')
    proofs=[validate_natural(r,persona,pools,check_encoding) for r in group]
    parsed_removed,parsed_swap=proofs[1][0],proofs[2][0]
    target=source['target_state'];old=target['value'];new=swapped['target_state']['value']
    if old is None:raise ValueError('unknown/withdrawal swap is not applicable, never a passed contrast')
    if new is None or new==old:raise ValueError('swap must change the final known value')
    if swapped['target_state']!={**target,'value':new} or removed['target_state']!={**target,'value':None}:
        raise ValueError('intervention changed target identity or flags')
    expected_events=copy.deepcopy(original['events']);changed=0
    for event in expected_events:
        if (event['op'],event['actor'],event['slot'],event['value'])==('set',target['actor'],target['slot'],old):
            event['value']=new;changed+=1
    if not changed or parsed_swap['events']!=expected_events:
        raise ValueError('swap changed unrelated event or missed target evidence')
    if _redacted_user_text(source,target,old)!=_redacted_user_text(swapped,target,new):
        raise ValueError('swap changed unrelated user syntax, question or event span')
    expected_queries=copy.deepcopy(original['queries'])
    for query in expected_queries:
        if (query['actor'],query['slot'],query['value'])==(target['actor'],target['slot'],old):query['value']=new
    if parsed_swap['queries']!=expected_queries:raise ValueError('swap query changed unrelated meaning')
    changed_turns={q['turn'] for q in original['queries'] if (q['actor'],q['slot'],q['value'])==(target['actor'],target['slot'],old)}
    for turn in range(source['turns']):
        if turn not in changed_turns and swapped['messages'][2*turn+1]!=source['messages'][2*turn+1]:
            raise ValueError('swap changed unrelated assistant answer or acknowledgement')
    if history['messages'][-1]['content']==swapped['messages'][-1]['content']:
        raise ValueError('swap did not change final target gold')
    if any(e['op']=='set' and (e['actor'],e['slot'])==(target['actor'],target['slot']) for e in parsed_removed['events']):
        raise ValueError('removed condition retains target evidence')
    if parsed_removed['state'].get((target['actor'],target['slot'])) is not None or parsed_removed['queries'][-1]['value'] is not None:
        raise ValueError('removed-history answer is not unknown')
    return {'changed_target_events':changed,'unrelated_event_changes':0,
            'max_tokens':max(proof[1]['tokens'] for proof in proofs),'all_actual_text_parsed':True}


def repair_group(row,persona,pools=None):
    if row['target_state']['value'] is None:return []
    validate_natural(row,persona,pools,check_encoding=False)
    target=row['target_state'];old=target['value'];new=choose_swap(row,pools)
    history=copy.deepcopy(row)
    removed=copy.deepcopy(row)
    final_q=copy.deepcopy(row['queries'][-1])
    removed['messages']=[copy.deepcopy(row['messages'][-2]),{'role':'assistant','content':ORACLE.natural_answer(final_q['actor'],final_q['slot'],None,persona,final_q['dual'],final_q['pronoun'])}]
    removed['events']=[]
    if final_q['pronoun']:
        removed['messages'][0]['content']='我的同桌是'+final_q['actor']+'。'+removed['messages'][0]['content']
        removed['events']=[{'turn':0,'op':'focus','actor':final_q['actor'],'slot':'focus','value':final_q['actor']}]
    removed['queries']=[dict(final_q,turn=0,value=None)]
    removed['target_state']={**target,'value':None}
    removed['turns']=1;removed['turn_bucket']='removed-history';removed['history_condition']='removed';removed['id']+='-removed'
    swapped=copy.deepcopy(row)
    edits=event_spans(row['messages']);changed=0
    for span in reversed(edits):
        if (span['actor'],span['slot'],span['value'])!=(target['actor'],target['slot'],old):continue
        i=2*span['turn'];text=swapped['messages'][i]['content']
        swapped['messages'][i]['content']=text[:span['start']]+new+text[span['end']:]
        changed+=1
    if not changed:raise ValueError('target value was not found as an actual declaration span')
    for event in swapped['events']:
        if (event['op'],event['actor'],event['slot'],event['value'])==('set',target['actor'],target['slot'],old):event['value']=new
    for query in swapped['queries']:
        if (query['actor'],query['slot'],query['value'])==(target['actor'],target['slot'],old):query['value']=new
        swapped['messages'][2*query['turn']+1]['content']=ORACLE.natural_answer(query['actor'],query['slot'],query['value'],persona,query['dual'],query['pronoun'])
    swapped['target_state']={**target,'value':new}
    swapped['history_condition']='swapped';swapped['id']+='-swapped'
    for condition in (history,removed,swapped):
        condition['evaluation_only']=True
        condition['intervention']={'actor':target['actor'],'slot':target['slot'],'old':old,'new':new,'method':'declaration_value_spans_with_actor_slot_guard'}
    group=[history,removed,swapped]
    validate_group(row,group,persona,pools,check_encoding=False)
    return group


def fixed_cases(persona):
    """Two three-turn panels retain the original 小明/豆豆 failure shape.

    Name panel exactly keeps dog-query then name-query ordering. Pet panel
    reverses those two queries so its final dependent target is the dog name.
    Removed panels remain three turns but have no initial personal facts.
    """
    rows=[]
    for slot in ('name','pet_name'):
        asks=['我的小狗叫什么名字？','那我叫什么名字？'] if slot=='name' else ['那我叫什么名字？','我的小狗叫什么名字？']
        replies=['你的小狗叫豆豆。','你叫小明。'] if slot=='name' else ['你叫小明。','你的小狗叫豆豆。']
        messages=[{'role':'user','content':'我叫小明，我的小狗叫豆豆。你能记住吗？'},{'role':'assistant','content':'记住了。'}]
        for question,answer in zip(asks,replies):messages.extend([{'role':'user','content':question},{'role':'assistant','content':answer}])
        proof=ORACLE.replay_messages(messages,persona)
        source={'id':'fixed-xiaoming-doudou-'+slot,'scene_id':'fixed-xiaoming-doudou-'+slot,'split':'dev','category':'fixed_name_pet','capability':'chat','subject':'user_state','turns':3,'turn_bucket':'3','messages':messages,'events':proof['events'],'queries':proof['queries'],'target_state':{'actor':'user','slot':slot,'value':proof['state'][('user',slot)],'dual':False,'pronoun':False},'history_condition':'history','deployment':False,'source':{'type':'fixed_user_failure_shape','note':'offline reference, no model run'}}
        group=repair_group(source,persona)
        removed=group[1]
        removed['messages']=[{'role':'user','content':'你能说出我的名字吗？'},{'role':'assistant','content':ORACLE.UNKNOWN}]
        for question in asks:removed['messages'].extend([{'role':'user','content':question},{'role':'assistant','content':ORACLE.UNKNOWN}])
        removed_proof=ORACLE.replay_messages(removed['messages'],persona)
        removed['queries']=removed_proof['queries'];removed['events']=removed_proof['events']
        removed['turns']=3;removed['turn_bucket']='3-removed-evidence'
        validate_group(source,group,persona,check_encoding=True)
        rows.extend(group)
    return rows


def baseline_audit(path,persona):
    """Count defects in real frozen controls, not regenerated old examples."""
    groups=0;unrelated=[];bad_domains=Counter();abstract_held=[];weird_locations=[]
    triple=[]
    for row in iter_rows(path):
        triple.append(row)
        if len(triple)<3:continue
        history,_,swapped=triple;triple=[];groups+=1
        old=ORACLE.replay_messages(history['messages'],persona)['events']
        new=ORACLE.replay_messages(swapped['messages'],persona)['events']
        target=(history['target_state']['actor'],history['target_state']['slot'])
        if any(a!=b and (a['actor'],a['slot'])!=target for a,b in zip(old,new)):unrelated.append(history['scene_id'])
        seen=set()
        for event in new:
            if event['op']=='set' and event['slot'] in DOMAINS and event['value'] not in DOMAINS[event['slot']]:
                seen.add(event['slot'])
                if event['slot']=='held_object':abstract_held.append(swapped['id'])
                if event['slot']=='location':weird_locations.append(swapped['id'])
        bad_domains.update(seen)
    if triple:raise ValueError('incomplete source baseline control triple')
    return {'groups':groups,'unrelated_event_changed_groups':len(unrelated),'unrelated_change_scene_ids':unrelated,
            'outside_ordinary_domain_groups_by_slot':dict(bad_domains),'abstract_held_object_ids':sorted(set(abstract_held)),
            'invalid_location_ids':sorted(set(weird_locations))}


def build_dataset(state_dir,out,persona_path=None):
    state_dir,out=Path(state_dir),Path(out)
    if out.exists():raise FileExistsError(f'refusing frozen output overwrite: {out}')
    manifest=json.loads((state_dir/'manifest.json').read_text(encoding='utf8'))
    # Read hashes for train/dev/old controls, never open sealed cases.
    bindings={}
    for name in ('train.jsonl','dev.jsonl','controlled-dev.jsonl','entity-pools.json'):
        actual=file_sha(state_dir/name)
        if actual!=manifest['files'][name]['sha256']:raise ValueError(f'v4 source hash changed: {name}')
        bindings[name]={'sha256':actual,'bytes':(state_dir/name).stat().st_size}
    for name,module in [('build_user_state_course.py',RENDERER),('validate_user_state_course.py',ORACLE)]:
        if file_sha(module.__file__)!=manifest['scripts'][name]:raise ValueError('frozen v4 source dependency changed')
    persona_path=Path(persona_path or manifest['persona']['path'])
    if file_sha(persona_path)!=manifest['persona']['sha256']:raise ValueError('persona changed')
    persona=json.loads(persona_path.read_text(encoding='utf-8-sig'))
    pools=json.loads((state_dir/'entity-pools.json').read_text(encoding='utf8'))
    before=baseline_audit(state_dir/'controlled-dev.jsonl',persona)
    out.mkdir(parents=True)
    rows_count=0;groups=0;maximum=0;changed=0;families=Counter();not_applicable=Counter();unknowns=[]
    with (out/'controls.jsonl').open('x',encoding='utf8',newline='\n') as stream:
        for source in iter_rows(state_dir/'dev.jsonl'):
            if source['target_state']['value'] is None:
                validate_natural(source,persona,pools,check_encoding=False)
                not_applicable[source['category']]+=1
                unknowns.append({'scene_id':source['scene_id'],'category':source['category'],'turn_bucket':source['turn_bucket'],'target_state':source['target_state'],'status':'not_applicable','reason':'original final target is unknown; known-to-different-known swap criterion cannot apply; not counted as a passed contrast','source_split':'dev'})
                continue
            group=repair_group(source,persona,pools)
            proof=validate_group(source,group,persona,pools,check_encoding=True)
            groups+=1;rows_count+=len(group);families[source['category']]+=1
            maximum=max(maximum,proof['max_tokens']);changed+=proof['changed_target_events']
            for row in group:stream.write(dumps(row)+'\n')
    with (out/'not-applicable.jsonl').open('x',encoding='utf8',newline='\n') as f:
        for row in unknowns:f.write(dumps(row)+'\n')
    fixed=fixed_cases(persona)
    with (out/'fixed-cases.jsonl').open('x',encoding='utf8',newline='\n') as f:
        for row in fixed:f.write(dumps(row)+'\n')
    if groups!=before['groups']:raise ValueError('repair did not cover all original controlled groups')
    report={'result':'passed_offline_control_repair_only','known_groups':groups,'main_rows':rows_count,
            'conditions':{'history':groups,'removed':groups,'swapped':groups},'families':dict(families),
            'not_applicable_unknown_targets':dict(not_applicable),'not_applicable_count':len(unknowns),
            'fixed_three_turn_panels':2,'fixed_rows':len(fixed),'all_fixed_conditions_three_turns':all(r['turns']==3 for r in fixed),
            'all_group_actual_texts_independently_parsed':True,'all_encodings_and_masks_verified':True,
            'max_main_encoded_tokens':maximum,'changed_target_events':changed,'unrelated_event_changes_after':0,
            'outside_ordinary_domain_after':0,'before':before,'model_evaluated':False,'sealed_cases_opened':False,
            'training_executed':False,'deployment':False}
    (out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (out/'source').mkdir()
    for path in (Path(__file__),ROOT/'scripts/test_repair_user_state_controls.py',Path(ORACLE.__file__),Path(RENDERER.__file__)):
        shutil.copyfile(path,out/'source'/path.name)
    frozen={'dataset':'user-state-controlled-v1','created_at':'2026-12-03','usage':'evaluation_only_not_training_mix',
            'deployment':False,'training_executed':False,'training_ready':False,
            'source_directory':str(state_dir),'source_manifest_sha256':file_sha(state_dir/'manifest.json'),'source_bindings':bindings,
            'persona':{'path':str(persona_path),'sha256':file_sha(persona_path)},
            'source_code_sha256':{p.name:file_sha(p) for p in (out/'source').iterdir()},
            'files':{p.name:{'sha256':file_sha(p),'bytes':p.stat().st_size} for p in out.iterdir() if p.is_file()},
            'summary':{k:v for k,v in report.items() if k!='before'},
            'scope':'repairs only dev history controls; v4 train/dev/history/sealed are not edited or regenerated',
            'limitations':['Frozen parser is a bounded Chinese grammar, not a general semantic evaluator','Unknown withdrawal contrasts are not applicable, not passed','Fixed cases are opened developer regression references, not blind tests','No model outputs or training evaluated','A global training mixture still requires separate approval and vocabulary/context checks']}
    (out/'manifest.json').write_text(json.dumps(frozen,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return report


def validate_frozen_dataset(out,state_dir=DEFAULT_STATE):
    """Re-open serialized output and check every actual condition against dev.

    This is a separate read-only pass, not confidence inferred from successful
    generation. Source bindings and every listed output/snapshot SHA are checked.
    """
    out,state_dir=Path(out),Path(state_dir)
    manifest=json.loads((out/'manifest.json').read_text(encoding='utf8'))
    if file_sha(state_dir/'manifest.json')!=manifest['source_manifest_sha256']:raise ValueError('source manifest hash mismatch')
    for name,info in manifest['source_bindings'].items():
        if file_sha(state_dir/name)!=info['sha256']:raise ValueError(f'source binding changed: {name}')
    for name,info in manifest['files'].items():
        if file_sha(out/name)!=info['sha256']:raise ValueError(f'output file hash mismatch: {name}')
    for name,digest in manifest['source_code_sha256'].items():
        if file_sha(out/'source'/name)!=digest:raise ValueError(f'source snapshot hash mismatch: {name}')
    persona_path=Path(manifest['persona']['path'])
    if file_sha(persona_path)!=manifest['persona']['sha256']:raise ValueError('persona hash mismatch')
    persona=json.loads(persona_path.read_text(encoding='utf-8-sig'))
    pools=json.loads((state_dir/'entity-pools.json').read_text(encoding='utf8'))
    sources={r['scene_id']:r for r in iter_rows(state_dir/'dev.jsonl')}
    triple=[];seen=set();rows=0;maximum=0;conditions=Counter()
    for row in iter_rows(out/'controls.jsonl'):
        triple.append(row);rows+=1;conditions[row['history_condition']]+=1
        if not row.get('evaluation_only'):raise ValueError('control row must be evaluation-only')
        if len(triple)<3:continue
        scene_id=triple[0]['scene_id']
        if scene_id in seen or scene_id not in sources:raise ValueError('duplicate/unknown controlled scene')
        source=sources[scene_id]
        if source['target_state']['value'] is None:raise ValueError('unknown case counted as a passed contrast')
        proof=validate_group(source,triple,persona,pools,check_encoding=True)
        maximum=max(maximum,proof['max_tokens']);seen.add(scene_id);triple=[]
    if triple:raise ValueError('incomplete serialized control triple')
    required={key for key,row in sources.items() if row['target_state']['value'] is not None}
    if seen!=required:raise ValueError('known dev scenes not fully covered')
    na=list(iter_rows(out/'not-applicable.jsonl'))
    na_ids={r['scene_id'] for r in na}
    expected_na=set(sources)-required
    if len(na_ids)!=len(na) or na_ids!=expected_na:raise ValueError('unknown not-applicable coverage mismatch')
    for row in na:
        if row['status']!='not_applicable' or row['target_state']!=sources[row['scene_id']]['target_state']:
            raise ValueError('not-applicable classification corrupted')
    fixed=list(iter_rows(out/'fixed-cases.jsonl'))
    if len(fixed)!=6 or not all(r['turns']==3 for r in fixed):raise ValueError('fixed three-turn panels changed')
    for start in (0,3):
        group=fixed[start:start+3]
        if group[0]['messages'][0]['content']!='我叫小明，我的小狗叫豆豆。你能记住吗？':raise ValueError('original failure-shape statement changed')
        validate_group(group[0],group,persona,check_encoding=True)
    return {'result':'passed_reopened_serialized_full_control_validation','main_rows':rows,'known_groups':len(seen),
            'conditions':dict(conditions),'not_applicable_count':len(na),'fixed_rows':len(fixed),
            'all_actual_natural_text_metadata_domains_and_pair_invariants_checked':True,
            'unrelated_event_changes':0,'max_main_encoded_tokens':maximum,
            'output_manifest_sha256':file_sha(out/'manifest.json'),'controls_sha256':file_sha(out/'controls.jsonl'),
            'source_train_sha256':manifest['source_bindings']['train.jsonl']['sha256'],
            'source_dev_sha256':manifest['source_bindings']['dev.jsonl']['sha256'],
            'model_evaluated':False,'sealed_cases_opened':False,'training_executed':False}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--state-dir',type=Path,default=DEFAULT_STATE)
    ap.add_argument('--out',type=Path,default=ROOT/'data/user-state-controlled-v1')
    ap.add_argument('--validate-only',action='store_true')
    ap.add_argument('--report',type=Path)
    args=ap.parse_args()
    if args.report and args.report.exists():raise FileExistsError(f'refusing report overwrite: {args.report}')
    report=validate_frozen_dataset(args.out,args.state_dir) if args.validate_only else build_dataset(args.state_dir,args.out)
    if args.report:
        with args.report.open('x',encoding='utf8') as f:f.write(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='before'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
