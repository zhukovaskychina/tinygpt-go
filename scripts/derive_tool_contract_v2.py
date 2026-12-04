"""Correct only tool response-boundary declarations, preserving all semantic traces."""
import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import re
from build_planning_tools import adapt_wire
from validate_planning_tools import assess as base_oracle,restore_adapter
from validate_goal_planning_tools import assess as goal_oracle
from validate_planning_tools_boundary import assess as boundary_oracle

FINAL='用自然中文答复并结束当前回复，不再调用'
STOP='eos_or_newline_response_boundary'
TAGS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
    with Path(p).open(encoding='utf-8') as f:
        for i,l in enumerate(f,1):
            if l.strip():yield i,json.loads(l)


def derive(original,origin):
    r=copy.deepcopy(original);context=json.loads(r['wire_messages'][0]['content']);old_final=context['protocol']['final'];old_stop=r['metadata'].get('expected_stop')
    context['protocol']['final']=FINAL;r['wire_messages'][0]['content']=dumps(context)
    r['messages'],r['metadata']['adapter_map']=adapt_wire(r['wire_messages']);r['metadata']['expected_stop']=STOP
    r['metadata']['contract_correction']=dict(origin,source_row_id=original['id'],source_row_sha256=digest(original),
      original_protocol_final=old_final,original_expected_stop=old_stop,
      reason='source EOS-only claim disagreed with assistant newline targets and decoder response boundary; declaration corrected, not a model EOS result')
    verify_equivalence(original,r);return r


def verify_equivalence(original,r):
    if r['wire_messages'][1:]!=original['wire_messages'][1:]:raise ValueError('semantic wire action/return/final changed')
    old_context=json.loads(original['wire_messages'][0]['content']);new_context=json.loads(r['wire_messages'][0]['content'])
    old_context['protocol']['final']=FINAL
    if old_context!=new_context:raise ValueError('context changed beyond protocol.final')
    if r['messages'][1:]!=original['messages'][1:]:raise ValueError('model dialogue changed beyond first context carrier')
    if restore_adapter(r)!=r['wire_messages']:raise ValueError('contract adapter not lossless')
    a={k:v for k,v in original.items() if k not in ('messages','wire_messages','metadata')};b={k:v for k,v in r.items() if k not in ('messages','wire_messages','metadata')}
    if a!=b:raise ValueError('source identity/fact/exposure metadata changed')
    a={k:v for k,v in original['metadata'].items() if k not in ('expected_stop','adapter_map')};b={k:v for k,v in r['metadata'].items() if k not in ('expected_stop','adapter_map','contract_correction')}
    if a!=b or r['metadata']['expected_stop']!=STOP:raise ValueError('unexpected metadata change')
    if any(tag in m['content'] for m in r['messages']+r['wire_messages'] for tag in TAGS):raise ValueError('task tag anywhere')
    return True


def legacy_oracle(row):
    """Independent actual-request/schema/result checks for four migrated operations."""
    wire=row['wire_messages'];context=json.loads(wire[0]['content']);schemas={s['name']:s for s in context['tools']}
    if restore_adapter(row)!=wire or list(context['tools'])!=row['tool_schemas']:raise ValueError('legacy adapter/schema drift')
    q=wire[1]['content'];final=wire[-1]['content'];fixtures=row.get('execution_fixtures',{})
    if len(wire)==3:
        known={'你今天开心吗？':'我很开心，谢谢你问我。','你会写作文吗？':'会，我会写短作文。','你喜欢语文吗？':'我喜欢语文，也喜欢数学。','你的学校在哪里？':'我在上海上学。'}
        if known.get(q)!=final:raise ValueError('unknown historical no-call target')
        return
    if len(wire)!=5:raise ValueError('legacy single-call structure changed')
    call=json.loads(wire[2]['content']);schema=schemas[call['name']];args=call['arguments'];desc=schema['description'];tool=wire[3]
    if set(call)!={'call_id','name','arguments'} or call['call_id']!='c1' or set(args)!=set(schema['parameters']):raise ValueError('legacy envelope/argument mismatch')
    if any(type(args[k])!=(int if t=='integer' else str) for k,t in schema['parameters'].items()):raise ValueError('legacy argument type mismatch')
    if 'a加b' in desc or 'a乘b' in desc:
        m=re.fullmatch(r'(?:帮我算一下|请计算)(\d+)(加|乘)(\d+)。',q)
        if not m:raise ValueError('legacy question grammar')
        a,verb,b=m.groups();a,b=int(a),int(b)
        if args!={'a':a,'b':b} or ('a加b' in desc)!=(verb=='加'):raise ValueError('legacy arguments not grounded in request')
        expected={'ok':True,'value':a+b if verb=='加' else a*b};target=f'{a}{verb}{b}等于{expected["value"]}。'
    elif '天气夹具' in desc:
        city=args['city']
        if q!=city+'今天天气怎么样？':raise ValueError('legacy weather city drift')
        expected=fixtures['weather'][city];target=f'{city}今天是{expected["weather"]}。' if expected['ok'] else f'我查不到{city}的天气。'
    elif '时钟夹具' in desc:
        if q not in ('现在是什么时间？','现在几点了？') or args:raise ValueError('legacy clock request mismatch')
        expected={'ok':True,'time':fixtures['time']};target=f'现在是{fixtures["time"]}。'
    else:raise ValueError('unrecognized legacy schema description')
    if json.loads(tool['content'])!=expected or final!=target or tool['tool_call_id']!=call['call_id'] or tool['name']!=call['name']:raise ValueError('legacy actual execution/final/linkage failed')


def build(selected,legacy,out):
    selected=Path(selected);legacy=Path(legacy);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    selected_manifest=json.loads((selected/'manifest.json').read_text(encoding='utf-8'));source_types={i:s['type'] for i,s in enumerate(selected_manifest['sources'])}
    selected_worlds={r['id']:r for _,r in rows(selected/'selected.worlds.jsonl')};source_refs=[];sources=[('planning-selected','train',selected/'train.candidate.jsonl'),('legacy-unified','train',legacy/'train.jsonl'),('legacy-opened-retention','opened-retention',legacy/'eval.opened-retention100.jsonl')]
    counts=Counter();old_claims=Counter();parent_exposures=Counter();fact_exposures=Counter();seen=set();worlds={};validated=Counter()
    train=(out/'train.jsonl').open('x',encoding='utf-8',newline='\n');evaluation=(out/'eval.opened-retention100.jsonl').open('x',encoding='utf-8',newline='\n');ledger=(out/'source-id-mapping.jsonl').open('x',encoding='utf-8',newline='\n')
    try:
      for source_index,(name,split,p) in enumerate(sources):
        file_hash=sha(p);source_refs.append({'name':name,'path':str(p),'sha256':file_hash,'split':split})
        for line,original in rows(p):
            if original['id'] in seen:raise ValueError('duplicate source IDs; do not overwrite mapping')
            seen.add(original['id']);r=derive(original,{'source_index':source_index,'source_path':str(p),'source_file_sha256':file_hash,'source_line':line})
            if name=='planning-selected':
                fixture=selected_worlds[original['id']];kind=source_types[fixture['source_index']];world=fixture['source_world']
                judged=goal_oracle(r) if kind=='goal' else (base_oracle(r,world) if kind=='base' else boundary_oracle(r,world))
                if not judged['metrics']['full_chain']:raise ValueError('fresh planning oracle failed '+original['id']+':'+dumps(judged))
                if world is not None:
                    if world['world_id'] in worlds and worlds[world['world_id']]!=world:raise ValueError('world fixture collision')
                    worlds[world['world_id']]=world
                validated[kind]+=1
            else:legacy_oracle(r);validated['legacy']+=1
            old_claims[str(original['metadata'].get('expected_stop'))]+=1;counts[split]+=1
            if split=='train':parent_exposures[r.get('parent_source_document_id',r['source_document_id'])]+=1;fact_exposures[r['fact_id']]+=1
            (train if split=='train' else evaluation).write(dumps(r)+'\n');ledger.write(dumps({'id':r['id'],'original_id':original['id'],**r['metadata']['contract_correction']})+'\n')
    finally:train.close();evaluation.close();ledger.close()
    if counts!={'train':8311,'opened-retention':100}:raise ValueError('unexpected tool contract scope')
    with (out/'train.worlds.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for world in sorted(worlds.values(),key=lambda w:w['world_id']):f.write(dumps(world)+'\n')
    report={'schema':'tool-contract-v2','rows':dict(counts),'sources':source_refs,'semantic_trace_and_lossless_recovery_verified':dict(validated),
      'allowed_changes':['wire system protocol.final','metadata.expected_stop','corresponding first schema carrier/adapter map','source correction provenance'],
      'wire_user_call_tool_return_final_unchanged_rows':sum(counts.values()),'source_id_mapping':'identity IDs preserved, with complete source row/file SHA and original protocol claims',
      'source_stop_claims_corrected':dict(old_claims),'protocol_final':FINAL,'expected_stop':STOP,'default_evaluation_final_stop':'eos-or-newline',
      'observed_stop_reporting':'report eos, newline and length separately; newline must never be named EOS','model_generation_ran':False,'observed_stop_counts':None,
      'fact_exposure_histogram':dict(Counter(fact_exposures.values())),'parent_source_document_exposure_histogram':dict(Counter(parent_exposures.values())),
      'world_fixtures':len(worlds),'task_tags_anywhere':0,'training_ready':False,'deployment':False,'code_sha256':sha(__file__),
      'limits':['this corrects source declarations, not model stopping behavior','legacy eval100 remains opened retention, never blind','root comprehensive finite exposure and 4% tools loss recipe still required'],
      'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()}}
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(dumps(report));return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--selected',type=Path,default=Path('data/planning-tools-course-v1/selected-candidate-v1'));p.add_argument('--legacy',type=Path,default=Path('data/legacy-tools-unified-v1'));p.add_argument('--out',type=Path,default=Path('data/planning-tools-course-v1/tool-contract-v2'))
    a=p.parse_args();build(a.selected,a.legacy,a.out)
