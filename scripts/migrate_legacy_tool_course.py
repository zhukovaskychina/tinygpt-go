#!/usr/bin/env python3
"""Offline legacy tool protocol migration; never runtime question routing.

The historical matrix remains an opened retention diagnostic. Captured weather
and clock responses are local fixtures, never claims about real current data.
"""
import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import random
import re

from build_planning_tools import adapt_wire,restore_wire,PROTOCOL
from prompt_contract import normalize_training_messages,assert_no_task_markers

ROOT=Path(__file__).resolve().parents[1]
TRAIN=ROOT/'data/legacy-reviewed-course-v1/base-review-v2/oracle-ready.jsonl'
EVAL=Path('D:/workspaces/GolandProjects/tinygpt-go/data/generalization-7m/v1/tools.generalization.jsonl')
NO_CALL={'你今天开心吗？':'我很开心，谢谢你问我。','你会写作文吗？':'会，我会写短作文。',
         '你喜欢语文吗？':'我喜欢语文，也喜欢数学。','你的学校在哪里？':'我在上海上学。'}
SCHEMAS=[dict(name='add',description='计算两个整数a加b，返回整数结果。',parameters=dict(a='integer',b='integer')),
         dict(name='multiply',description='计算两个整数a乘b，返回整数结果。',parameters=dict(a='integer',b='integer')),
         dict(name='get_weather',description='查询本场景固定离线天气夹具；不是实时天气；可能返回城市错误。',parameters=dict(city='string')),
         dict(name='get_time',description='查询本场景固定离线时钟夹具，返回时间文本；不是实时系统时钟。',parameters={})]


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read_jsonl(p):return [json.loads(s) for s in Path(p).read_text(encoding='utf-8').splitlines()]


def execute(name,args,fixtures):
    """Executable local registry. No network, wall clock or user-text routing."""
    if name=='add':return dict(ok=True,value=args['a']+args['b'])
    if name=='multiply':return dict(ok=True,value=args['a']*args['b'])
    if name=='get_weather':return copy.deepcopy(fixtures['weather'][args['city']])
    if name=='get_time':return dict(ok=True,time=fixtures['time'])
    raise ValueError('undeclared operation')


def parse_legacy(row):
    messages=normalize_training_messages(row['messages']);assert_no_task_markers(messages)
    if len(messages) not in (2,4) or [m['role'] for m in messages]!=['user','assistant']*(len(messages)//2):raise ValueError('unexpected legacy roles')
    q=messages[0]['content'];final=messages[-1]['content']
    if len(messages)==2:
        if NO_CALL.get(q)!=final:raise ValueError('unverified no-call scenario')
        return dict(question=q,final=final,operation='no_call',legacy_operation='no_call',arguments={},fixtures={},result=None)
    if not messages[1]['content'].startswith('调用：') or not messages[2]['content'].startswith('结果：'):raise ValueError('legacy protocol mismatch')
    call=json.loads(messages[1]['content'][3:])
    if set(call)!={'name','arguments'}:raise ValueError('bad legacy call keys')
    oldname=call['name'];name='multiply' if oldname=='mul' else oldname;args=call['arguments']
    actual=messages[2]['content'][3:];fixtures={}
    if name in ('add','multiply'):
        m=re.fullmatch(r'(?:帮我算一下|请计算)(\d+)(加|乘)(\d+)。',q)
        if not m:raise ValueError('arithmetic request not independently parseable')
        a,verb,b=m.groups();a,b=int(a),int(b)
        if name!=('add' if verb=='加' else 'multiply') or args!={'a':a,'b':b} or any(type(v)!=int for v in args.values()):raise ValueError('request/call argument mismatch')
        expected=a+b if verb=='加' else a*b
        if actual!=str(expected) or final!=f'{a}{verb}{b}等于{expected}。':raise ValueError('legacy arithmetic result/final mismatch')
        result=dict(ok=True,value=expected)
    elif name=='get_weather':
        if set(args)!={'city'} or not isinstance(args['city'],str) or q!=args['city']+'今天天气怎么样？':raise ValueError('weather request/parameter mismatch')
        city=args['city']
        if actual=='错误：城市不对':
            result=dict(ok=False,error='城市不对');expected=f'我查不到{city}的天气。'
        else:
            if actual not in {'晴','冷','多云','阴','雪','小雨','大雨'}:raise ValueError('unreviewed captured weather text')
            result=dict(ok=True,weather=actual);expected=f'{city}今天是{actual}。'
        if final!=expected:raise ValueError('weather final does not match captured result')
        fixtures=dict(weather={city:result})
    elif name=='get_time':
        if args!={} or q not in {'现在是什么时间？','现在几点了？'}:raise ValueError('time request/parameter mismatch')
        if actual not in {'深夜11点','凌晨2点','傍晚6点','夜里3点','黎明5点'} or final!=f'现在是{actual}。':raise ValueError('time final/captured fixture mismatch')
        fixtures=dict(time=actual);result=dict(ok=True,time=actual)
    else:raise ValueError(f'unsupported actual legacy operation: {oldname}')
    if execute(name,args,fixtures)!=result:raise ValueError('offline execution disagrees with legacy result')
    return dict(question=q,final=final,operation=name,legacy_operation=oldname,arguments=args,fixtures=fixtures,result=result)


def migrate_row(source,split,line,provenance):
    case=parse_legacy(source);name=case['operation'];schemas=copy.deepcopy(SCHEMAS)
    random.Random(int(digest(case)[:16],16)).shuffle(schemas)
    wire=[dict(role='system',content=dumps(dict(tools=schemas,protocol=PROTOCOL))),dict(role='user',content=case['question'])]
    trace=[]
    if name!='no_call':
        call=dict(call_id='c1',name=name,arguments=case['arguments']);result=execute(name,case['arguments'],case['fixtures'])
        wire.extend([dict(role='assistant',content=dumps(call)),dict(role='tool',name=name,tool_call_id='c1',content=dumps(result))])
        trace=[dict(name=name,arguments=case['arguments'],result=result)]
    wire.append(dict(role='assistant',content=case['final']))
    messages,mapping=adapt_wire(wire)
    semantic=dict(question=case['question'],operation=name,arguments=case['arguments'],result=case['result'],final=case['final'])
    if name in ('add','multiply'):fact=dict(operation=name,operands=sorted(case['arguments'].values()))
    else:fact=semantic
    row=dict(id=f'legacy-unified-{split}-{line:06d}',split=split,capability='tools',subject='tools',
             category='legacy-unified-'+name,operation=name,legacy_operation=case['legacy_operation'],
             scene_id='legacy-scene-'+digest(semantic),source_document_id='legacy-document-'+digest(semantic),fact_id='legacy-tool-fact-'+digest(fact),
             semantic_case_sha256=digest(semantic),natural_user_input=case['question'],tool_schemas=schemas,
             wire_messages=wire,messages=messages,execution_fixtures=case['fixtures'],oracle_trace=trace,
             source_reference=dict(provenance,line=line,source_id=source.get('id'),canonical_row_sha256=digest(source)),
             metadata=dict(adapter='lossless-go-carriers-v1',adapter_map=mapping,wire_roles_preserved=True,
                           expected_calls=len(trace),expected_stop='EOS_after_final_assistant',not_ordinary_chat=name!='no_call',
                           execution_environment='offline captured fixtures for weather/time; exact integer arithmetic',
                           evaluation_kind='opened_retention_protocol_migration' if split!='train' else 'train',
                           original_exact_preserved_in='source-mapping.NOT_FOR_TRAINING.jsonl'),deployment=False)
    validate_migrated(row);return row


def validate_migrated(row):
    wire=row['wire_messages'];messages=row['messages'];assert_no_task_markers(wire+messages)
    if restore_wire(messages,row['metadata']['adapter_map'])!=wire:raise ValueError('lossy adapter')
    context=json.loads(wire[0]['content'])
    if context['tools']!=row['tool_schemas'] or sorted(context['tools'],key=lambda x:x['name'])!=sorted(SCHEMAS,key=lambda x:x['name']):raise ValueError('schema contract mismatch')
    if wire[1]!=dict(role='user',content=row['natural_user_input']):raise ValueError('natural input changed')
    name=row['operation']
    if name=='no_call':
        if len(wire)!=3 or NO_CALL.get(wire[1]['content'])!=wire[-1]['content']:raise ValueError('unexpected no-call trace')
        return
    if len(wire)!=5:raise ValueError('legacy migration must retain one-call structure')
    call=json.loads(wire[2]['content']);tool=wire[3]
    if wire[2]['role']!='assistant' or set(call)!={'call_id','name','arguments'} or call['call_id']!='c1' or call['name']!=name:raise ValueError('invalid call envelope')
    schema=next(s for s in row['tool_schemas'] if s['name']==name);args=call['arguments']
    if set(args)!=set(schema['parameters']):raise ValueError('wrong argument keys')
    if any((type(args[k])!=int if kind=='integer' else not isinstance(args[k],str)) for k,kind in schema['parameters'].items()):raise ValueError('wrong argument types')
    if tool['role']!='tool' or tool['tool_call_id']!='c1' or tool['name']!=name:raise ValueError('tool linkage mismatch')
    expected=execute(name,args,row['execution_fixtures'])
    if json.loads(tool['content'])!=expected:raise ValueError('actual execution result mismatch')
    if name in ('add','multiply'):
        match=re.fullmatch(r'(?:帮我算一下|请计算)(\d+)(加|乘)(\d+)。',wire[1]['content'])
        if not match:raise ValueError('arithmetic question missing')
        a,verb,b=match.groups()
        if args!={'a':int(a),'b':int(b)} or name!=('add' if verb=='加' else 'multiply'):raise ValueError('request parameters changed')
        if wire[-1]['content']!=f'{a}{verb}{b}等于{expected["value"]}。':raise ValueError('final arithmetic changed')
    elif name=='get_weather':
        city=args['city']
        if wire[1]['content']!=city+'今天天气怎么样？':raise ValueError('weather query argument changed')
        final=f'{city}今天是{expected["weather"]}。' if expected['ok'] else f'我查不到{city}的天气。'
        if wire[-1]['content']!=final:raise ValueError('weather final differs from executed fixture')
    elif name=='get_time':
        if wire[1]['content'] not in {'现在是什么时间？','现在几点了？'} or wire[-1]['content']!=f'现在是{expected["time"]}。':raise ValueError('time request/final differs from executed fixture')
    if wire[-1]['role']!='assistant' or wire[-1]['content'].startswith(('调用：','{')):raise ValueError('missing natural final')


def build_course(out,train_path=TRAIN,eval_path=EVAL):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    train_sha=sha(train_path);eval_sha=sha(eval_path);selected=[];evaluation=[];mapping=[]
    for split,path,file_sha,limit in [('train',train_path,train_sha,None),('opened-retention',eval_path,eval_sha,100)]:
        with Path(path).open('rb') as f:
            for line,raw in enumerate(f,1):
                if limit is not None and line>limit:break
                source=json.loads(raw)
                if split=='train' and source.get('capability')!='tools':continue
                if split=='train' and source.get('review_status')!='ORACLE_VERIFIED':raise ValueError('unverified old training source')
                provenance=dict(path=str(path),sha256=file_sha,line_sha256=hashlib.sha256(raw).hexdigest())
                migrated=migrate_row(source,split,line,provenance)
                (selected if split=='train' else evaluation).append(migrated)
                mapping.append(dict(id=migrated['id'],source_reference=migrated['source_reference'],original_source_row=source,
                                    role='historical_exact_reference_NOT_FOR_TRAINING'))
    if len(selected)!=1024 or len(evaluation)!=100:raise ValueError('unexpected legacy source scope')
    train_cases={r['semantic_case_sha256'] for r in selected};train_facts={r['fact_id'] for r in selected}
    overlaps=[dict(eval_id=r['id'],source_line=r['source_reference']['line'],semantic_case_overlap=r['semantic_case_sha256'] in train_cases,
                   primitive_fact_overlap=r['fact_id'] in train_facts) for r in evaluation]
    for r,x in zip(evaluation,overlaps):r['metadata'].update(train_semantic_case_overlap=x['semantic_case_overlap'],train_primitive_fact_overlap=x['primitive_fact_overlap'])
    out.mkdir(parents=True)
    for name,rows in [('train.jsonl',selected),('eval.opened-retention100.jsonl',evaluation),
                      ('source-mapping.NOT_FOR_TRAINING.jsonl',mapping),('train-eval-overlap.jsonl',overlaps)]:
        with (out/name).open('x',encoding='utf-8',newline='\n') as f:
            for row in rows:f.write(dumps(row)+'\n')
    from train_comprehensive_course import persona_prefix,encode_dialog
    persona_path=ROOT/'data/reasoning-cohort-balance/v1/persona.json';prefix=persona_prefix(json.loads(persona_path.read_text(encoding='utf-8')))
    chars=set(prefix+'问：答：\n');chars.update(c for r in selected+evaluation for m in r['messages'] for c in m['content'])
    encoder={c:i+2 for i,c in enumerate(sorted(chars))};maximum=Counter();supervised=Counter();content=Counter()
    for split,rows in [('train',selected),('opened_retention',evaluation)]:
        for r in rows:
            ids,mask,_,_=encode_dialog(r,encoder,prefix);maximum[split]=max(maximum[split],len(ids));supervised[split]+=sum(mask)
            content[split]+=sum(len(m['content']) for m in r['messages'])
    if max(maximum.values())>2048:raise ValueError('unified schema context exceeds2048, no truncation allowed')
    report=dict(schema='legacy-tools-unified-v1',training_ready=False,deployment=False,training_performed=False,
                rows=dict(train=len(selected),opened_retention=len(evaluation)),
                legacy_training_operations=Counter(r['legacy_operation'] for r in selected),legacy_eval_operations=Counter(r['legacy_operation'] for r in evaluation),
                max_complete_encoded_tokens=dict(maximum),supervised_tokens=dict(supervised),adapter_content_characters=dict(content),
                semantic_case_overlap=sum(x['semantic_case_overlap'] for x in overlaps),primitive_fact_overlap=sum(x['primitive_fact_overlap'] for x in overlaps),
                unique_semantic_cases=dict(train=len(train_cases),opened_retention=len({r['semantic_case_sha256'] for r in evaluation})),
                unique_primitive_facts=dict(train=len(train_facts),opened_retention=len({r['fact_id'] for r in evaluation})),
                leakage_scope='Only current migrated1024 versus original matrix first100; historical initialization/training exposure not proven absent. All100 opened retention, never sealed/blind.',
                protocol='Canonical call_id/name/arguments JSON; schema_context+user carrier; wire tool role and linked result carrier; same planning adapter.',
                source_train=dict(path=str(train_path),sha256=train_sha),source_eval=dict(path=str(eval_path),sha256=eval_sha,selected_lines='1-100'),
                persona=dict(path=str(persona_path),sha256=sha(persona_path)),builder_sha256=sha(__file__),adapter_code_sha256=sha(Path(__file__).with_name('build_planning_tools.py')),
                limits=['legacy training only integer add/multiply, not general planning','weather/clock are captured offline fixtures, not live-world verification',
                        'no-call/persona answers preserve the historical contract; not a new persona certification','raw historical exact is separate; format differences must not be reported as content forgetting'],
                files={p.name:dict(sha256=sha(p),bytes=p.stat().st_size) for p in out.iterdir()})
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,default=ROOT/'data/legacy-tools-unified-v1')
    a=ap.parse_args();print(json.dumps(build_course(a.out),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
