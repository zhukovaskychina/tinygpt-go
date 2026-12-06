"""Independent fixed-fixture content oracle. Does not import course builder/executor."""
from collections import Counter
import hashlib
import json
import re

from build_planning_tools import restore_wire
from prompt_contract import assert_no_task_markers


def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def validate_row(row,world):
    wire=restore_wire(row['messages'],row['metadata']['adapter_map'])
    if wire!=row['wire_messages']:raise ValueError('lossy adapter')
    assert_no_task_markers(wire+row['messages'])
    if row['source_document_id']!=world['world_id'] or row['source_world_sha256']!=digest(world):raise ValueError('world provenance')
    context=json.loads(wire[0]['content']);schemas={s['name']:s for s in context['tools']}
    if list(schemas.values())!=row['tool_schemas'] or context['protocol']['final']!='用自然中文答复并结束当前回复，不再调用':raise ValueError('schema/stop contract')
    tools=[(i,m) for i,m in enumerate(wire) if m['role']=='tool']
    if len(tools)!=1:raise ValueError('exactly one reference lookup required')
    i,tool=tools[0];call=json.loads(wire[i-1]['content']);schema=schemas[call['name']];args=call['arguments'];fixture=world['execution_fixtures']
    if call['call_id']!='c1' or tool['tool_call_id']!='c1' or tool['name']!=call['name']:raise ValueError('call linkage')
    if set(args)!=set(schema['parameters']) or any(type(args[k])!=str for k in args):raise ValueError('arguments')
    users=[m['content'] for m in wire[:i] if m['role']=='user'];joined=''.join(users);final=wire[-1]['content']
    if '天气' in schema['description']:
        cities=re.findall('“([^”]+)”',joined)
        if len(cities)!=1 or len(args)!=1 or next(iter(args.values()))!=cities[0]:raise ValueError('city from actual user')
        city=cities[0];actual=fixture['weather'].get(city,dict(ok=False,error='fixture_unavailable'))
        if actual.get('ok'):expected=f'离线模拟记录中，{city}的天气是{actual["weather"]}。'
        elif actual['error']=='city_not_found':expected=f'离线模拟记录中查不到{city}，无法提供天气。'
        elif actual['error']=='service_unavailable':expected=f'离线天气服务失败，无法获取{city}的天气。'
        else:raise ValueError('unreviewed failure')
        fact=dict(operation='weather',city=city,result=actual);operation='weather'
    elif '时钟' in schema['description']:
        if args or '时钟' not in joined:raise ValueError('clock scope')
        actual=dict(ok=True,time=fixture['time']) if 'time' in fixture else dict(ok=False,error='fixture_unavailable')
        if actual['ok']:
            value=actual['time'];match=re.fullmatch(r'(\d{2}):(\d{2})',value) or re.fullmatch(r'(\d{1,2})时(\d{1,2})分',value)
            if not match or not 0<=int(match[1])<24 or not 0<=int(match[2])<60:raise ValueError('clock format')
            fact=dict(operation='time',result=actual,minute_of_day=int(match[1])*60+int(match[2]));expected=f'离线时钟记录显示{value}。'
        else:fact=dict(operation='time',result=actual);expected='离线时钟记录不可用，无法提供时间。'
        operation='time'
    else:raise ValueError('reference is not a registered fixture lookup')
    if json.loads(tool['content'])!=actual or final!=expected:raise ValueError('actual fixture result/final mismatch')
    if row['source_facts']!=fact or row['fact_id']!='fixture-fact-'+digest(fact):raise ValueError('fact provenance')
    if row['metadata']['expected_stop']!='eos_or_newline_response_boundary':raise ValueError('response boundary')
    return dict(operation=operation,success=actual['ok'],clarification=len(users)>1,shared_fact_id=row['fact_id'],actual_result=actual,oracle_final=expected)


def validate_dataset(splits):
    report={};sets={}
    for split,(rows,worlds) in splits.items():
        byid={w['world_id']:w for w in worlds};stats=Counter();facts=Counter();tokens=chars=maxchars=0;names=set();aliases=set()
        if len(byid)!=len(rows) or len({r['id'] for r in rows})!=len(rows):raise ValueError('duplicate worlds/rows')
        for row in rows:
            r=validate_row(row,byid[row['source_document_id']]);stats[r['operation']+(':success' if r['success'] else ':failure')]+=1
            if r['clarification']:stats[r['operation']+':clarification']+=1
            facts[r['shared_fact_id']]+=1
            text=''.join(('问：' if m['role']=='user' else '答：')+m['content']+'\n' for m in row['messages']);chars+=len(text);maxchars=max(maxchars,len(text))
            tokens+=sum(len(m['content'])+1 for m in row['messages'] if m['role']=='assistant')+1
            names.add(re.match(r'我是([^。]+)。',row['wire_messages'][1]['content'])[1]);aliases.update(s['name'] for s in row['tool_schemas'])
        if maxchars+128>2048:raise ValueError('context2048 bound with persona allowance')
        sets[split]=dict(worlds=set(byid),facts=set(facts),names=names,aliases=aliases)
        report[split]=dict(rows=len(rows),worlds=len(worlds),unique_shared_facts=len(facts),fact_max_target_rows=max(facts.values()),actual_target_counts=stats,
                           character_tokens_without_persona=chars,supervised_character_tokens_with_newline_final_eos=tokens,max_dialog_chars_without_persona=maxchars,
                           tokenizer_scope='character counts, not a claim about an unfrozen checkpoint vocabulary',world_name_count=len(names))
    a,b=sets['train'],sets['opened-dev'];overlap={key:sorted(a[key]&b[key]) for key in a}
    if any(overlap.values()):raise ValueError('split overlap: '+str(overlap))
    report['split_overlap']=overlap;report['training_ready']=False;report['model_evaluation']=False;return report
