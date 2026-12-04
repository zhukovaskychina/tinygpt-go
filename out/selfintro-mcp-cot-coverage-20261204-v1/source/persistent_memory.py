"""Paired independent-session training examples over persisted offline fixtures."""
import copy,json,re
from mcp_course import spec,wrap,execute,schema_kind,PROTOCOL
from build_planning_tools import adapt_wire,restore_wire
from prepare import ROOT,dumps,sha,writer,now
def validate(row):
    wire=restore_wire(row['messages'],row['metadata']['adapter_map'])
    context=json.loads(wire[0]['content']);registry={s['name']:s for s in context['tools']}
    if [m['role'] for m in wire]!=['system','user','assistant','tool','assistant']:raise ValueError('cross-session wire shape')
    call=json.loads(wire[2]['content']);schema=registry[call['name']];uid=context['session_user_id']
    args=call['arguments'];world=copy.deepcopy(row['fixture']);result=execute(schema,args,world)
    if wire[3]['name']!=call['name'] or wire[3]['tool_call_id']!=call['call_id'] or json.loads(wire[3]['content'])!=result:raise ValueError('forged persistent result')
    if schema_kind(schema)=='memory_update':
        expected=re.fullmatch(r'请保存用户(u\d+)的昵称为([^。]+)。',wire[1]['content'])
        if not expected or args!={'user_id':expected[1],'nickname':expected[2]} or expected[1]!=uid or wire[-1]['content']!=f'已保存昵称{expected[2]}。':raise ValueError('save args/claim')
    elif schema_kind(schema)=='memory_read':
        if args!={'user_id':uid} or wire[-1]['content']!=f'你上次保存的昵称是{world["memory"][uid]}。':raise ValueError('cross-session recalled value')
    else:raise ValueError('wrong persistent-memory tool')
def main():
    out=ROOT/'persistent-memory';out.mkdir(exist_ok=False);rows=[]
    snapshot_path=out/'persisted-fixtures.jsonl'
    with snapshot_path.open('x',encoding='utf-8') as f:
        for i in range(400):
            uid=f'u{200000+i}';nick=['松果','年糕','星星','团团','栗子'][i%5]+str(i//5)
            schema=spec('memory_update',i);world={'files':{},'index':{},'memory':{}}
            result=execute(schema,{'user_id':uid,'nickname':nick},world)
            if not result['structuredContent']['saved']:raise AssertionError('fixture save not performed')
            f.write(dumps({'episode':i,'user_id':uid,'world_after_save':world})+'\n')
    # Second-session input is reconstructed from bytes on disk, not conversation history.
    snapshots=[json.loads(x) for x in snapshot_path.read_text(encoding='utf-8').splitlines()]
    for snapshot in snapshots:
        i=snapshot['episode'];uid=snapshot['user_id'];nick=snapshot['world_after_save']['memory'][uid]
        for session in (1,2):
            kind='memory_update' if session==1 else 'memory_read';schema=spec(kind,i)
            context={'tools':[schema,spec('multiply',i)],'protocol':PROTOCOL,'session_user_id':uid}
            world={'files':{},'index':{},'memory':{}} if session==1 else copy.deepcopy(snapshot['world_after_save'])
            args={'user_id':uid,'nickname':nick} if session==1 else {'user_id':uid}
            query=f'请保存用户{uid}的昵称为{nick}。' if session==1 else '我上次保存的昵称是什么？'
            result=execute(schema,args,copy.deepcopy(world));call={'call_id':'c1','name':schema['name'],'arguments':args}
            final=f'已保存昵称{nick}。' if session==1 else f'你上次保存的昵称是{nick}。'
            wire=[{'role':'system','content':dumps(context)},{'role':'user','content':query},{'role':'assistant','content':dumps(call)},{'role':'tool','tool_call_id':'c1','name':schema['name'],'content':dumps(result)},{'role':'assistant','content':final}]
            messages,mapping=adapt_wire(wire)
            r={'id':f'cross-session-{i:04d}-s{session}','capability':'tools','subject':'tools','category':'memory-persist-save' if session==1 else 'memory-new-session-read','document_id':f'persistent-memory-episode-{i:04d}','split':'construction-open; paired sessions must share final split','messages':messages,'wire_messages':wire,'fixture':world,'training_ready':False,'deployment':False,'quality_status':'offline-simulated-persistent-memory-reference; not live integration','metadata':{'adapter':'lossless-go-carriers-v1','adapter_map':mapping,'episode':i,'session':session,'same_episode_grouping_required':True,'second_session_receives_no_prior_dialogue':session==2,'persisted_fixture_sha256':sha(snapshot_path)}}
            validate(r);rows.append(r)
    report=writer(out/'cross-session-memory.jsonl',rows)
    report.update(finished_at=now(),episodes=400,fixture_snapshot_sha256=sha(snapshot_path),real_agent_memory_store_integrated=False,training_ready=False,deployment=False)
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');print(dumps(report))
if __name__=='__main__':main()
