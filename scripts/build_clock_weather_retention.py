"""Small OFFLINE fixture lookup course; never a live weather/clock service."""
import argparse
from collections import Counter
import copy
import json
from pathlib import Path

from build_planning_tools import adapt_wire,restore_wire,NAMES
from eval_planning_tools import OfflineExecutor,dumps,digest,sha,read_jsonl
from prompt_contract import assert_no_task_markers

ROOT=Path(__file__).resolve().parents[1]
PROTOCOL=dict(call='{"call_id":"c1","name":"工具名称","arguments":{}}',parameters='所有列出参数必填且不许多余键',
              final='用自然中文答复并结束当前回复，不再调用',environment='本场景固定离线模拟记录，不是实时网络天气或真实当前时钟')
ALIASES={'train':dict(weather=('get_weather','weather_record','read_weather_fixture'),time=('get_time','clock_record','read_clock_fixture')),
         'opened-dev':dict(weather=('fixture_weather','simulation_weather'),time=('fixture_clock','simulation_time'))}
WEATHERS=('晴','多云','阴','小雨','大雨','雪','有雾','小雪','雷阵雨','晴转多云')


def schemas(split,index):
    aliases=ALIASES[split];key=('city','location')[index%2] if split=='train' else 'city_name'
    weather=aliases['weather'][index%len(aliases['weather'])];clock=aliases['time'][index%len(aliases['time'])]
    desc=(f'查询本场景固定离线天气夹具，参数{key}是城市名称；不是实时天气；可能返回城市错误或服务失败。',
          f'读取本场景的固定离线天气记录，{key}表示城市；不提供实时天气，失败时返回错误。')[index%2]
    clockdesc=('查询本场景固定离线时钟夹具，返回时间文本；不是实时系统时钟。',
               '读取本场景固定离线时钟记录，返回记录的时间文本；不访问实时系统时钟。',
               '从本场景离线时钟夹具返回时间文本，不读取真实当前时间。')[index%3]
    result=[dict(name=weather,description=desc,parameters={key:'string'}),dict(name=clock,description=clockdesc,parameters={}),
            dict(name='add' if split=='train' else 'integer_sum',description='计算两个整数a加b，返回整数结果。',parameters=dict(a='integer',b='integer')),
            dict(name='multiply' if split=='train' else 'integer_product',description='计算两个整数a乘b，返回整数结果。',parameters=dict(a='integer',b='integer'))]
    shift=index%4;return result[shift:]+result[:shift],weather,clock,key


def make_scene(split,operation,index):
    train=split=='train';limit=300 if train else 60
    if not 0<=index<limit:raise ValueError('scene index outside finite split')
    schema,weathername,clockname,key=schemas(split,index)
    clarified=(240<=index<280 if train else 48<=index<56) if operation=='weather' else (258<=index<298 if train else 52<=index<60)
    failed=index>= (280 if train else 56) if operation=='weather' else train and index>=298
    wid=f'clock-weather-{split}-{operation}-{index:04d}'
    city=('青' if train else '紫')+('松','竹','柳','梅','桃','杏','枫','榆','桐','槐')[index//10%10]+('湾','谷','镇')[index//100%3]+'市'
    if operation=='weather' and failed:
        city=('赤' if train else '蓝')+('松','竹','柳','梅','桃','杏','枫','榆','桐','槐')[index%10]+('湾' if index%20<10 else '谷')+'市'
    weather=dict(ok=False,error='city_not_found' if index%2==0 else 'service_unavailable') if failed else dict(ok=True,weather=WEATHERS[index%10])
    minute=((index if train else 900+index)*37)%1440
    time=f'{minute//60:02d}:{minute%60:02d}' if index%2==0 else f'{minute//60}时{minute%60}分'
    fixture=dict(weather={city:weather,'干扰城':dict(ok=True,weather='冰雹')})
    if not (operation=='time' and failed):fixture['time']=time
    world=dict(world_id=wid,synthetic=True,environment='fixed-offline-simulation',execution_fixtures=fixture)
    who=NAMES[split][index%len(NAMES[split])]
    if operation=='weather':
        q=('请读一下这份离线天气记录。' if clarified else (f'离线模拟记录中“{city}”的天气是什么？',f'帮我查询夹具里“{city}”的天气。',f'请告诉我离线天气表中“{city}”的记录。')[index%3])
        call=dict(call_id='c1',name=weathername,arguments={key:city})
        final=(f'离线模拟记录中，{city}的天气是{weather["weather"]}。' if not failed else
               f'离线模拟记录中查不到{city}，无法提供天气。' if weather['error']=='city_not_found' else f'离线天气服务失败，无法获取{city}的天气。')
        follow=f'请查“{city}”。';question='要查询哪个城市的离线天气？'
    elif operation=='time':
        q='请查一下这份离线记录。' if clarified else ('这份离线时钟记录是几点？','帮我读取模拟时钟保存的时间。','离线夹具里的时钟显示什么时间？')[index%3]
        call=dict(call_id='c1',name=clockname,arguments={});question='你要查询离线时钟还是天气记录？';follow='我要查询离线时钟记录。'
        final='离线时钟记录不可用，无法提供时间。' if failed else f'离线时钟记录显示{time}。'
    else:raise ValueError(operation)
    wire=[dict(role='system',content=dumps(dict(tools=schema,protocol=PROTOCOL))),dict(role='user',content=f'我是{who}。'+q)]
    if clarified:wire.extend([dict(role='assistant',content=question),dict(role='user',content=follow)])
    result=OfflineExecutor(schema,world).execute(call)
    wire.extend([dict(role='assistant',content=dumps(call)),dict(role='tool',name=call['name'],tool_call_id='c1',content=dumps(result)),dict(role='assistant',content=final)])
    messages,mapping=adapt_wire(wire)
    fact=dict(operation=operation,**(dict(city=city,result=result) if operation=='weather' else dict(result=result,minute_of_day=minute) if not failed else dict(result=result)))
    row=dict(id=wid,split=split,capability='tools',subject='tools',category='offline-'+operation+('-clarify' if clarified else '-failure' if failed else '-success'),
             source='project-original-fixed-offline-clock-weather',source_document_id=wid,document_id=wid,fact_id='fixture-fact-'+digest(fact),source_facts=fact,
             source_world_sha256=digest(world),tool_schemas=schema,wire_messages=wire,messages=messages,deployment=False,
             metadata=dict(adapter='lossless-go-carriers-v1',adapter_map=mapping,expected_stop='eos_or_newline_response_boundary',
                           synthetic=True,not_live_weather_or_current_clock=True,clarification=clarified,operation=operation,training_ready=False))
    assert restore_wire(messages,mapping)==wire
    assert_no_task_markers(wire+messages)
    return row,world


def audit_existing(source,worldpath,out):
    """Replay actual targets; schema distractors are counted separately."""
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    worlds={w['world_id']:w for w in read_jsonl(worldpath)};stats={};presence=Counter();raw=[];no_call=0
    for line,row in enumerate(read_jsonl(source),1):
        schema=row['tool_schemas'];executor=OfflineExecutor(schema,worlds.get(row['source_document_id']),row.get('execution_fixtures'))
        def op(name):
            value=executor.schemas[name]['operation'];return {'captured_weather':'weather','captured_time':'time'}.get(value,value)
        presence.update(set(op(s['name']) for s in schema));calls=[];preclar=False;called=False
        for i,m in enumerate(row['wire_messages']):
            if m['role']=='user' and i>1 and not called:preclar=True
            if m['role']!='assistant':continue
            try:call=json.loads(m['content'])
            except ValueError:continue
            if not isinstance(call,dict) or set(call)!={'call_id','name','arguments'}:continue
            result=executor.execute(call);following=row['wire_messages'][i+1]
            if following['role']!='tool' or json.loads(following['content'])!=result:raise ValueError(f'target execution mismatch line {line}')
            kind=op(call['name']);s=stats.setdefault(kind,Counter());s['calls']+=1;s['success' if result.get('ok') else 'failure']+=1
            if not result.get('ok'):s['error:'+result['error']]+=1
            calls.append(dict(operation=kind,call=call,actual_result=result));called=True
        if not calls:no_call+=1
        for kind in set(c['operation'] for c in calls):
            stats[kind]['scenes']+=1
            if preclar:stats[kind]['precall_user_clarification_or_correction_scenes']+=1
        if calls:
            last=calls[-1];stats[last['operation']]['final_after_operation']+=1;stats[last['operation']]['final_after_success' if last['actual_result'].get('ok') else 'final_after_failure']+=1
        raw.append(dict(line=line,id=row['id'],source_row_sha256=digest(row),source_document_id=row['source_document_id'],calls=calls,final=row['wire_messages'][-1]['content']))
    (out/'target-replay.jsonl').write_text(''.join(dumps(r)+'\n' for r in raw),encoding='utf-8')
    report=dict(source=str(source),source_sha256=sha(source),worlds_sha256=sha(worldpath),rows=len(raw),no_call_scenes=no_call,
                operation_actual_targets=stats,schema_presence_not_training_targets=presence,all_target_results_independently_reexecuted=True,
                raw_replay_sha256=sha(out/'target-replay.jsonl'),model_evaluation=False,deployment=False)
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');return report


def build(out):
    from validate_clock_weather_retention import validate_dataset
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    files={};splits={}
    for split,n in [('train',300),('opened-dev',60)]:
        pairs=[make_scene(split,op,i) for op in ('weather','time') for i in range(n)]
        rows=[p[0] for p in pairs];worlds=[p[1] for p in pairs];splits[split]=(rows,worlds)
        for suffix,items in [('jsonl',rows),('worlds.jsonl',worlds)]:
            p=out/f'{split}.{suffix}';p.write_text(''.join(dumps(r)+'\n' for r in items),encoding='utf-8');files[p.name]=sha(p)
    report=validate_dataset(splits)
    (out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');files['validation.json']=sha(out/'validation.json')
    manifest=dict(version='clock-weather-retention-v1',training_ready=False,deployment=False,synthetic=True,files=files,validation=report,
                  exposure='Finite candidates only; each formally selected row 1–2 visits. Shared fixture facts aggregate separately.',
                  scope='Fixed simulated fixture lookup, not live network weather/time, not a generalization claim. opened-dev is opened development.',
                  code_sha256=sha(__file__))
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8');return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=ROOT/'data/clock-weather-retention-v1');p.add_argument('--audit-source',type=Path);p.add_argument('--worlds',type=Path);p.add_argument('--audit-out',type=Path)
    a=p.parse_args()
    if a.audit_source:print(json.dumps(audit_existing(a.audit_source,a.worlds,a.audit_out),ensure_ascii=False,indent=2))
    else:print(json.dumps(build(a.out),ensure_ascii=False,indent=2))
